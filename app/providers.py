from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Any, Protocol
import urllib.error
import urllib.parse
import urllib.request

from app.config import AppSettings
from app.tools import ToolSpec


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


class LLMProvider(Protocol):
    """Protocol implemented by LLM backend adapters."""

    def build_messages(self, history: list[dict[str, Any]], user_prompt: str) -> list[dict[str, Any]]:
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

    def build_messages(self, history: list[dict[str, Any]], user_prompt: str) -> list[dict[str, Any]]:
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
        contents.append({"role": "user", "parts": [{"text": user_prompt}]})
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

        return ProviderTurn(
            text="\n".join(chunk for chunk in text_chunks if chunk).strip(),
            tool_calls=tool_calls,
            raw_message=content,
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
        return [{"role": "function", "parts": parts}]


class OpenAICompatibleProvider:
    """OpenAI / Ollama / OpenRouter compatible chat completions adapter."""

    def __init__(self, api_key: str, model: str, base_url: str, *, temperature: float = 0.7) -> None:
        self.api_key = api_key.strip()
        self.model = model.strip()
        self.base_url = base_url.rstrip("/")
        self.temperature = temperature

    def build_messages(self, history: list[dict[str, Any]], user_prompt: str) -> list[dict[str, Any]]:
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
        messages.append({"role": "user", "content": user_prompt})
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

        return ProviderTurn(
            text=text,
            tool_calls=tool_calls,
            raw_message=message,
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
