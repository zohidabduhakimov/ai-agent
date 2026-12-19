from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = BASE_DIR / ".env"
DEFAULT_SANDBOX_DIR = BASE_DIR / "sandbox"
DEFAULT_DATA_DIR = BASE_DIR / "data"

SUGGESTED_GEMINI_MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
    "gemini-flash-latest",
    "gemini-3.7-flash",
]

UZBEK_VOICES: list[dict] = [
    {"id": "madina", "label": "Madina", "tag": "Ayol • Mayin", "gemini_voice": "Aoede", "pitch": 1.12, "rate": 0.98},
    {"id": "zilola", "label": "Zilola", "tag": "Ayol • Yorqin", "gemini_voice": "Kore", "pitch": 1.04, "rate": 1.02},
    {"id": "laylo", "label": "Laylo", "tag": "Ayol • Sokin", "gemini_voice": "Leda", "pitch": 1.16, "rate": 0.94},
    {"id": "sardor", "label": "Sardor", "tag": "Erkak • Aniq", "gemini_voice": "Charon", "pitch": 0.86, "rate": 0.98},
    {"id": "jasur", "label": "Jasur", "tag": "Erkak • Jonli", "gemini_voice": "Puck", "pitch": 0.95, "rate": 1.04},
    {"id": "bobur", "label": "Bobur", "tag": "Erkak • Vazmin", "gemini_voice": "Fenrir", "pitch": 0.78, "rate": 0.93},
]


@dataclass
class AppSettings:
    """Runtime configuration for the AI agent."""

    provider: str = "gemini"
    model: str = "gemini-3.5-flash-lite"
    gemini_api_key: str = ""
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    host: str = "127.0.0.1"
    port: int = 8000
    auth_username: str = "admin"
    auth_password: str = ""
    auth_secret: str = ""
    public_chat_mode: bool = False
    agent_owner: str = "Abduhakimov Zohidjon"
    temperature: float = 0.7
    custom_instructions: str = ""
    hf_token: str = ""
    pollinations_api_key: str = ""
    max_tool_steps: int = 8
    python_timeout_seconds: int = 15
    sandbox_dir: Path = DEFAULT_SANDBOX_DIR
    data_dir: Path = DEFAULT_DATA_DIR

    @property
    def db_path(self) -> Path:
        return self.data_dir / "agent.db"

    @property
    def generated_images_dir(self) -> Path:
        return self.data_dir / "generated_images"

    @property
    def auth_enabled(self) -> bool:
        return bool(self.auth_password)

    @property
    def is_public_bind(self) -> bool:
        return self.host not in {"127.0.0.1", "localhost", "::1"}


def _load_env_file(env_path: Path) -> None:
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
            value = value[1:-1]
        if key:
            os.environ.setdefault(key, value)


def _detect_default_host() -> str:
    explicit = os.getenv("HOST", "").strip()
    if explicit:
        return explicit
    cloud_markers = ("PORT", "RENDER", "RAILWAY_ENVIRONMENT", "FLY_APP_NAME")
    if any(os.getenv(marker) for marker in cloud_markers):
        return "0.0.0.0"
    return "127.0.0.1"


def load_settings() -> AppSettings:
    """Load settings from .env (if present) and process environment."""
    _load_env_file(ENV_PATH)

    port_raw = os.getenv("PORT", "8000").strip()
    try:
        port = int(port_raw)
    except ValueError:
        port = 8000

    sandbox_override = os.getenv("SANDBOX_DIR", "").strip()
    data_override = os.getenv("DATA_DIR", "").strip()

    temp_raw = os.getenv("AI_TEMPERATURE", "0.7").strip()
    try:
        temperature = max(0.0, min(1.5, float(temp_raw)))
    except ValueError:
        temperature = 0.7

    return AppSettings(
        provider=os.getenv("AI_PROVIDER", "gemini").strip() or "gemini",
        model=os.getenv("AI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite",
        gemini_api_key=(
            os.getenv("GEMINI_API_KEY", "").strip()
            or os.getenv("GOOGLE_API_KEY", "").strip()
        ),
        openai_api_key=os.getenv("OPENAI_API_KEY", "").strip(),
        openai_base_url=(
            os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").strip()
            or "https://api.openai.com/v1"
        ),
        host=_detect_default_host(),
        port=port,
        auth_username=os.getenv("AUTH_USERNAME", "admin").strip() or "admin",
        auth_password=os.getenv("AUTH_PASSWORD", "").strip(),
        auth_secret=os.getenv("AUTH_SECRET", "").strip(),
        public_chat_mode=os.getenv("PUBLIC_CHAT_MODE", "").strip().lower() in {"1", "true", "yes"},
        agent_owner=os.getenv("AGENT_OWNER", "Abduhakimov Zohidjon").strip() or "Abduhakimov Zohidjon",
        temperature=temperature,
        custom_instructions=os.getenv("CUSTOM_INSTRUCTIONS", "").strip(),
        hf_token=os.getenv("HF_TOKEN", "").strip(),
        pollinations_api_key=os.getenv("POLLINATIONS_API_KEY", "").strip(),
        sandbox_dir=Path(sandbox_override) if sandbox_override else DEFAULT_SANDBOX_DIR,
        data_dir=Path(data_override) if data_override else DEFAULT_DATA_DIR,
    )


def _sanitize_env_value(value: str) -> str:
    if "\n" in value or "\r" in value:
        raise ValueError("Configuration values cannot contain newlines.")
    return value.strip()


def _write_env_keys(env_path: Path, updates: dict[str, str]) -> None:
    lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []
    remaining = dict(updates)
    new_lines: list[str] = []

    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            key, _ = stripped.split("=", 1)
            key = key.strip()
            if key in remaining:
                new_lines.append(f"{key}={remaining.pop(key)}")
                continue
        new_lines.append(line)

    for key, value in remaining.items():
        new_lines.append(f"{key}={value}")

    env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


def update_env_settings(
    *,
    provider: str | None = None,
    model: str | None = None,
    gemini_api_key: str | None = None,
    openai_api_key: str | None = None,
    openai_base_url: str | None = None,
    agent_owner: str | None = None,
    temperature: float | int | str | None = None,
    custom_instructions: str | None = None,
) -> AppSettings:
    """Persist updated configuration values to .env and current process env."""
    updates: dict[str, str] = {}
    if provider is not None:
        clean = _sanitize_env_value(provider)
        if clean not in {"gemini", "openai_compatible"}:
            raise ValueError("Unsupported provider. Expected 'gemini' or 'openai_compatible'.")
        updates["AI_PROVIDER"] = clean
    if model is not None:
        clean = _sanitize_env_value(model)
        if not clean:
            raise ValueError("Model name cannot be empty.")
        updates["AI_MODEL"] = clean
    if gemini_api_key is not None and gemini_api_key.strip():
        updates["GEMINI_API_KEY"] = _sanitize_env_value(gemini_api_key)
    if openai_api_key is not None and openai_api_key.strip():
        updates["OPENAI_API_KEY"] = _sanitize_env_value(openai_api_key)
    if openai_base_url is not None and openai_base_url.strip():
        clean_url = _sanitize_env_value(openai_base_url)
        if not (clean_url.startswith("http://") or clean_url.startswith("https://")):
            raise ValueError("Base URL must start with http:// or https://.")
        updates["OPENAI_BASE_URL"] = clean_url
    if agent_owner is not None:
        clean_owner = _sanitize_env_value(agent_owner)
        if not clean_owner:
            raise ValueError("Agent owner name cannot be empty.")
        updates["AGENT_OWNER"] = clean_owner
    if temperature is not None:
        try:
            temp_val = float(temperature)
        except (TypeError, ValueError) as exc:
            raise ValueError("Temperature must be a number between 0.0 and 1.5.") from exc
        if temp_val < 0.0 or temp_val > 1.5:
            raise ValueError("Temperature must be between 0.0 and 1.5.")
        updates["AI_TEMPERATURE"] = f"{temp_val:.2f}".rstrip("0").rstrip(".") or "0"
    if custom_instructions is not None:
        clean_inst = _sanitize_env_value(custom_instructions)
        updates["CUSTOM_INSTRUCTIONS"] = clean_inst

    if updates:
        _write_env_keys(ENV_PATH, updates)
        for key, value in updates.items():
            os.environ[key] = value

    return load_settings()


def get_public_config(settings: AppSettings) -> dict:
    """Return non-secret configuration safe to expose to the frontend."""
    return {
        "provider": settings.provider,
        "model": settings.model,
        "openai_base_url": settings.openai_base_url,
        "has_gemini_key": bool(settings.gemini_api_key),
        "has_openai_key": bool(settings.openai_api_key),
        "auth_enabled": settings.auth_enabled,
        "public_chat_mode": settings.public_chat_mode,
        "agent_owner": settings.agent_owner,
        "temperature": settings.temperature,
        "custom_instructions": "" if (settings.public_chat_mode and not settings.auth_enabled) else settings.custom_instructions,
        "suggested_gemini_models": SUGGESTED_GEMINI_MODELS,
        "uzbek_voices": [
            {"id": v["id"], "label": v["label"], "tag": v["tag"], "pitch": v["pitch"], "rate": v["rate"]}
            for v in UZBEK_VOICES
        ],
        "sandbox_dir": str(settings.sandbox_dir),
    }
