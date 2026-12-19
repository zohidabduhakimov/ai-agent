from __future__ import annotations

import base64
from collections import OrderedDict
from dataclasses import dataclass, field
import hashlib
import json
import re
import struct
import threading
from typing import Any, Protocol
import urllib.error
import urllib.parse
import urllib.request

from app.config import UZBEK_VOICES, AppSettings
from app.tools import ToolSpec

MAX_ATTACHMENTS = 3
MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_TEXT_FILE_CHARS = 80_000
MAX_TTS_TEXT_CHARS = 2000
MAX_TTS_CACHE = 40
ALLOWED_IMAGE_MIMES = {"image/png", "image/jpeg", "image/webp", "image/gif"}
TTS_MODELS = (
    "gemini-3.8-flash-lite-tts",
    "gemini-3.8-flash-tts",
    "gemini-3.1-flash-tts-preview",
)
_UZBEK_VOICE_MAP: dict[str, dict[str, Any]] = {v["id"]: v for v in UZBEK_VOICES}
_TTS_CACHE: OrderedDict[tuple[str, str], bytes] = OrderedDict()
_TTS_CACHE_LOCK = threading.Lock()


def normalize_attachments(raw: Any) -> list[dict[str, Any]]:
    """Validate and normalize user-uploaded image/text attachments."""
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ValueError("attachments must be a list.")
    if len(raw) > MAX_ATTACHMENTS:
        raise ValueError(f"Maksimal {MAX_ATTACHMENTS} ta fayl biriktirish mumkin.")

    normalized: list[dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, dict):
            raise ValueError("Each attachment must be an object.")
        kind = str(item.get("kind", "")).strip().lower()
        name = str(item.get("name", "fayl")).strip()[:120] or "fayl"

        if kind == "image":
            mime_type = str(item.get("mime_type", "")).strip().lower()
            data = str(item.get("data", "")).strip()
            if mime_type not in ALLOWED_IMAGE_MIMES:
                raise ValueError(f"Qo'llab-quvvatlanmaydigan rasm formati: {mime_type}")
            if not data:
                raise ValueError("Rasm ma'lumoti bo'sh.")
            try:
                decoded = base64.b64decode(data, validate=True)
            except Exception as exc:
                raise ValueError("Rasm base64 formati noto'g'ri.") from exc
            if len(decoded) > MAX_IMAGE_BYTES:
                raise ValueError("Rasm hajmi 5 MB dan oshmasligi kerak.")
            normalized.append({
                "kind": "image",
                "name": name,
                "mime_type": mime_type,
                "data": data,
            })
        elif kind == "text":
            content = str(item.get("text", ""))
            if len(content) > MAX_TEXT_FILE_CHARS:
                content = content[:MAX_TEXT_FILE_CHARS] + "\n... [qisqartirildi]"
            normalized.append({
                "kind": "text",
                "name": name,
                "text": content,
            })
        else:
            raise ValueError(f"Qo'llab-quvvatlanmaydigan biriktirma turi: {kind}")
    return normalized


class ProviderError(Exception):
    """Base error raised by LLM providers."""


class ProviderConfigError(ProviderError):
    """Raised when required provider configuration (e.g., API key) is missing."""


class ProviderAPIError(ProviderError):
    """Raised when an upstream LLM API call fails."""


@dataclass
class ToolCallRequest:
    """Normalized tool call requested by a model."""

    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class ProviderTurn:
    """Normalized response from one LLM generation step."""

    text: str
    tool_calls: list[ToolCallRequest]
    raw_message: dict[str, Any]
    usage: dict[str, int] = field(default_factory=dict)


class LLMProvider(Protocol):
    """Protocol implemented by LLM backend adapters."""

    def build_messages(
        self,
        history: list[dict[str, Any]],
        user_prompt: str,
        attachments: list[dict[str, Any]] | None = None,
    ) -> list[dict[str, Any]]:
        ...

    def generate(
        self,
        messages: list[dict[str, Any]],
        *,
        system_prompt: str,
        tools: list[ToolSpec],
    ) -> ProviderTurn:
        ...

    def build_tool_result_message(
        self, results: list[tuple[ToolCallRequest, dict[str, Any]]]
    ) -> list[dict[str, Any]]:
        ...


def _http_post_json(url: str, payload: dict[str, Any], headers: dict[str, str], timeout: int = 90) -> dict[str, Any]:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw_err = exc.read().decode("utf-8", errors="replace")
        message = raw_err
        try:
            err_json = json.loads(raw_err)
            if isinstance(err_json, dict) and "error" in err_json:
                err_obj = err_json["error"]
                if isinstance(err_obj, dict):
                    message = err_obj.get("message", raw_err)
                else:
                    message = str(err_obj)
        except json.JSONDecodeError:
            pass
        raise ProviderAPIError(f"API error ({exc.code}): {message}") from exc
    except urllib.error.URLError as exc:
        raise ProviderAPIError(f"Network error contacting provider: {exc.reason}") from exc


def _to_gemini_schema(schema: dict[str, Any]) -> dict[str, Any]:
    converted: dict[str, Any] = {}
    for key, value in schema.items():
        if key == "type" and isinstance(value, str):
            converted[key] = value.upper()
        elif key == "properties" and isinstance(value, dict):
            converted[key] = {k: _to_gemini_schema(v) for k, v in value.items()}
        elif key == "items" and isinstance(value, dict):
            converted[key] = _to_gemini_schema(value)
        else:
            converted[key] = value
    return converted


def _format_assistant_history_text(msg: dict[str, Any]) -> str:
    text = msg.get("text", "")
    tool_steps = msg.get("tool_steps") or []
    if not tool_steps:
        return text
    summary_lines = []
    for step in tool_steps:
        tool_name = step.get("name", "tool")
        output = json.dumps(step.get("output", {}), ensure_ascii=False)
        if len(output) > 500:
            output = output[:500] + "..."
        summary_lines.append(f"- {tool_name}: {output}")
    summary = "\n".join(summary_lines)
    return f"[Avvalgi vosita natijalari:\n{summary}]\n\n{text}".strip()


class GeminiProvider:
    """Google Gemini Developer API adapter using v1beta generateContent REST API."""

    BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"

    def __init__(self, api_key: str, model: str, *, temperature: float = 0.7) -> None:
        self.api_key = api_key.strip()
        self.model = model.strip()
        self.temperature = temperature

    def build_messages(
        self,
        history: list[dict[str, Any]],
        user_prompt: str,
        attachments: list[dict[str, Any]] | None = None,
    ) -> list[dict[str, Any]]:
        contents: list[dict[str, Any]] = []
        for item in history:
            role = "model" if item["role"] == "assistant" else "user"
            text = (
                _format_assistant_history_text(item)
                if item["role"] == "assistant"
                else item.get("text", "")
            )
            if text:
                contents.append({"role": role, "parts": [{"text": text}]})

        user_parts: list[dict[str, Any]] = []
        text_sections: list[str] = []
        if user_prompt:
            text_sections.append(user_prompt)
        for att in attachments or []:
            if att["kind"] == "text":
                text_sections.append(f"[Biriktirilgan fayl: {att['name']}]\n```\n{att['text']}\n```")
            elif att["kind"] == "image":
                user_parts.append({
                    "inlineData": {
                        "mimeType": att["mime_type"],
                        "data": att["data"],
                    }
                })
        if text_sections:
            user_parts.insert(0, {"text": "\n\n".join(text_sections)})
        elif user_parts:
            user_parts.insert(0, {"text": "Ushbu rasmni tahlil qilib tushuntirib ber."})

        contents.append({"role": "user", "parts": user_parts})
        return contents

    def _to_gemini_tools(self, tools: list[ToolSpec]) -> list[dict[str, Any]]:
        declarations: list[dict[str, Any]] = []
        for spec in tools:
            decl: dict[str, Any] = {
                "name": spec.name,
                "description": spec.description,
            }
            if spec.parameters.get("properties"):
                decl["parameters"] = _to_gemini_schema(spec.parameters)
            declarations.append(decl)
        return [{"function_declarations": declarations}]

    def generate(
        self,
        messages: list[dict[str, Any]],
        *,
        system_prompt: str,
        tools: list[ToolSpec],
    ) -> ProviderTurn:
        if not self.api_key:
            raise ProviderConfigError(
                "GEMINI_API_KEY sozlanmagan. Sozlamalar (Settings) orqali yoki .env fayliga Gemini API kalitini kiriting."
            )

        encoded_model = urllib.parse.quote(self.model, safe="")
        url = f"{self.BASE_URL}/{encoded_model}:generateContent"
        payload: dict[str, Any] = {
            "contents": messages,
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "tools": self._to_gemini_tools(tools),
            "generationConfig": {"temperature": self.temperature},
        }
        data = _http_post_json(url, payload, headers={"x-goog-api-key": self.api_key})

        candidates = data.get("candidates") or []
        if not candidates:
            prompt_feedback = data.get("promptFeedback")
            raise ProviderAPIError(f"Gemini did not return candidates: {prompt_feedback}")

        content = candidates[0].get("content") or {"role": "model", "parts": []}
        parts = content.get("parts") or []

        text_chunks: list[str] = []
        tool_calls: list[ToolCallRequest] = []
        for idx, part in enumerate(parts):
            if "text" in part and not part.get("thought", False):
                text_chunks.append(part["text"])
            if "functionCall" in part:
                fc = part["functionCall"]
                args = fc.get("args")
                tool_calls.append(
                    ToolCallRequest(
                        id=fc.get("id") or f"call_{idx}_{fc.get('name', 'tool')}",
                        name=fc["name"],
                        arguments=args if isinstance(args, dict) else {},
                    )
                )

        usage_raw = data.get("usageMetadata") or {}
        usage = {
            "prompt_tokens": int(usage_raw.get("promptTokenCount", 0) or 0),
            "completion_tokens": int(usage_raw.get("candidatesTokenCount", 0) or 0),
            "total_tokens": int(usage_raw.get("totalTokenCount", 0) or 0),
        }

        return ProviderTurn(
            text="\n".join(chunk for chunk in text_chunks if chunk).strip(),
            tool_calls=tool_calls,
            raw_message=content,
            usage=usage,
        )

    def build_tool_result_message(
        self, results: list[tuple[ToolCallRequest, dict[str, Any]]]
    ) -> list[dict[str, Any]]:
        parts = [
            {
                "functionResponse": {
                    "name": call.name,
                    "response": output,
                }
            }
            for call, output in results
        ]
        return [{"role": "user", "parts": parts}]


class OpenAICompatibleProvider:
    """OpenAI / Ollama / OpenRouter compatible chat completions adapter."""

    def __init__(self, api_key: str, model: str, base_url: str, *, temperature: float = 0.7) -> None:
        self.api_key = api_key.strip()
        self.model = model.strip()
        self.base_url = base_url.rstrip("/")
        self.temperature = temperature

    def build_messages(
        self,
        history: list[dict[str, Any]],
        user_prompt: str,
        attachments: list[dict[str, Any]] | None = None,
    ) -> list[dict[str, Any]]:
        messages: list[dict[str, Any]] = []
        for item in history:
            role = "assistant" if item["role"] == "assistant" else "user"
            text = (
                _format_assistant_history_text(item)
                if item["role"] == "assistant"
                else item.get("text", "")
            )
            if text:
                messages.append({"role": role, "content": text})

        text_sections: list[str] = []
        if user_prompt:
            text_sections.append(user_prompt)
        image_parts: list[dict[str, Any]] = []
        for att in attachments or []:
            if att["kind"] == "text":
                text_sections.append(f"[Biriktirilgan fayl: {att['name']}]\n```\n{att['text']}\n```")
            elif att["kind"] == "image":
                image_parts.append({
                    "type": "image_url",
                    "image_url": {"url": f"data:{att['mime_type']};base64,{att['data']}"},
                })

        if image_parts:
            prompt_text = "\n\n".join(text_sections) if text_sections else "Ushbu rasmni tahlil qilib tushuntirib ber."
            messages.append({
                "role": "user",
                "content": [{"type": "text", "text": prompt_text}, *image_parts],
            })
        else:
            messages.append({"role": "user", "content": "\n\n".join(text_sections)})
        return messages

    def generate(
        self,
        messages: list[dict[str, Any]],
        *,
        system_prompt: str,
        tools: list[ToolSpec],
    ) -> ProviderTurn:
        is_local = "localhost" in self.base_url or "127.0.0.1" in self.base_url
        if not self.api_key and not is_local:
            raise ProviderConfigError(
                "OPENAI_API_KEY sozlanmagan. Sozlamalar orqali API kalitini kiriting yoki lokal Ollama URL dan foydalaning."
            )

        url = f"{self.base_url}/chat/completions"
        full_messages = [{"role": "system", "content": system_prompt}, *messages]
        openai_tools = [
            {
                "type": "function",
                "function": {
                    "name": spec.name,
                    "description": spec.description,
                    "parameters": spec.parameters,
                },
            }
            for spec in tools
        ]
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": full_messages,
            "tools": openai_tools,
            "temperature": self.temperature,
        }
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        data = _http_post_json(url, payload, headers=headers)

        choices = data.get("choices") or []
        if not choices:
            raise ProviderAPIError("Provider returned no choices.")

        message = choices[0].get("message") or {}
        text = (message.get("content") or "").strip()
        raw_calls = message.get("tool_calls") or []

        tool_calls: list[ToolCallRequest] = []
        for idx, tc in enumerate(raw_calls):
            fn = tc.get("function") or {}
            raw_args = fn.get("arguments", "{}")
            try:
                parsed_args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
            except json.JSONDecodeError:
                parsed_args = {}
            tool_calls.append(
                ToolCallRequest(
                    id=tc.get("id") or f"call_{idx}",
                    name=fn.get("name", ""),
                    arguments=parsed_args if isinstance(parsed_args, dict) else {},
                )
            )

        usage_raw = data.get("usage") or {}
        usage = {
            "prompt_tokens": int(usage_raw.get("prompt_tokens", 0) or 0),
            "completion_tokens": int(usage_raw.get("completion_tokens", 0) or 0),
            "total_tokens": int(usage_raw.get("total_tokens", 0) or 0),
        }

        return ProviderTurn(
            text=text,
            tool_calls=tool_calls,
            raw_message=message,
            usage=usage,
        )

    def build_tool_result_message(
        self, results: list[tuple[ToolCallRequest, dict[str, Any]]]
    ) -> list[dict[str, Any]]:
        return [
            {
                "role": "tool",
                "tool_call_id": call.id,
                "content": json.dumps(output, ensure_ascii=False),
            }
            for call, output in results
        ]


def build_provider(settings: AppSettings) -> LLMProvider:
    """Instantiate the configured LLM provider adapter."""
    if settings.provider == "openai_compatible":
        return OpenAICompatibleProvider(
            api_key=settings.openai_api_key,
            model=settings.model,
            base_url=settings.openai_base_url,
            temperature=settings.temperature,
        )
    return GeminiProvider(
        api_key=settings.gemini_api_key,
        model=settings.model,
        temperature=settings.temperature,
    )


def _clean_tts_text(raw_text: str) -> str:
    text = re.sub(r"```[\s\S]*?```", " kod bloki ", str(raw_text or ""))
    text = re.sub(r"!\[([^\]]*)\]\([^)]+\)", r" \1 ", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"https?://\S+", " ", text)
    text = re.sub(r"[#*_`>|]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:MAX_TTS_TEXT_CHARS]


def _ensure_wav_bytes(raw_bytes: bytes, mime_type: str = "") -> bytes:
    if raw_bytes.startswith(b"RIFF") and len(raw_bytes) > 44:
        return raw_bytes
    rate = 24000
    channels = 1
    rate_match = re.search(r"rate=(\d+)", mime_type or "", re.IGNORECASE)
    ch_match = re.search(r"channels=(\d+)", mime_type or "", re.IGNORECASE)
    if rate_match:
        rate = max(8000, min(96000, int(rate_match.group(1))))
    if ch_match:
        channels = max(1, min(2, int(ch_match.group(1))))
    bits_per_sample = 16
    byte_rate = rate * channels * bits_per_sample // 8
    block_align = channels * bits_per_sample // 8
    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",
        36 + len(raw_bytes),
        b"WAVE",
        b"fmt ",
        16,
        1,
        channels,
        rate,
        byte_rate,
        block_align,
        bits_per_sample,
        b"data",
        len(raw_bytes),
    )
    return header + raw_bytes


def synthesize_uzbek_speech(text: str, voice_id: str = "madina", *, api_key: str) -> bytes:
    """Synthesize speech audio (WAV bytes) for one of the configured Uzbek voices."""
    clean_voice = str(voice_id or "madina").strip().lower()
    voice_meta = _UZBEK_VOICE_MAP.get(clean_voice)
    if voice_meta is None:
        raise ValueError(f"Noto'g'ri ovoz tanlandi: {clean_voice}")

    clean_text = _clean_tts_text(text)
    if not clean_text:
        raise ValueError("O'qish uchun matn bo'sh.")

    clean_key = (api_key or "").strip()
    if not clean_key:
        raise ProviderConfigError("GEMINI_API_KEY sozlanmagan.")

    cache_key = (hashlib.sha256(clean_text.encode("utf-8")).hexdigest()[:16], clean_voice)
    with _TTS_CACHE_LOCK:
        cached = _TTS_CACHE.get(cache_key)
        if cached is not None:
            _TTS_CACHE.move_to_end(cache_key)
            return cached

    last_exc: Exception | None = None
    for model_name in TTS_MODELS:
        encoded_model = urllib.parse.quote(model_name, safe="")
        url = f"{GeminiProvider.BASE_URL}/{encoded_model}:generateContent"
        payload = {
            "contents": [{"role": "user", "parts": [{"text": clean_text}]}],
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "speechConfig": {
                    "voiceConfig": {
                        "prebuiltVoiceConfig": {"voiceName": voice_meta["gemini_voice"]}
                    }
                },
            },
        }
        try:
            data = _http_post_json(url, payload, headers={"x-goog-api-key": clean_key}, timeout=25)
            candidates = data.get("candidates") or []
            parts = (candidates[0].get("content") or {}).get("parts") or [] if candidates else []
            for part in parts:
                inline = part.get("inlineData") or part.get("inline_data")
                if isinstance(inline, dict) and inline.get("data"):
                    raw_audio = base64.b64decode(inline["data"])
                    wav_bytes = _ensure_wav_bytes(raw_audio, str(inline.get("mimeType") or inline.get("mime_type") or ""))
                    with _TTS_CACHE_LOCK:
                        _TTS_CACHE[cache_key] = wav_bytes
                        _TTS_CACHE.move_to_end(cache_key)
                        while len(_TTS_CACHE) > MAX_TTS_CACHE:
                            _TTS_CACHE.popitem(last=False)
                    return wav_bytes
            raise ProviderAPIError("TTS audio ma'lumoti bo'sh qaytdi.")
        except Exception as exc:
            last_exc = exc
            continue

    raise ProviderAPIError(f"Ovoz yaratishda xatolik: {last_exc}")
