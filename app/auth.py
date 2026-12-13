from __future__ import annotations

import base64
from collections import defaultdict, deque
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import threading
import time

from app.config import AppSettings

SESSION_COOKIE_NAME = "ai_agent_session"
SESSION_TTL_SECONDS = 7 * 24 * 3600


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + padding)


def hash_password(password: str) -> str:
    """Create a scrypt password hash string for AUTH_PASSWORD."""
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1)
    return f"scrypt${_b64url_encode(salt)}${_b64url_encode(derived)}"


def verify_password(candidate: str, configured: str) -> bool:
    """Verify password against plain text or scrypt$salt$hash using constant-time comparison."""
    if not configured:
        return False
    if configured.startswith("scrypt$"):
        parts = configured.split("$")
        if len(parts) != 3:
            return False
        try:
            salt = _b64url_decode(parts[1])
            expected = _b64url_decode(parts[2])
        except Exception:
            return False
        derived = hashlib.scrypt(candidate.encode("utf-8"), salt=salt, n=16384, r=8, p=1)
        return hmac.compare_digest(derived, expected)

    cand_digest = hashlib.sha256(candidate.encode("utf-8")).digest()
    conf_digest = hashlib.sha256(configured.encode("utf-8")).digest()
    return hmac.compare_digest(cand_digest, conf_digest)


class LoginRateLimiter:
    """In-memory per-IP sliding-window rate limiter for login attempts."""

    def __init__(self, max_attempts: int = 10, window_seconds: int = 300) -> None:
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._lock = threading.Lock()
        self._failures: dict[str, deque[float]] = defaultdict(deque)

    def _prune(self, dq: deque[float], now: float) -> None:
        cutoff = now - self.window_seconds
        while dq and dq[0] < cutoff:
            dq.popleft()

    def check_blocked(self, client_ip: str) -> tuple[bool, int]:
        now = time.monotonic()
        with self._lock:
            dq = self._failures[client_ip]
            self._prune(dq, now)
            if len(dq) >= self.max_attempts:
                retry_after = max(1, int(self.window_seconds - (now - dq[0])))
                return True, retry_after
            return False, 0

    def record_failure(self, client_ip: str) -> None:
        now = time.monotonic()
        with self._lock:
            dq = self._failures[client_ip]
            self._prune(dq, now)
            dq.append(now)

    def reset(self, client_ip: str) -> None:
        with self._lock:
            self._failures.pop(client_ip, None)


class AuthManager:
    """Cookie-based HMAC-SHA256 session authentication manager."""

    def __init__(self, settings: AppSettings) -> None:
        self.settings = settings
        self.rate_limiter = LoginRateLimiter()
        self._secret = self._resolve_secret(settings)

    def _resolve_secret(self, settings: AppSettings) -> bytes:
        if settings.auth_secret:
            return hashlib.sha256(settings.auth_secret.encode("utf-8")).digest()

        secret_file: Path = settings.data_dir / ".auth_secret"
        secret_file.parent.mkdir(parents=True, exist_ok=True)
        if secret_file.exists():
            raw = secret_file.read_text(encoding="utf-8").strip()
            if raw:
                return hashlib.sha256(raw.encode("utf-8")).digest()

        generated = secrets.token_hex(32)
        secret_file.write_text(generated, encoding="utf-8")
        try:
            os.chmod(secret_file, 0o600)
        except OSError:
            pass
        return hashlib.sha256(generated.encode("utf-8")).digest()

    @property
    def enabled(self) -> bool:
        return self.settings.auth_enabled

    def _password_version(self) -> str:
        digest = hmac.new(
            self._secret,
            self.settings.auth_password.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        return digest[:16]

    def verify_credentials(self, username: str, password: str) -> bool:
        if not self.enabled:
            return True
        user_ok = hmac.compare_digest(
            username.strip().encode("utf-8"),
            self.settings.auth_username.encode("utf-8"),
        )
        pass_ok = verify_password(password, self.settings.auth_password)
        return user_ok and pass_ok

    def create_session_token(self, username: str, ttl_seconds: int = SESSION_TTL_SECONDS) -> str:
        payload = {
            "sub": username,
            "exp": int(time.time()) + ttl_seconds,
            "ver": self._password_version(),
        }
        encoded = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
        sig = hmac.new(self._secret, encoded.encode("ascii"), hashlib.sha256).digest()
        return f"{encoded}.{_b64url_encode(sig)}"

    def verify_session_token(self, token: str | None) -> str | None:
        if not self.enabled:
            return self.settings.auth_username
        if not token or "." not in token:
            return None
        encoded, sig_part = token.split(".", 1)
        expected_sig = hmac.new(self._secret, encoded.encode("ascii"), hashlib.sha256).digest()
        try:
            actual_sig = _b64url_decode(sig_part)
        except Exception:
            return None
        if not hmac.compare_digest(actual_sig, expected_sig):
            return None
        try:
            payload = json.loads(_b64url_decode(encoded).decode("utf-8"))
        except Exception:
            return None
        if not isinstance(payload, dict):
            return None
        if int(payload.get("exp", 0)) <= int(time.time()):
            return None
        if not hmac.compare_digest(str(payload.get("ver", "")), self._password_version()):
            return None
        sub = payload.get("sub")
        return str(sub) if isinstance(sub, str) and sub else None
