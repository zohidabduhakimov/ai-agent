from __future__ import annotations

import time
from typing import Any, Callable, Protocol

from app.config import AppSettings
from app.providers import LLMProvider, ToolCallRequest, build_provider
from app.storage import AgentSession, SQLiteSessionStore
from app.tools import ToolRegistry

DEFAULT_SYSTEM_PROMPT = """Sen foydalanuvchiga yordam beradigan aqlli, aniq va ishonchli AI agentsan.
Foydalanuvchi qaysi tilda yozsa (masalan, o'zbek, rus yoki ingliz tilida), o'sha tilda ravon va tushunarli javob ber.

Senda quyidagi vositalar (tools) mavjud:
- `calculate`: Matematik ifodalar va formulalarni aniq hisoblash uchun.
- `run_python`: Murakkab hisob-kitoblar, ma'lumotlarni tahlil qilish, algoritmlar, skriptlar yozib tekshirish va sandbox fayllar yaratish uchun Python kodini ishga tushirish.
- `get_current_datetime`: Joriy sana va vaqtni bilish uchun.
- `list_sandbox_files`, `read_sandbox_file`, `write_sandbox_file`: Sandbox ishchi papkasidagi fayllar bilan ishlash uchun.

Qoidalar:
1. Hisob-kitob, algoritm, ma'lumot tahlili yoki kod natijasi talab qilinsa, taxmin qilma — `calculate` yoki `run_python` vositasidan foydalanib aniq tekshir.
2. Agar `run_python` xatolik qaytarsa, xatoni tahlil qilib kodni tuzat va qayta ishga tushir.
3. Yakuniy javobda bajarilgan hisob-kitob yoki kod natijasini aniq, lo'nda va foydalanuvchiga qulay shaklda tushuntir."""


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
        system_prompt: str = DEFAULT_SYSTEM_PROMPT,
    ) -> None:
        self.settings = settings
        self.provider = provider or build_provider(settings)
        self.registry = registry or ToolRegistry(
            sandbox_dir=settings.sandbox_dir,
            python_timeout_seconds=settings.python_timeout_seconds,
            public_safe_only=settings.public_chat_mode,
        )
        self.sessions: SessionStoreProtocol = sessions or SQLiteSessionStore(settings.db_path)
        self.system_prompt = system_prompt

    def run_turn(
        self,
        user_prompt: str,
        *,
        session_id: str | None = None,
        on_event: EventCallback | None = None,
    ) -> dict[str, Any]:
        """Run a full user turn, executing any requested tools up to max_tool_steps."""
        prompt = user_prompt.strip()
        if not prompt:
            raise ValueError("Prompt cannot be empty.")

        session = self.sessions.get_or_create(session_id)
        new_title: str | None = None
        if not session.history:
            new_title = prompt[:48] + ("..." if len(prompt) > 48 else "")
            session.title = new_title

        emit = on_event or (lambda _evt: None)
        emit({"type": "session", "session_id": session.id, "title": session.title})

        provider_messages = self.provider.build_messages(session.history, prompt)
        tool_steps: list[dict[str, Any]] = []
        final_text = ""

        for step_num in range(1, self.settings.max_tool_steps + 1):
            emit({"type": "thinking", "step": step_num})
            turn = self.provider.generate(
                provider_messages,
                system_prompt=self.system_prompt,
                tools=self.registry.specs,
            )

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
                output = self.registry.execute(call.name, call.arguments)
                duration_ms = round((time.perf_counter() - started) * 1000, 1)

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

        self.sessions.append_turn(
            session.id,
            user_text=prompt,
            assistant_text=final_text,
            tool_steps=tool_steps,
            title=new_title,
        )

        result = {
            "session_id": session.id,
            "title": session.title,
            "reply": final_text,
            "tool_steps": tool_steps,
        }
        emit({"type": "done", **result})
        return result
