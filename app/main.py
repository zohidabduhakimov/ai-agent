from __future__ import annotations

from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
import re
import threading
from typing import Any
from urllib.parse import unquote, urlparse

from app.agent import AgentEngine
from app.auth import SESSION_COOKIE_NAME, SESSION_TTL_SECONDS, AuthManager
from app.config import (
    BASE_DIR,
    AppSettings,
    get_public_config,
    load_settings,
    update_env_settings,
)
from app.providers import ProviderAPIError, ProviderConfigError, synthesize_uzbek_speech
from app.storage import SQLiteSessionStore
from app.tools import list_sandbox_files

STATIC_DIR = BASE_DIR / "static"
MAX_BODY_BYTES = 16_777_216  # 16 MiB (supports image attachments)

mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("image/svg+xml", ".svg")
mimetypes.add_type("image/webp", ".webp")
mimetypes.add_type("application/manifest+json", ".webmanifest")


class AppContainer:
    """Thread-safe container holding mutable settings, auth manager, and SQLite session store."""

    def __init__(self, settings: AppSettings | None = None, engine: AgentEngine | None = None) -> None:
        self._lock = threading.Lock()
        self.settings = settings or load_settings()
        self.sessions = engine.sessions if engine is not None else SQLiteSessionStore(self.settings.db_path)
        self.auth = AuthManager(self.settings)
        self._engine = engine or AgentEngine(self.settings, sessions=self.sessions)

    def get_engine(self) -> AgentEngine:
        with self._lock:
            return self._engine

    def reload_settings(self, new_settings: AppSettings) -> None:
        with self._lock:
            self.settings = new_settings
            self.auth = AuthManager(self.settings)
            self._engine = AgentEngine(self.settings, sessions=self.sessions)


def _format_sse(event_type: str, data: dict[str, Any]) -> bytes:
    payload = json.dumps(data, ensure_ascii=False)
    return f"event: {event_type}\ndata: {payload}\n\n".encode("utf-8")


def _extract_cookie(headers: Any, name: str) -> str | None:
    raw_cookie = headers.get("Cookie")
    if not raw_cookie:
        return None
    cookie = SimpleCookie()
    try:
        cookie.load(raw_cookie)
    except Exception:
        return None
    morsel = cookie.get(name)
    return morsel.value if morsel is not None else None


def _is_insecure_public_exposure(settings: AppSettings) -> bool:
    if not settings.is_public_bind or settings.auth_enabled or settings.public_chat_mode:
        return False
    return os.getenv("ALLOW_INSECURE_NO_AUTH", "").strip() != "1"


def make_handler(container: AppContainer) -> type[BaseHTTPRequestHandler]:
    """Create a request handler bound to the provided AppContainer."""

    class AgentHTTPHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _client_ip(self) -> str:
            forwarded = self.headers.get("X-Forwarded-For", "").split(",")[0].strip()
            return forwarded or self.client_address[0]

        def _is_https(self) -> bool:
            proto = self.headers.get("X-Forwarded-Proto", "").strip().lower()
            return proto == "https"

        def _send_bytes(
            self,
            status: int,
            content_type: str,
            body: bytes,
            extra_headers: list[tuple[str, str]] | None = None,
        ) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            for header_name, header_val in extra_headers or []:
                self.send_header(header_name, header_val)
            self.end_headers()
            self.wfile.write(body)

        def _send_json(
            self,
            status: int,
            payload: Any,
            extra_headers: list[tuple[str, str]] | None = None,
        ) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self._send_bytes(status, "application/json; charset=utf-8", body, extra_headers=extra_headers)

        def _read_json_body(self) -> dict[str, Any]:
            raw_len = self.headers.get("Content-Length")
            if not raw_len:
                return {}
            try:
                length = int(raw_len)
            except ValueError as exc:
                raise ValueError("Invalid Content-Length header.") from exc
            if length < 0 or length > MAX_BODY_BYTES:
                raise OverflowError("Request payload is too large.")
            raw_bytes = self.rfile.read(length)
            if not raw_bytes:
                return {}
            try:
                parsed = json.loads(raw_bytes.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ValueError("Request body must be valid JSON.") from exc
            if not isinstance(parsed, dict):
                raise ValueError("JSON payload must be an object.")
            return parsed

        def _authenticated_user(self) -> str | None:
            if not container.auth.enabled:
                return container.settings.auth_username
            token = _extract_cookie(self.headers, SESSION_COOKIE_NAME)
            return container.auth.verify_session_token(token)

        def _require_access(self) -> bool:
            if _is_insecure_public_exposure(container.settings):
                self._send_json(
                    HTTPStatus.SERVICE_UNAVAILABLE,
                    {
                        "error": "Ommaviy serverda AUTH_PASSWORD sozlanmagan. Xavfsizlik uchun AUTH_PASSWORD o'rnating.",
                        "code": "auth_not_configured",
                    },
                )
                return False
            if container.auth.enabled and self._authenticated_user() is None:
                self._send_json(
                    HTTPStatus.UNAUTHORIZED,
                    {"error": "Tizimga kirish talab qilinadi.", "code": "auth_required"},
                )
                return False
            return True

        def _serve_static(self, rel_path: str) -> None:
            root = STATIC_DIR.resolve()
            clean = unquote(rel_path).lstrip("/")
            if not clean:
                clean = "index.html"
            target = (root / clean).resolve()
            if not target.is_relative_to(root) or not target.exists() or not target.is_file():
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Static file not found."})
                return
            mime_type, _ = mimetypes.guess_type(str(target))
            content_type = mime_type or "application/octet-stream"
            if content_type.startswith("text/") or content_type == "application/javascript":
                content_type += "; charset=utf-8"
            self._send_bytes(HTTPStatus.OK, content_type, target.read_bytes())

        def _resolve_generated_image(self, path: str) -> Path | None:
            if not path.startswith("/api/images/"):
                return None
            image_name = unquote(path[len("/api/images/"):]).strip("/")
            if not re.fullmatch(r"img_[0-9a-f]{16,32}\.(?:png|jpe?g|webp)", image_name):
                return None
            images_root = container.settings.generated_images_dir.resolve()
            target = (images_root / image_name).resolve()
            if not target.is_relative_to(images_root) or not target.exists() or not target.is_file():
                return None
            return target

        def do_HEAD(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path in {"/", "/index.html", "/api/health"}:
                self.send_response(HTTPStatus.OK)
                self.end_headers()
                return
            if parsed.path.startswith("/api/images/"):
                target = self._resolve_generated_image(parsed.path)
                if target is None:
                    self.send_response(HTTPStatus.NOT_FOUND)
                    self.end_headers()
                    return
                mime_type, _ = mimetypes.guess_type(str(target))
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", mime_type or "application/octet-stream")
                self.send_header("Content-Length", str(target.stat().st_size))
                self.end_headers()
                return
            self.send_response(HTTPStatus.NOT_FOUND)
            self.end_headers()

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path

            if path == "/" or path == "/index.html":
                self._serve_static("index.html")
                return
            if path.startswith("/static/"):
                self._serve_static(path[len("/static/"):])
                return

            settings = container.settings

            if path == "/api/health":
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "status": "ok",
                        "auth_enabled": settings.auth_enabled,
                    },
                )
                return

            if path == "/api/auth/me":
                user = self._authenticated_user()
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "auth_enabled": settings.auth_enabled,
                        "authenticated": user is not None,
                        "username": user,
                        "public_auth_missing": _is_insecure_public_exposure(settings),
                    },
                )
                return

            if not self._require_access():
                return

            engine = container.get_engine()

            if path == "/api/config":
                self._send_json(HTTPStatus.OK, get_public_config(settings))
                return

            if path == "/api/tools":
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "tools": [
                            {
                                "name": spec.name,
                                "description": spec.description,
                                "parameters": spec.parameters,
                            }
                            for spec in engine.registry.specs
                        ]
                    },
                )
                return

            if path == "/api/sandbox":
                if settings.public_chat_mode and not container.auth.enabled:
                    self._send_json(HTTPStatus.OK, {"ok": True, "files": []})
                    return
                self._send_json(
                    HTTPStatus.OK,
                    list_sandbox_files(sandbox_dir=settings.sandbox_dir),
                )
                return

            if path == "/api/sessions":
                if settings.public_chat_mode and not container.auth.enabled:
                    self._send_json(HTTPStatus.OK, {"sessions": []})
                    return
                self._send_json(HTTPStatus.OK, {"sessions": container.sessions.list_sessions()})
                return

            if path.startswith("/api/sessions/"):
                session_id = unquote(path[len("/api/sessions/"):]).strip("/")
                session = container.sessions.get(session_id)
                if session is None:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "Session not found."})
                    return
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "id": session.id,
                        "title": session.title,
                        "created_at": session.created_at,
                        "history": session.history,
                    },
                )
                return

            if path.startswith("/api/images/"):
                target = self._resolve_generated_image(path)
                if target is None:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "Image not found."})
                    return
                mime_type, _ = mimetypes.guess_type(str(target))
                self._send_bytes(HTTPStatus.OK, mime_type or "application/octet-stream", target.read_bytes())
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found."})

        def do_DELETE(self) -> None:
            if not self._require_access():
                return
            parsed = urlparse(self.path)
            path = parsed.path
            if path.startswith("/api/sessions/"):
                session_id = unquote(path[len("/api/sessions/"):]).strip("/")
                deleted = container.sessions.delete(session_id)
                if not deleted:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "Session not found."})
                    return
                self._send_json(HTTPStatus.OK, {"ok": True, "deleted": session_id})
                return
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found."})

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path

            try:
                body = self._read_json_body()
            except OverflowError as exc:
                self._send_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": str(exc)})
                return
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return

            if path == "/api/auth/login":
                client_ip = self._client_ip()
                blocked, retry_after = container.auth.rate_limiter.check_blocked(client_ip)
                if blocked:
                    self._send_json(
                        HTTPStatus.TOO_MANY_REQUESTS,
                        {"error": f"Juda ko'p urinish. {retry_after} soniyadan keyin qayta urining."},
                        extra_headers=[("Retry-After", str(retry_after))],
                    )
                    return

                username = str(body.get("username", container.settings.auth_username))
                password = str(body.get("password", ""))
                if not container.auth.verify_credentials(username, password):
                    container.auth.rate_limiter.record_failure(client_ip)
                    self._send_json(
                        HTTPStatus.UNAUTHORIZED,
                        {"error": "Login yoki parol noto'g'ri."},
                    )
                    return

                container.auth.rate_limiter.reset(client_ip)
                token = container.auth.create_session_token(container.settings.auth_username)
                cookie_parts = [
                    f"{SESSION_COOKIE_NAME}={token}",
                    "HttpOnly",
                    "SameSite=Lax",
                    "Path=/",
                    f"Max-Age={SESSION_TTL_SECONDS}",
                ]
                if self._is_https():
                    cookie_parts.append("Secure")
                self._send_json(
                    HTTPStatus.OK,
                    {"ok": True, "username": container.settings.auth_username},
                    extra_headers=[("Set-Cookie", "; ".join(cookie_parts))],
                )
                return

            if path == "/api/auth/logout":
                cookie_parts = [
                    f"{SESSION_COOKIE_NAME}=",
                    "HttpOnly",
                    "SameSite=Lax",
                    "Path=/",
                    "Max-Age=0",
                ]
                if self._is_https():
                    cookie_parts.append("Secure")
                self._send_json(
                    HTTPStatus.OK,
                    {"ok": True},
                    extra_headers=[("Set-Cookie", "; ".join(cookie_parts))],
                )
                return

            if not self._require_access():
                return

            if path == "/api/config":
                if container.settings.public_chat_mode and not container.auth.enabled:
                    self._send_json(
                        HTTPStatus.FORBIDDEN,
                        {"error": "Ommaviy rejimda sozlamalarni o'zgartirish taqiqlangan."},
                    )
                    return
                try:
                    updated = update_env_settings(
                        provider=body.get("provider"),
                        model=body.get("model"),
                        gemini_api_key=body.get("gemini_api_key"),
                        openai_api_key=body.get("openai_api_key"),
                        openai_base_url=body.get("openai_base_url"),
                        agent_owner=body.get("agent_owner"),
                        temperature=body.get("temperature"),
                        custom_instructions=body.get("custom_instructions"),
                    )
                    updated.sandbox_dir = container.settings.sandbox_dir
                    updated.data_dir = container.settings.data_dir
                    container.reload_settings(updated)
                    self._send_json(HTTPStatus.OK, get_public_config(updated))
                except ValueError as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return

            if path == "/api/tts":
                text = body.get("text", "")
                voice = body.get("voice", "madina")
                if not isinstance(text, str) or not isinstance(voice, str):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "text va voice matn bo'lishi kerak."})
                    return
                try:
                    wav_bytes = synthesize_uzbek_speech(
                        text,
                        voice,
                        api_key=container.settings.gemini_api_key,
                    )
                    self._send_bytes(HTTPStatus.OK, "audio/wav", wav_bytes)
                except ValueError as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                except (ProviderConfigError, ProviderAPIError) as exc:
                    self._send_json(HTTPStatus.BAD_GATEWAY, {"error": str(exc), "fallback": "browser"})
                return

            if path == "/api/chat":
                message = body.get("message", "")
                session_id = body.get("session_id")
                preferences = body.get("preferences")
                attachments = body.get("attachments")
                canvas_context = body.get("canvas_context")
                history_fallback = body.get("history_fallback")
                truncate_to = body.get("truncate_to")
                if not isinstance(message, str):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Message must be a string."})
                    return
                if not message.strip() and not attachments:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Message cannot be empty."})
                    return
                if session_id is not None and not isinstance(session_id, str):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "session_id must be a string."})
                    return
                if preferences is not None and not isinstance(preferences, dict):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "preferences must be an object."})
                    return
                if canvas_context is not None and not isinstance(canvas_context, dict):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "canvas_context must be an object."})
                    return
                if history_fallback is not None and not isinstance(history_fallback, list):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "history_fallback must be a list."})
                    return
                if truncate_to is not None and (isinstance(truncate_to, bool) or not isinstance(truncate_to, int)):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "truncate_to must be an integer."})
                    return

                engine = container.get_engine()
                try:
                    result = engine.run_turn(
                        message,
                        session_id=session_id,
                        preferences=preferences,
                        attachments=attachments,
                        canvas_context=canvas_context,
                        history_fallback=history_fallback,
                        truncate_to=truncate_to,
                    )
                    self._send_json(HTTPStatus.OK, result)
                except ProviderConfigError as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc), "code": "config_error"})
                except ProviderAPIError as exc:
                    self._send_json(HTTPStatus.BAD_GATEWAY, {"error": str(exc), "code": "api_error"})
                except ValueError as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc), "code": "bad_request"})
                return

            if path == "/api/chat/stream":
                message = body.get("message", "")
                session_id = body.get("session_id")
                preferences = body.get("preferences")
                attachments = body.get("attachments")
                canvas_context = body.get("canvas_context")
                history_fallback = body.get("history_fallback")
                truncate_to = body.get("truncate_to")
                if not isinstance(message, str):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Message must be a string."})
                    return
                if not message.strip() and not attachments:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Message cannot be empty."})
                    return
                if session_id is not None and not isinstance(session_id, str):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "session_id must be a string."})
                    return
                if preferences is not None and not isinstance(preferences, dict):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "preferences must be an object."})
                    return
                if canvas_context is not None and not isinstance(canvas_context, dict):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "canvas_context must be an object."})
                    return
                if history_fallback is not None and not isinstance(history_fallback, list):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "history_fallback must be a list."})
                    return
                if truncate_to is not None and (isinstance(truncate_to, bool) or not isinstance(truncate_to, int)):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "truncate_to must be an integer."})
                    return

                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "close")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                self.close_connection = True

                stream_lock = threading.Lock()
                stop_keepalive = threading.Event()

                def write_chunk(chunk: bytes) -> None:
                    with stream_lock:
                        try:
                            self.wfile.write(chunk)
                            self.wfile.flush()
                        except (BrokenPipeError, ConnectionResetError, OSError):
                            stop_keepalive.set()

                def keepalive_loop() -> None:
                    while not stop_keepalive.wait(8.0):
                        write_chunk(b": keepalive\n\n")

                def send_event(evt: dict[str, Any]) -> None:
                    evt_type = str(evt.get("type", "message"))
                    write_chunk(_format_sse(evt_type, evt))

                keepalive_thread = threading.Thread(target=keepalive_loop, daemon=True)
                keepalive_thread.start()

                engine = container.get_engine()
                try:
                    engine.run_turn(
                        message,
                        session_id=session_id,
                        preferences=preferences,
                        attachments=attachments,
                        canvas_context=canvas_context,
                        history_fallback=history_fallback,
                        truncate_to=truncate_to,
                        on_event=send_event,
                    )
                except ProviderConfigError as exc:
                    send_event({"type": "error", "code": "config_error", "error": str(exc)})
                except ProviderAPIError as exc:
                    send_event({"type": "error", "code": "api_error", "error": str(exc)})
                except ValueError as exc:
                    send_event({"type": "error", "code": "bad_request", "error": str(exc)})
                except Exception as exc:
                    send_event({"type": "error", "code": "internal_error", "error": str(exc)})
                finally:
                    stop_keepalive.set()
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found."})

    return AgentHTTPHandler


def create_server(
    host: str = "127.0.0.1",
    port: int = 8000,
    container: AppContainer | None = None,
) -> tuple[ThreadingHTTPServer, AppContainer]:
    """Create a configured ThreadingHTTPServer and AppContainer."""
    app_container = container or AppContainer()
    handler_cls = make_handler(app_container)
    server = ThreadingHTTPServer((host, port), handler_cls)
    return server, app_container
