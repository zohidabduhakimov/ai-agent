from __future__ import annotations

import json
import sys

from app.agent import AgentEngine
from app.config import load_settings
from app.providers import ProviderError


def main() -> int:
    settings = load_settings()
    engine = AgentEngine(settings)
    session_id: str | None = None

    print("==========================================")
    print("  AI Agent (CLI rejimi)")
    print(f"  Provayder: {settings.provider} | Model: {settings.model}")
    print("  Chiqish uchun 'exit' yoki 'quit' yozing.")
    print("==========================================\n")

    def on_event(evt: dict) -> None:
        kind = evt.get("type")
        if kind == "tool_start":
            args_str = json.dumps(evt.get("arguments", {}), ensure_ascii=False)
            print(f"  [Tool -> {evt['name']}] {args_str}")
        elif kind == "tool_result":
            ok = evt.get("output", {}).get("ok", True)
            status = "OK" if ok else "ERR"
            print(f"  [Tool <- {evt['name']} ({status}, {evt.get('duration_ms')}ms)]")

    while True:
        try:
            user_input = input("Siz: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nXayr!")
            return 0

        if not user_input:
            continue
        if user_input.lower() in {"exit", "quit", "q"}:
            print("Xayr!")
            return 0

        try:
            result = engine.run_turn(user_input, session_id=session_id, on_event=on_event)
            session_id = result["session_id"]
            print(f"\nAgent: {result['reply']}\n")
        except ProviderError as exc:
            print(f"\n[Xatolik]: {exc}\n", file=sys.stderr)


if __name__ == "__main__":
    raise SystemExit(main())
