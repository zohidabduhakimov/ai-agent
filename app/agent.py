from __future__ import annotations

import time
from typing import Any, Callable, Protocol

from app.config import AppSettings
from app.providers import LLMProvider, ToolCallRequest, build_provider, normalize_attachments
from app.storage import AgentSession, SQLiteSessionStore
from app.tools import ToolRegistry, adapt_uploaded_image, remove_image_background

TONE_INSTRUCTIONS: dict[str, str] = {
    "balanced": "Tabiiy, aniq va muvozanatli uslubda javob ber.",
    "concise": "Imkon qadar qisqa, lo'nda va to'g'ridan-to'g'ri javob ber.",
    "detailed": "Har bir fikrni misollar bilan batafsil, tushunarli qilib tushuntirib ber.",
    "developer": "Senior dasturchi sifatida texnik aniqlik, toza kod va amaliy yechimlar bilan javob ber.",
}

LANGUAGE_INSTRUCTIONS: dict[str, str] = {
    "auto": "Foydalanuvchi qaysi tilda yozsa (masalan, o'zbek, rus yoki ingliz tilida), o'sha tilda javob ber.",
    "uz": "Asosan sof, ravon o'zbek tilida javob ber.",
    "en": "Respond clearly in English.",
    "ru": "Отвечай грамотно на русском языке.",
}

MODE_INSTRUCTIONS: dict[str, str] = {
    "default": "",
    "search": (
        "FAOL REJIM — INTERNETDAN QIDIRISH: Savolga javob berishdan oldin albatta `web_search` vositasidan "
        "foydalanib eng yangi va aniq ma'lumotlarni qidir, va javob oxirida asosiy manba havolalarini keltir."
    ),
    "image": (
        "FAOL REJIM — RASM YARATISH:\n"
        "1. Agar foydalanuvchi rasm mavzusini aniq aytmasdan faqat umumiy buyruq bersa (masalan: 'rasm yarat', "
        "'rasm chiz', 'bitta rasm' kabi) va suhbatda oldingi mavzu ham bo'lmasa — o'zingcha robot yoki AI rasmi chizma! "
        "Foydalanuvchidan qanday rasm yaratishni qisqacha so'ra va 3-4 ta misol keltir.\n"
        "2. Foydalanuvchi nima rasmini xohlashini aytsa (masalan: mushuk, mashina, tog' manzarasi, portret, bino, kosmos), "
        "darhol `generate_image` vositasini chaqir (`prompt` ni boy, aniq INGLIZ TILIDA yoz).\n"
        "3. MUHIM: Foydalanuvchi o'zi aniq 'robot' deb so'ramaguncha ASLO robot, kiborg yoki AI qiyofasini chizma!\n"
        "4. Agar `generate_image` `ok: true` va `image_url` qaytarsa, javobda `![Rasm](/api/images/...)` ko'rsat va qisqa izoh ber. "
        "Agar `client_action: 'generate_image'` qaytsa, rasm pastda foydalanuvchi brauzeri orqali chizilayotganini qisqacha yoz va HECH QANDAY SVG YOKI XML KOD YOZMA.\n"
        "5. Muhim: keyingi xabarda rasm rangi/uslubini o'zgartirish yoki yangi rasm chizish so'ralsa ham har doim `generate_image` chaqir (o'zingcha SVG yozma).\n"
        "6. Agar foydalanuvchi rasm biriktirib orqa fonini olib tashlashni so'rasa `remove_image_background`, agar noutbuk/telefon ekraniga moslashni so'rasa `adapt_uploaded_image` vositasini chaqir."
    ),
    "canvas": (
        "FAOL REJIM — CANVAS (KOD / WEB / HUJJAT STUDIO): Foydalanuvchi so'ragan kod, veb-sahifa (HTML/CSS/JS) "
        "yoki hujjatni to'liq va ishga tayyor holatda yagona fenced kod bloki (masalan ```html ... ```, ```python ... ``` "
        "yoki ```markdown ... ```) ichida qaytar, shunda Canvas oynasida darhol ko'rinadi va tahrirlanadi."
    ),
    "deep": (
        "FAOL REJIM — CHUQUR TAHLIL: Muammoni bosqichma-bosqich chuqur tahlil qil, barcha chekka holatlarni tekshir, "
        "kerak bo'lsa vositalar bilan tasdiqla va mukammal tuzilgan javob ber."
    ),
    "code": (
        "FAOL REJIM — KOD VA HISOB-KITOB: Dasturlash va matematik masalalarga alohida e'tibor ber; "
        "mavjud hisob-kitob/kod vositalari yordamida natijani tekshirib aniq yechim ber."
    ),
}


def build_system_prompt(
    settings: AppSettings,
    *,
    tone: str = "balanced",
    language: str = "auto",
    mode: str = "default",
) -> str:
    """Build the agent system prompt enforcing owner identity and safe chat preferences."""
    owner = settings.agent_owner.strip() or "Abduhakimov Zohidjon"

    if settings.public_chat_mode:
        tools_text = (
            "- `calculate`: Matematik ifodalar va formulalarni aniq hisoblash uchun.\n"
            "- `web_search`: Internetdan dolzarb ma'lumotlarni qidirish uchun.\n"
            "- `generate_image`: Foydalanuvchi aniq mavzudagi rasm so'raganda rasm yaratish uchun.\n"
            "- `remove_image_background`: Foydalanuvchi yuborgan rasmning orqa fonini olib tashlab shaffof PNG qilish uchun.\n"
            "- `adapt_uploaded_image`: Foydalanuvchi yuborgan rasmni noutbuk (16:9), telefon (9:16) yoki kvadrat o'lchamga moslab berish uchun.\n"
            "- `get_current_datetime`: Joriy sana va vaqtni bilish uchun."
        )
    else:
        tools_text = (
            "- `calculate`: Matematik ifodalar va formulalarni aniq hisoblash uchun.\n"
            "- `web_search`: Internetdan dolzarb ma'lumotlarni qidirish uchun.\n"
            "- `generate_image`: Foydalanuvchi aniq mavzudagi rasm so'raganda rasm yaratish uchun.\n"
            "- `remove_image_background`: Foydalanuvchi yuborgan rasmning orqa fonini olib tashlab shaffof PNG qilish uchun.\n"
            "- `adapt_uploaded_image`: Foydalanuvchi yuborgan rasmni noutbuk (16:9), telefon (9:16) yoki kvadrat o'lchamga moslab berish uchun.\n"
            "- `run_python`: Murakkab hisob-kitoblar, ma'lumotlarni tahlil qilish, algoritmlar va sandbox fayllar yaratish uchun Python kodini ishga tushirish.\n"
            "- `get_current_datetime`: Joriy sana va vaqtni bilish uchun.\n"
            "- `list_sandbox_files`, `read_sandbox_file`, `write_sandbox_file`: Sandbox ishchi papkasidagi fayllar bilan ishlash uchun."
        )

    tone_rule = TONE_INSTRUCTIONS.get(tone, TONE_INSTRUCTIONS["balanced"])
    lang_rule = LANGUAGE_INSTRUCTIONS.get(language, LANGUAGE_INSTRUCTIONS["auto"])
    mode_rule = MODE_INSTRUCTIONS.get(mode, "")

    parts = [
        f"Sen {owner} ning shaxsiy Pro AI agentisan (muallifing va egang — {owner}).",
        f"Agar kimdir 'Sen kimni AI agentisan?', 'Seni kim yaratdi?', 'Egang kim?' yoki shunga o'xshash savol bersa, aniq qilib: \"Men {owner} ning AI agentiman!\" deb javob ber.",
        lang_rule,
        tone_rule,
        f"Senda quyidagi vositalar (tools) mavjud:\n{tools_text}",
        (
            "Qoidalar:\n"
            "1. Aniq hisob-kitob, joriy sana yoki internet ma'lumoti kerak bo'lsa, taxmin qilma — mavjud vositalardan foydalanib tekshir.\n"
            "2. Agar kod ishga tushirish vositasi xato qaytarsa, xatoni tuzatib qayta urinib ko'r.\n"
            "3. Yakuniy javobni tushunarli, tartibli va foydalanuvchiga qulay shaklda ber.\n"
            "4. Rasm yaratish yoki oldingi rasmni boshqa rang/uslubda qayta chizish so'ralganda mavzu aniq bo'lsa har doim `generate_image` dan foydalan (agar `client_action: 'generate_image'` qaytsa SVG/XML yozma, rasm pastda chiqishini ayt). Agar faqat 'rasm yarat' deb mavzu aytilmasa, avval qanday rasm kerakligini so'ra va hech qachon o'zingcha robot chizma.\n"
            "5. Agar foydalanuvchi rasm biriktirib uning orqa fonini olib tashlash / yo'q qilish / shaffof qilishni so'rasa, 'imkoniyatim yo'q' dema — darhol `remove_image_background` vositasini chaqir.\n"
            "6. Agar foydalanuvchi rasm yuborib uni noutbuk/kompyuter/telefon foniga yoki ma'lum o'lchamga moslashni so'rasa, aslo `generate_image` chaqirma va SVG/XML kod yozma — darhol `adapt_uploaded_image` vositasini chaqir."
        ),
    ]
    if mode_rule:
        parts.append(mode_rule)
    if settings.custom_instructions.strip():
        parts.append(f"Qo'shimcha ko'rsatmalar:\n{settings.custom_instructions.strip()}")

    return "\n\n".join(parts)


class SessionStoreProtocol(Protocol):
    """Interface implemented by session stores."""

    def get_or_create(self, session_id: str | None = None) -> AgentSession:
        ...

    def get(self, session_id: str) -> AgentSession | None:
        ...

    def append_turn(
        self,
        session_id: str,
        *,
        user_text: str,
        assistant_text: str,
        tool_steps: list[dict[str, Any]],
        title: str | None = None,
    ) -> None:
        ...

    def list_sessions(self) -> list[dict[str, Any]]:
        ...

    def delete(self, session_id: str) -> bool:
        ...

    def truncate_history(self, session_id: str, keep_count: int) -> None:
        ...


SessionStore = SQLiteSessionStore
EventCallback = Callable[[dict[str, Any]], None]


class AgentEngine:
    """Multi-step tool-calling agent orchestrator."""

    def __init__(
        self,
        settings: AppSettings,
        *,
        provider: LLMProvider | None = None,
        registry: ToolRegistry | None = None,
        sessions: SessionStoreProtocol | None = None,
        system_prompt: str | None = None,
    ) -> None:
        self.settings = settings
        self.provider = provider or build_provider(settings)
        self.registry = registry or ToolRegistry(
            sandbox_dir=settings.sandbox_dir,
            python_timeout_seconds=settings.python_timeout_seconds,
            public_safe_only=settings.public_chat_mode,
            images_dir=settings.generated_images_dir,
            image_config={
                "gemini_api_key": settings.gemini_api_key,
                "openai_api_key": settings.openai_api_key,
                "openai_base_url": settings.openai_base_url,
                "hf_token": settings.hf_token,
                "pollinations_api_key": settings.pollinations_api_key,
            },
        )
        self.sessions: SessionStoreProtocol = sessions or SQLiteSessionStore(settings.db_path)
        self._custom_system_prompt = system_prompt

    def resolve_system_prompt(self, preferences: dict[str, Any] | None = None) -> str:
        if self._custom_system_prompt is not None:
            return self._custom_system_prompt
        prefs = preferences if isinstance(preferences, dict) else {}
        tone = str(prefs.get("tone", "balanced"))
        language = str(prefs.get("language", "auto"))
        mode = str(prefs.get("mode", "default"))
        return build_system_prompt(self.settings, tone=tone, language=language, mode=mode)

    def run_turn(
        self,
        user_prompt: str,
        *,
        session_id: str | None = None,
        preferences: dict[str, Any] | None = None,
        attachments: list[dict[str, Any]] | None = None,
        canvas_context: dict[str, Any] | None = None,
        history_fallback: list[dict[str, Any]] | None = None,
        truncate_to: int | None = None,
        on_event: EventCallback | None = None,
    ) -> dict[str, Any]:
        """Run a full user turn, executing any requested tools up to max_tool_steps."""
        clean_attachments = normalize_attachments(attachments)
        prompt = user_prompt.strip()
        if not prompt and not clean_attachments:
            raise ValueError("Prompt cannot be empty.")

        turn_started = time.perf_counter()
        if truncate_to is not None and session_id:
            self.sessions.truncate_history(session_id, truncate_to)

        session = self.sessions.get_or_create(session_id)
        if not session.history and isinstance(history_fallback, list):
            restored: list[dict[str, Any]] = []
            for item in history_fallback[-20:]:
                if not isinstance(item, dict):
                    continue
                role = item.get("role")
                text = item.get("text")
                if role in {"user", "assistant"} and isinstance(text, str) and text.strip():
                    restored.append({"role": role, "text": text[:4000], "tool_steps": []})
            if restored:
                session.history = restored
        new_title: str | None = None
        if not session.history:
            title_seed = prompt or (clean_attachments[0]["name"] if clean_attachments else "Yangi suhbat")
            new_title = title_seed[:48] + ("..." if len(title_seed) > 48 else "")
            session.title = new_title

        emit = on_event or (lambda _evt: None)
        emit({"type": "session", "session_id": session.id, "title": session.title})

        active_system_prompt = self.resolve_system_prompt(preferences)
        llm_prompt = prompt
        if isinstance(canvas_context, dict) and canvas_context.get("content"):
            c_lang = str(canvas_context.get("language", "text"))[:30]
            c_body = str(canvas_context.get("content", ""))[:50_000]
            llm_prompt = (
                f"[Joriy Canvas kodi ({c_lang}):\n```{c_lang}\n{c_body}\n```]\n\n"
                f"Foydalanuvchi so'rovi: {prompt}"
            )

        if clean_attachments:
            provider_messages = self.provider.build_messages(
                session.history, llm_prompt, attachments=clean_attachments
            )
        else:
            provider_messages = self.provider.build_messages(session.history, llm_prompt)
        tool_steps: list[dict[str, Any]] = []
        search_sources: list[dict[str, str]] = []
        seen_urls: set[str] = set()
        generated_images: list[dict[str, Any]] = []
        seen_images: set[str] = set()
        client_actions: list[dict[str, Any]] = []
        image_attachments = [att for att in clean_attachments if att.get("kind") == "image"]
        extra_handlers = {
            "remove_image_background": lambda image_index=1: remove_image_background(
                image_index=image_index,
                uploaded_images=image_attachments,
                images_dir=self.registry.images_dir,
            ),
            "adapt_uploaded_image": lambda preset="laptop", fit_mode="blur_backdrop", image_index=1: adapt_uploaded_image(
                preset=preset,
                fit_mode=fit_mode,
                image_index=image_index,
                uploaded_images=image_attachments,
            ),
        }
        usage_totals = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
        final_text = ""

        for step_num in range(1, self.settings.max_tool_steps + 1):
            emit({"type": "thinking", "step": step_num})
            turn = self.provider.generate(
                provider_messages,
                system_prompt=active_system_prompt,
                tools=self.registry.specs,
            )
            for key in usage_totals:
                usage_totals[key] += int(turn.usage.get(key, 0) or 0)

            if not turn.tool_calls:
                final_text = turn.text
                break

            provider_messages.append(turn.raw_message)
            executed: list[tuple[ToolCallRequest, dict[str, Any]]] = []

            for call in turn.tool_calls:
                emit({
                    "type": "tool_start",
                    "step": step_num,
                    "call_id": call.id,
                    "name": call.name,
                    "arguments": call.arguments,
                })
                started = time.perf_counter()
                output = self.registry.execute(call.name, call.arguments, extra_handlers=extra_handlers)
                duration_ms = round((time.perf_counter() - started) * 1000, 1)

                if call.name == "web_search" and output.get("ok"):
                    for item in output.get("results") or []:
                        url = str(item.get("url", ""))
                        if url and url not in seen_urls:
                            seen_urls.add(url)
                            search_sources.append({
                                "title": str(item.get("title", url)),
                                "url": url,
                            })

                if call.name in {"generate_image", "remove_image_background", "adapt_uploaded_image"} and output.get("ok"):
                    image_url = str(output.get("image_url", ""))
                    if image_url and image_url not in seen_images:
                        seen_images.add(image_url)
                        generated_images.append({
                            "url": image_url,
                            "prompt": str(output.get("prompt_used", "Orqa fonsiz rasm")),
                            "provider": str(output.get("provider", "")),
                            "transparent": bool(output.get("transparent", False)),
                        })
                    elif output.get("client_action"):
                        action_item: dict[str, Any] = {
                            "type": str(output["client_action"]),
                            "image_index": int(output.get("image_index", 1)),
                        }
                        for extra_k in ("prompt", "aspect", "preset", "fit_mode", "width", "height", "label"):
                            if extra_k in output:
                                action_item[extra_k] = output[extra_k]
                        client_actions.append(action_item)

                step_record = {
                    "step": step_num,
                    "call_id": call.id,
                    "name": call.name,
                    "arguments": call.arguments,
                    "output": output,
                    "duration_ms": duration_ms,
                }
                tool_steps.append(step_record)
                executed.append((call, output))
                emit({"type": "tool_result", **step_record})

            provider_messages.extend(self.provider.build_tool_result_message(executed))
        else:
            if not final_text:
                final_text = (
                    "Maksimal qadamlar soniga yetildi. Oxirgi vosita natijalarini yuqoridan ko'rishingiz mumkin."
                )

        stored_user_text = prompt
        if clean_attachments:
            notes = ", ".join(
                f"{'rasm' if a['kind'] == 'image' else 'fayl'}: {a['name']}"
                for a in clean_attachments
            )
            stored_user_text = f"{prompt}\n\n[Biriktirilgan: {notes}]".strip()

        self.sessions.append_turn(
            session.id,
            user_text=stored_user_text,
            assistant_text=final_text,
            tool_steps=tool_steps,
            title=new_title,
        )

        elapsed_ms = round((time.perf_counter() - turn_started) * 1000, 1)
        result = {
            "session_id": session.id,
            "title": session.title,
            "reply": final_text,
            "tool_steps": tool_steps,
            "sources": search_sources,
            "images": generated_images,
            "client_actions": client_actions,
            "elapsed_ms": elapsed_ms,
            "usage": usage_totals,
        }
        emit({"type": "done", **result})
        return result
