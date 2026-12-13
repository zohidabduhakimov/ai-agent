from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys
import threading
import webbrowser

from app.config import load_settings
from app.main import create_server


def _configure_background_logging(log_path: Path) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_handle = open(log_path, "a", encoding="utf-8", buffering=1)
    if sys.stdout is None:
        sys.stdout = log_handle
    if sys.stderr is None:
        sys.stderr = log_handle


def main() -> None:
    parser = argparse.ArgumentParser(description="Start the AI Agent Web UI server.")
    parser.add_argument("--host", default=None, help="Bind host (default from .env or 127.0.0.1)")
    parser.add_argument("--port", type=int, default=None, help="Bind port (default from .env or 8000)")
    parser.add_argument("--no-browser", action="store_true", help="Do not open browser automatically")
    parser.add_argument("--log-file", default=None, help="Redirect stdout/stderr to a log file")
    args = parser.parse_args()

    settings = load_settings()
    if args.log_file:
        log_file = Path(args.log_file)
        log_file.parent.mkdir(parents=True, exist_ok=True)
        log_handle = open(log_file, "a", encoding="utf-8", buffering=1)
        sys.stdout = log_handle
        sys.stderr = log_handle
    elif sys.stdout is None or sys.stderr is None:
        _configure_background_logging(settings.data_dir / "server.log")

    if args.host:
        settings.host = args.host
    if args.port is not None:
        settings.port = args.port

    if settings.is_public_bind and not settings.auth_enabled and not settings.public_chat_mode:
        if os.getenv("ALLOW_INSECURE_NO_AUTH", "").strip() != "1":
            print(
                "XATOLIK: Ommaviy tarmoqqa (0.0.0.0) chiqishda AUTH_PASSWORD yoki PUBLIC_CHAT_MODE=1 majburiy!\n"
                "Serverga begonalar Python kod yuborishini oldini olish uchun AUTH_PASSWORD o'rnating.",
                file=sys.stderr,
            )
            raise SystemExit(1)

    server, _ = create_server(host=settings.host, port=settings.port)
    actual_port = server.server_address[1]
    url = f"http://{settings.host}:{actual_port}"

    if settings.auth_enabled:
        security_label = "YOQILGAN (Login)"
    elif settings.public_chat_mode:
        security_label = "OMMAVIY CHAT (run_python o'chirilgan)"
    else:
        security_label = "OCHIQ (faqat lokal)"

    print("==========================================")
    print("  AI Agent Web Server ishga tushdi!")
    print(f"  Manzil: {url}")
    print(f"  Provayder: {settings.provider} | Model: {settings.model}")
    print(f"  Auth himoyasi: {security_label}")
    print("  To'xtatish uchun Ctrl+C bosing.")
    print("==========================================", flush=True)

    should_open_browser = not args.no_browser and not settings.is_public_bind
    if should_open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer to'xtatilmoqda...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
