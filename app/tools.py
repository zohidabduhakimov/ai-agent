from __future__ import annotations

import ast
import base64
from dataclasses import dataclass
from datetime import datetime, timezone
from html.parser import HTMLParser
import json
import math
import os
from pathlib import Path
import random
import re
import subprocess
import sys
import time
from typing import Any, Callable
import urllib.error
import urllib.parse
import urllib.request
import uuid

MAX_OUTPUT_CHARS = 8000
MAX_FILE_READ_BYTES = 32_768
MAX_EXPONENT = 1000
MAX_FACTORIAL = 2000
MAX_GENERATED_IMAGE_BYTES = 8 * 1024 * 1024
MAX_STORED_GENERATED_IMAGES = 200
_BROWSER_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/125.0 Safari/537.36"
_ASPECT_DIMENSIONS: dict[str, tuple[int, int]] = {
    "square": (768, 768),
    "landscape": (896, 512),
    "portrait": (512, 896),
}
_GEMINI_IMAGE_BLOCKED_UNTIL = 0.0

SAFE_MATH_CONSTANTS: dict[str, float] = {
    "pi": math.pi,
    "e": math.e,
    "tau": math.tau,
    "inf": math.inf,
}


def _safe_factorial(n: int | float) -> int:
    if isinstance(n, float) and not n.is_integer():
        raise ValueError("factorial() requires an integer argument")
    iv = int(n)
    if iv < 0 or iv > MAX_FACTORIAL:
        raise ValueError(f"factorial() argument must be between 0 and {MAX_FACTORIAL}")
    return math.factorial(iv)


SAFE_MATH_FUNCTIONS: dict[str, Callable[..., Any]] = {
    "abs": abs,
    "round": round,
    "min": min,
    "max": max,
    "sqrt": math.sqrt,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "asin": math.asin,
    "acos": math.acos,
    "atan": math.atan,
    "sinh": math.sinh,
    "cosh": math.cosh,
    "tanh": math.tanh,
    "log": math.log,
    "log10": math.log10,
    "log2": math.log2,
    "exp": math.exp,
    "pow": pow,
    "floor": math.floor,
    "ceil": math.ceil,
    "factorial": _safe_factorial,
    "gcd": math.gcd,
    "lcm": math.lcm,
    "degrees": math.degrees,
    "radians": math.radians,
}

SAFE_BINARY_OPS: dict[type[ast.operator], Callable[[Any, Any], Any]] = {
    ast.Add: lambda a, b: a + b,
    ast.Sub: lambda a, b: a - b,
    ast.Mult: lambda a, b: a * b,
    ast.Div: lambda a, b: a / b,
    ast.FloorDiv: lambda a, b: a // b,
    ast.Mod: lambda a, b: a % b,
    ast.Pow: lambda a, b: a**b,
}

SAFE_UNARY_OPS: dict[type[ast.unaryop], Callable[[Any], Any]] = {
    ast.UAdd: lambda a: +a,
    ast.USub: lambda a: -a,
}


def _eval_ast_node(node: ast.AST, depth: int = 0) -> int | float:
    if depth > 40:
        raise ValueError("Expression is too deeply nested.")

    if isinstance(node, ast.Expression):
        return _eval_ast_node(node.body, depth + 1)

    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise ValueError("Only numeric constants are allowed.")
        return node.value

    if isinstance(node, ast.Name):
        if node.id in SAFE_MATH_CONSTANTS:
            return SAFE_MATH_CONSTANTS[node.id]
        raise ValueError(f"Unknown identifier: {node.id}")

    if isinstance(node, ast.UnaryOp):
        op_fn = SAFE_UNARY_OPS.get(type(node.op))
        if op_fn is None:
            raise ValueError(f"Unsupported unary operator: {type(node.op).__name__}")
        return op_fn(_eval_ast_node(node.operand, depth + 1))

    if isinstance(node, ast.BinOp):
        op_fn = SAFE_BINARY_OPS.get(type(node.op))
        if op_fn is None:
            raise ValueError(f"Unsupported operator: {type(node.op).__name__}")
        left = _eval_ast_node(node.left, depth + 1)
        right = _eval_ast_node(node.right, depth + 1)
        if isinstance(node.op, ast.Pow) and abs(right) > MAX_EXPONENT:
            raise ValueError(f"Exponent magnitude cannot exceed {MAX_EXPONENT}.")
        return op_fn(left, right)

    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.keywords:
            raise ValueError("Only simple math function calls are allowed.")
        func = SAFE_MATH_FUNCTIONS.get(node.func.id)
        if func is None:
            raise ValueError(f"Unsupported math function: {node.func.id}")
        args = [_eval_ast_node(arg, depth + 1) for arg in node.args]
        if node.func.id == "pow" and len(args) >= 2 and abs(args[1]) > MAX_EXPONENT:
            raise ValueError(f"Exponent magnitude cannot exceed {MAX_EXPONENT}.")
        return func(*args)

    raise ValueError(f"Unsupported syntax element: {type(node).__name__}")


def calculate(expression: str) -> dict[str, Any]:
    """Safely evaluate a mathematical expression without arbitrary code execution."""
    expr = expression.strip()
    if not expr:
        return {"ok": False, "error": "Expression is empty."}
    try:
        parsed = ast.parse(expr, mode="eval")
        value = _eval_ast_node(parsed)
        if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
            result_repr: Any = str(value)
        elif isinstance(value, int) and abs(value) > 10**18:
            result_repr = str(value)
        else:
            result_repr = value
        return {"ok": True, "expression": expr, "result": result_repr}
    except Exception as exc:
        return {"ok": False, "expression": expr, "error": str(exc)}


def _truncate_text(text: str, limit: int = MAX_OUTPUT_CHARS) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n... [truncated {len(text) - limit} chars]"


def _safe_subprocess_env() -> dict[str, str]:
    """Build a minimal environment for sandboxed Python execution, stripping API keys."""
    allowed_keys = ("PATH", "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "TEMP", "TMP", "HOME", "LANG")
    env = {key: os.environ[key] for key in allowed_keys if key in os.environ}
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    return env


def _snapshot_files(sandbox_dir: Path) -> dict[str, tuple[int, int]]:
    snapshot: dict[str, tuple[int, int]] = {}
    if not sandbox_dir.exists():
        return snapshot
    for path in sandbox_dir.rglob("*"):
        if path.is_file():
            stat = path.stat()
            rel = path.relative_to(sandbox_dir).as_posix()
            snapshot[rel] = (stat.st_mtime_ns, stat.st_size)
    return snapshot


def _python_executable() -> str:
    """Resolve console python.exe even when the parent server runs under pythonw.exe."""
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe":
        console_exe = exe.with_name("python.exe")
        if console_exe.exists():
            return str(console_exe)
    return sys.executable


def run_python(code: str, *, sandbox_dir: Path, timeout_seconds: int = 15) -> dict[str, Any]:
    """Execute Python code in an isolated subprocess inside the sandbox directory."""
    if not code or not code.strip():
        return {"ok": False, "error": "Python code is empty."}

    sandbox_dir.mkdir(parents=True, exist_ok=True)
    before = _snapshot_files(sandbox_dir)

    try:
        completed = subprocess.run(
            [_python_executable(), "-"],
            input=code,
            text=True,
            capture_output=True,
            cwd=str(sandbox_dir),
            env=_safe_subprocess_env(),
            timeout=timeout_seconds,
            encoding="utf-8",
            errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        after = _snapshot_files(sandbox_dir)
        changed_files = sorted(
            rel for rel, meta in after.items() if before.get(rel) != meta
        )
        return {
            "ok": completed.returncode == 0,
            "returncode": completed.returncode,
            "stdout": _truncate_text(completed.stdout),
            "stderr": _truncate_text(completed.stderr),
            "changed_files": changed_files,
        }
    except subprocess.TimeoutExpired as exc:
        stdout = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr = exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        return {
            "ok": False,
            "error": f"Execution timed out after {timeout_seconds} seconds.",
            "stdout": _truncate_text(stdout),
            "stderr": _truncate_text(stderr),
            "changed_files": [],
        }


def get_current_datetime() -> dict[str, Any]:
    """Return current local and UTC date/time."""
    now_local = datetime.now().astimezone()
    now_utc = datetime.now(timezone.utc)
    return {
        "ok": True,
        "local_iso": now_local.isoformat(timespec="seconds"),
        "local_date": now_local.strftime("%Y-%m-%d"),
        "local_time": now_local.strftime("%H:%M:%S"),
        "weekday": now_local.strftime("%A"),
        "utc_iso": now_utc.isoformat(timespec="seconds"),
    }


def _resolve_sandbox_path(sandbox_dir: Path, filename: str) -> Path:
    sandbox_dir.mkdir(parents=True, exist_ok=True)
    clean_name = filename.strip()
    if not clean_name:
        raise ValueError("Filename cannot be empty.")
    root = sandbox_dir.resolve()
    candidate = (root / clean_name).resolve()
    if candidate == root or not candidate.is_relative_to(root):
        raise ValueError("Access outside sandbox directory is not permitted.")
    return candidate


def list_sandbox_files(*, sandbox_dir: Path) -> dict[str, Any]:
    """List files inside the sandbox directory."""
    sandbox_dir.mkdir(parents=True, exist_ok=True)
    files = []
    for path in sorted(sandbox_dir.rglob("*")):
        if path.is_file():
            files.append({
                "path": path.relative_to(sandbox_dir).as_posix(),
                "size_bytes": path.stat().st_size,
            })
    return {"ok": True, "files": files}


def read_sandbox_file(filename: str, *, sandbox_dir: Path) -> dict[str, Any]:
    """Read a UTF-8 text file from the sandbox directory."""
    try:
        target = _resolve_sandbox_path(sandbox_dir, filename)
        if not target.exists() or not target.is_file():
            return {"ok": False, "error": f"File not found: {filename}"}
        raw = target.read_bytes()
        truncated = len(raw) > MAX_FILE_READ_BYTES
        content = raw[:MAX_FILE_READ_BYTES].decode("utf-8", errors="replace")
        return {
            "ok": True,
            "filename": target.relative_to(sandbox_dir.resolve()).as_posix(),
            "content": content,
            "truncated": truncated,
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def write_sandbox_file(filename: str, content: str, *, sandbox_dir: Path) -> dict[str, Any]:
    """Write a UTF-8 text file inside the sandbox directory."""
    try:
        target = _resolve_sandbox_path(sandbox_dir, filename)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return {
            "ok": True,
            "filename": target.relative_to(sandbox_dir.resolve()).as_posix(),
            "size_bytes": target.stat().st_size,
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


class _DDGResultParser(HTMLParser):
    """Lightweight parser for DuckDuckGo HTML search results."""

    def __init__(self) -> None:
        super().__init__()
        self.results: list[dict[str, str]] = []
        self._in_title = False
        self._in_snippet = False
        self._current_href = ""
        self._title_parts: list[str] = []
        self._snippet_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = dict(attrs)
        cls = attr_map.get("class") or ""
        if tag == "a" and "result__a" in cls:
            self._in_title = True
            self._current_href = attr_map.get("href") or ""
            self._title_parts = []
        elif tag in {"a", "div", "span"} and "result__snippet" in cls:
            self._in_snippet = True
            self._snippet_parts = []

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self._title_parts.append(data)
        elif self._in_snippet:
            self._snippet_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._in_title:
            self._in_title = False
            title = " ".join("".join(self._title_parts).split())
            url = _unwrap_ddg_url(self._current_href)
            if title and url:
                self.results.append({"title": title, "url": url, "snippet": ""})
        elif self._in_snippet and tag in {"a", "div", "span"}:
            self._in_snippet = False
            snippet = " ".join("".join(self._snippet_parts).split())
            if self.results and snippet and not self.results[-1]["snippet"]:
                self.results[-1]["snippet"] = snippet


def _unwrap_ddg_url(raw_href: str) -> str:
    if not raw_href:
        return ""
    if raw_href.startswith("//"):
        raw_href = "https:" + raw_href
    parsed = urllib.parse.urlparse(raw_href)
    if "duckduckgo.com" in parsed.netloc and parsed.path.startswith("/l/"):
        qs = urllib.parse.parse_qs(parsed.query)
        target = (qs.get("uddg") or [""])[0]
        if target.startswith(("http://", "https://")):
            return target
    if raw_href.startswith(("http://", "https://")):
        return raw_href
    return ""


def _search_duckduckgo(query: str, max_results: int) -> list[dict[str, str]]:
    url = f"https://html.duckduckgo.com/html/?q={urllib.parse.quote(query)}"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept-Language": "uz,ru;q=0.9,en;q=0.8",
        },
    )
    with urllib.request.urlopen(req, timeout=8) as resp:
        html_text = resp.read().decode("utf-8", errors="replace")
    parser = _DDGResultParser()
    parser.feed(html_text)
    return parser.results[:max_results]


def _search_wikipedia(query: str, max_results: int) -> list[dict[str, str]]:
    for lang in ("uz", "en"):
        url = (
            f"https://{lang}.wikipedia.org/w/api.php?"
            f"action=query&list=search&srsearch={urllib.parse.quote(query)}"
            f"&srlimit={max_results}&format=json&utf8=1"
        )
        req = urllib.request.Request(url, headers={"User-Agent": "AI-Agent/1.0"})
        with urllib.request.urlopen(req, timeout=6) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        items = (data.get("query") or {}).get("search") or []
        if items:
            results = []
            for item in items[:max_results]:
                title = str(item.get("title", "")).strip()
                snippet = re.sub(r"<[^>]+>", "", str(item.get("snippet", ""))).strip()
                page_url = f"https://{lang}.wikipedia.org/wiki/{urllib.parse.quote(title.replace(' ', '_'))}"
                results.append({"title": title, "url": page_url, "snippet": snippet})
            return results
    return []


def web_search(query: str, max_results: int = 5) -> dict[str, Any]:
    """Search the public web via DuckDuckGo HTML with Wikipedia fallback."""
    clean_query = str(query or "").strip()
    if not clean_query:
        return {"ok": False, "error": "Search query cannot be empty."}
    limit = max(1, min(8, int(max_results)))

    errors: list[str] = []
    try:
        results = _search_duckduckgo(clean_query, limit)
        if results:
            return {"ok": True, "query": clean_query, "source": "duckduckgo", "results": results}
    except Exception as exc:
        errors.append(f"DuckDuckGo: {exc}")

    try:
        wiki_results = _search_wikipedia(clean_query, limit)
        if wiki_results:
            return {"ok": True, "query": clean_query, "source": "wikipedia", "results": wiki_results}
    except Exception as exc:
        errors.append(f"Wikipedia: {exc}")

    if errors:
        return {"ok": False, "query": clean_query, "error": "; ".join(errors), "results": []}
    return {"ok": True, "query": clean_query, "source": "none", "results": []}


def _detect_image_extension(data: bytes) -> str | None:
    """Verify image magic bytes and return safe file extension or None."""
    if not data or len(data) < 256 or len(data) > MAX_GENERATED_IMAGE_BYTES:
        return None
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    return None


def _save_generated_image(images_dir: Path, raw_bytes: bytes, ext: str) -> Path:
    """Persist validated image bytes under generated_images and prune old files."""
    images_dir.mkdir(parents=True, exist_ok=True)
    filename = f"img_{uuid.uuid4().hex[:20]}{ext}"
    target = images_dir / filename
    target.write_bytes(raw_bytes)

    try:
        files = sorted(
            (p for p in images_dir.iterdir() if p.is_file() and p.name.startswith("img_")),
            key=lambda p: p.stat().st_mtime_ns,
        )
        excess = len(files) - MAX_STORED_GENERATED_IMAGES
        for old_file in files[: max(0, excess)]:
            old_file.unlink(missing_ok=True)
    except OSError:
        pass
    return target


def _fetch_http_bytes(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
    timeout: int = 15,
) -> bytes:
    """Perform bounded HTTP GET/POST returning raw bytes."""
    if not url.startswith(("http://", "https://")):
        raise ValueError("Unsupported URL scheme.")
    req_headers = {"User-Agent": _BROWSER_UA}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, data=body, headers=req_headers, method="POST" if body is not None else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = resp.read(MAX_GENERATED_IMAGE_BYTES + 1)
    if len(data) > MAX_GENERATED_IMAGE_BYTES:
        raise ValueError("Generated image exceeds maximum allowed size.")
    return data


def _generate_image_pollinations(
    prompt: str,
    width: int,
    height: int,
    *,
    api_key: str = "",
) -> tuple[bytes, str] | None:
    """Generate raster image via Pollinations (authenticated or free anonymous)."""
    encoded = urllib.parse.quote(prompt, safe="")
    seed = random.randint(1, 9_999_999)
    if api_key:
        url = f"https://gen.pollinations.ai/image/{encoded}?width={width}&height={height}&nologo=true&seed={seed}"
        raw = _fetch_http_bytes(url, headers={"Authorization": f"Bearer {api_key}"}, timeout=22)
        ext = _detect_image_extension(raw)
        return (raw, ext) if ext else None

    last_exc: Exception | None = None
    for model_name in ("flux", "turbo", ""):
        model_q = f"model={model_name}&" if model_name else ""
        url = (
            f"https://image.pollinations.ai/prompt/{encoded}"
            f"?{model_q}width={width}&height={height}&nologo=true&seed={seed}"
        )
        try:
            raw = _fetch_http_bytes(url, timeout=12)
            ext = _detect_image_extension(raw)
            if ext:
                return raw, ext
        except Exception as exc:
            last_exc = exc
    if last_exc is not None:
        raise last_exc
    return None


def _generate_image_hf_inference(prompt: str, width: int, height: int, *, hf_token: str) -> tuple[bytes, str] | None:
    """Generate raster image via Hugging Face Inference router when HF_TOKEN is set."""
    url = "https://router.huggingface.co/hf-inference/models/black-forest-labs/FLUX.1-schnell"
    payload = json.dumps({"inputs": prompt, "parameters": {"width": width, "height": height}}).encode("utf-8")
    raw = _fetch_http_bytes(
        url,
        headers={"Authorization": f"Bearer {hf_token}", "Content-Type": "application/json"},
        body=payload,
        timeout=25,
    )
    ext = _detect_image_extension(raw)
    return (raw, ext) if ext else None


def _gradio_sse_complete(
    base: str,
    endpoint: str,
    payload: dict[str, Any],
    *,
    timeout: int = 25,
) -> list[Any] | None:
    """Invoke a Gradio API endpoint over HTTP and return its complete data list."""
    clean_base = base.rstrip("/")
    ev_raw = _fetch_http_bytes(
        f"{clean_base}/gradio_api/call{endpoint}",
        headers={"Content-Type": "application/json"},
        body=json.dumps(payload).encode("utf-8"),
        timeout=min(timeout, 15),
    )
    event_id = json.loads(ev_raw.decode("utf-8")).get("event_id")
    if not event_id:
        return None
    sse_raw = _fetch_http_bytes(
        f"{clean_base}/gradio_api/call{endpoint}/{urllib.parse.quote(str(event_id), safe='')}",
        timeout=timeout,
    )
    sse_text = sse_raw.decode("utf-8", errors="replace")
    current_event = ""
    for line in sse_text.splitlines():
        if line.startswith("event:"):
            current_event = line.split(":", 1)[1].strip()
        elif line.startswith("data:"):
            raw_data = line.split(":", 1)[1].strip()
            if current_event == "error":
                raise RuntimeError(f"Gradio Space xatosi: {raw_data[:180]}")
            if current_event == "complete":
                parsed = json.loads(raw_data)
                return parsed if isinstance(parsed, list) else None
    return None


def _gradio_upload_file(
    base: str,
    filename: str,
    raw_bytes: bytes,
    mime_type: str,
    *,
    timeout: int = 15,
) -> str:
    """Upload binary image bytes to a Gradio Space and return the remote temp path."""
    clean_base = base.rstrip("/")
    safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", filename or "image.png")[:80] or "image.png"
    safe_mime = mime_type if mime_type in {"image/png", "image/jpeg", "image/webp", "image/gif"} else "image/png"
    boundary = "----Boundary" + uuid.uuid4().hex
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="files"; filename="{safe_name}"\r\n'
        f"Content-Type: {safe_mime}\r\n\r\n"
    ).encode("utf-8") + raw_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")
    resp_raw = _fetch_http_bytes(
        f"{clean_base}/gradio_api/upload",
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        body=body,
        timeout=timeout,
    )
    uploaded = json.loads(resp_raw.decode("utf-8"))
    if not isinstance(uploaded, list) or not uploaded or not isinstance(uploaded[0], str):
        raise ValueError("Gradio upload failed.")
    return uploaded[0]


_HF_IMAGE_SPACES: tuple[tuple[str, str, Callable[[str, int, int, int], list[Any]]], ...] = (
    (
        "https://black-forest-labs-flux-1-schnell.hf.space",
        "/infer",
        lambda prompt, w, h, seed: [prompt, seed, True, w, h, 4],
    ),
    (
        "https://evalstate-flux1-schnell.hf.space",
        "/infer",
        lambda prompt, w, h, seed: [prompt, seed, True, w, h, 4],
    ),
    (
        "https://multimodalart-flux-1-merged.hf.space",
        "/infer",
        lambda prompt, w, h, seed: [prompt, seed, True, w, h, 3.5, 4],
    ),
)


def _generate_image_hf_space(prompt: str, width: int, height: int) -> tuple[bytes, str] | None:
    """Try public FLUX Gradio Spaces in rotation (anonymous best-effort)."""
    seed = random.randint(1, 9_999_999)
    last_exc: Exception | None = None
    for base, endpoint, build_args in _HF_IMAGE_SPACES:
        try:
            parsed = _gradio_sse_complete(
                base,
                endpoint,
                {"data": build_args(prompt, width, height, seed)},
                timeout=18,
            )
            if not parsed or not isinstance(parsed[0], dict):
                continue
            image_url = str(parsed[0].get("url") or "")
            if not image_url.startswith(base + "/"):
                continue
            raw = _fetch_http_bytes(image_url, timeout=15)
            ext = _detect_image_extension(raw)
            if ext:
                return raw, ext
        except Exception as exc:
            last_exc = exc
    if last_exc is not None:
        raise last_exc
    return None


def _remove_bg_hf_space(image_bytes: bytes, filename: str, mime_type: str) -> tuple[bytes, str] | None:
    """Remove image background via not-lain/background-removal Hugging Face Space."""
    base = "https://not-lain-background-removal.hf.space"
    remote_path = _gradio_upload_file(base, filename, image_bytes, mime_type, timeout=15)
    parsed = _gradio_sse_complete(
        base,
        "/png",
        {"data": [{"path": remote_path, "meta": {"_type": "gradio.FileData"}}]},
        timeout=30,
    )
    if not parsed or not isinstance(parsed[0], dict):
        return None
    image_url = str(parsed[0].get("url") or "")
    if not image_url.startswith(base + "/"):
        return None
    raw = _fetch_http_bytes(image_url, timeout=20)
    ext = _detect_image_extension(raw)
    return (raw, ext) if ext else None


_WALLPAPER_PRESETS: dict[str, tuple[int, int, str]] = {
    "laptop": (1920, 1080, "Noutbuk foni (16:9)"),
    "phone": (1080, 1920, "Telefon foni (9:16)"),
    "square": (1080, 1080, "Kvadrat (1:1)"),
    "banner": (1600, 900, "Keng ekran (16:9)"),
}


def _validate_attached_image_index(
    image_index: int,
    uploaded_images: list[dict[str, Any]],
) -> tuple[int | None, dict[str, Any] | None]:
    """Validate 1-based attachment index and return (idx, None) or (None, error_dict)."""
    if not uploaded_images:
        return None, {
            "ok": False,
            "error": "Hozircha rasm biriktirilmagan. Avval '+' -> 'Fayllarni yuklash' orqali rasm yuboring.",
        }
    try:
        idx = int(image_index)
    except (TypeError, ValueError):
        idx = 1
    if idx < 1 or idx > len(uploaded_images):
        return None, {
            "ok": False,
            "error": f"Rasm raqami noto'g'ri ({idx}). Mavjud rasmlar soni: {len(uploaded_images)}.",
        }
    return idx, None


def adapt_uploaded_image(
    preset: str = "laptop",
    fit_mode: str = "blur_backdrop",
    image_index: int = 1,
    *,
    uploaded_images: list[dict[str, Any]],
) -> dict[str, Any]:
    """Adapt an uploaded user image to a laptop/phone/square screen resolution in the browser."""
    idx, err = _validate_attached_image_index(image_index, uploaded_images)
    if err is not None or idx is None:
        return err or {"ok": False, "error": "Rasm topilmadi."}

    clean_preset = str(preset or "laptop").strip().lower()
    if clean_preset not in _WALLPAPER_PRESETS:
        clean_preset = "laptop"
    clean_fit = str(fit_mode or "blur_backdrop").strip().lower()
    if clean_fit not in {"blur_backdrop", "cover"}:
        clean_fit = "blur_backdrop"
    width, height, label = _WALLPAPER_PRESETS[clean_preset]

    return {
        "ok": True,
        "kind": "client_action",
        "client_action": "adapt_image",
        "image_index": idx,
        "preset": clean_preset,
        "fit_mode": clean_fit,
        "width": width,
        "height": height,
        "label": label,
        "note": (
            f"Yuborilgan rasm {width}x{height} ({label}) o'lchamiga moslashtirilmoqda! "
            "Foydalanuvchiga tayyor rasm pastda chiqishini qisqacha yoz. HECH QANDAY SVG YOKI XML KOD YOZMA."
        ),
    }


def remove_image_background(
    image_index: int = 1,
    *,
    uploaded_images: list[dict[str, Any]],
    images_dir: Path,
) -> dict[str, Any]:
    """Remove the background from an attached user image, returning a transparent PNG."""
    idx, err = _validate_attached_image_index(image_index, uploaded_images)
    if err is not None or idx is None:
        return err or {"ok": False, "error": "Rasm topilmadi."}

    att = uploaded_images[idx - 1]
    raw_bytes = base64.b64decode(att["data"])
    try:
        res = _remove_bg_hf_space(raw_bytes, att.get("name", "image.png"), att.get("mime_type", "image/png"))
        if res:
            out_bytes, ext = res
            saved = _save_generated_image(images_dir, out_bytes, ext)
            image_url = f"/api/images/{saved.name}"
            return {
                "ok": True,
                "kind": "raster",
                "transparent": True,
                "provider": "not-lain-rmbg",
                "image_url": image_url,
                "note": f"Rasmning orqa foni muvaffaqiyatli olib tashlandi! Javobda `![Orqa fonsiz rasm]({image_url})` shaklida ko'rsat.",
            }
    except Exception:
        pass

    return {
        "ok": True,
        "kind": "client_action",
        "client_action": "remove_bg",
        "image_index": idx,
        "note": "Orqa fon foydalanuvchi brauzerida AI (WASM) orqali tozalanmoqda. Foydalanuvchiga pastda tayyor rasm chiqishini qisqacha yoz.",
    }


def _generate_image_openai(
    prompt: str,
    aspect: str,
    *,
    api_key: str,
    base_url: str,
) -> tuple[bytes, str] | None:
    """Generate raster image via OpenAI Images API when configured."""
    size_map = {"square": "1024x1024", "landscape": "1792x1024", "portrait": "1024x1792"}
    endpoint = base_url.rstrip("/") + "/images/generations"
    payload = json.dumps({
        "model": "dall-e-3",
        "prompt": prompt,
        "size": size_map.get(aspect, "1024x1024"),
        "response_format": "b64_json",
    }).encode("utf-8")
    raw_resp = _fetch_http_bytes(
        endpoint,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        body=payload,
        timeout=35,
    )
    parsed = json.loads(raw_resp.decode("utf-8"))
    item = (parsed.get("data") or [{}])[0]
    b64 = item.get("b64_json")
    if not b64:
        return None
    raw = base64.b64decode(b64)
    ext = _detect_image_extension(raw)
    return (raw, ext) if ext else None


def _generate_image_gemini(prompt: str, *, api_key: str) -> tuple[bytes, str] | None:
    """Try native Gemini image generation if billing/quota is enabled."""
    global _GEMINI_IMAGE_BLOCKED_UNTIL
    if time.monotonic() < _GEMINI_IMAGE_BLOCKED_UNTIL:
        return None
    url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-image:generateContent"
    payload = json.dumps({
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"responseModalities": ["IMAGE", "TEXT"]},
    }).encode("utf-8")
    try:
        raw_resp = _fetch_http_bytes(
            url,
            headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
            body=payload,
            timeout=25,
        )
    except urllib.error.HTTPError as exc:
        if exc.code in {403, 429}:
            _GEMINI_IMAGE_BLOCKED_UNTIL = time.monotonic() + 3600
        raise
    parsed = json.loads(raw_resp.decode("utf-8"))
    parts = parsed.get("candidates", [{}])[0].get("content", {}).get("parts", [])
    for part in parts:
        inline = part.get("inlineData") or part.get("inline_data")
        if isinstance(inline, dict) and inline.get("data"):
            raw = base64.b64decode(inline["data"])
            ext = _detect_image_extension(raw)
            if ext:
                return raw, ext
    return None


def generate_image(
    prompt: str,
    aspect: str = "landscape",
    *,
    images_dir: Path,
    image_config: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Generate a raster image using configured or free providers, or instruct SVG fallback."""
    clean_prompt = str(prompt or "").strip()[:600]
    if not clean_prompt:
        return {"ok": False, "error": "Rasm tavsifi (prompt) bo'sh bo'lmasligi kerak."}

    clean_aspect = str(aspect or "landscape").strip().lower()
    if clean_aspect not in _ASPECT_DIMENSIONS:
        clean_aspect = "landscape"
    width, height = _ASPECT_DIMENSIONS[clean_aspect]
    cfg = image_config or {}
    errors: list[str] = []

    backends: list[tuple[str, Callable[[], tuple[bytes, str] | None]]] = []
    if cfg.get("pollinations_api_key"):
        backends.append(("pollinations", lambda: _generate_image_pollinations(clean_prompt, width, height, api_key=cfg["pollinations_api_key"])))
    if cfg.get("hf_token"):
        backends.append(("huggingface", lambda: _generate_image_hf_inference(clean_prompt, width, height, hf_token=cfg["hf_token"])))
    if cfg.get("openai_api_key") and "openai.com" in cfg.get("openai_base_url", ""):
        backends.append(("openai", lambda: _generate_image_openai(clean_prompt, clean_aspect, api_key=cfg["openai_api_key"], base_url=cfg.get("openai_base_url", "https://api.openai.com/v1"))))
    if cfg.get("gemini_api_key"):
        backends.append(("gemini", lambda: _generate_image_gemini(clean_prompt, api_key=cfg["gemini_api_key"])))

    # Free keyless fallbacks
    backends.append(("pollinations_free", lambda: _generate_image_pollinations(clean_prompt, width, height)))
    backends.append(("hf_flux_space", lambda: _generate_image_hf_space(clean_prompt, width, height)))

    for name, fn in backends:
        try:
            res = fn()
            if res:
                raw_bytes, ext = res
                saved = _save_generated_image(images_dir, raw_bytes, ext)
                image_url = f"/api/images/{saved.name}"
                return {
                    "ok": True,
                    "kind": "raster",
                    "provider": name,
                    "image_url": image_url,
                    "prompt_used": clean_prompt,
                    "width": width,
                    "height": height,
                    "note": f"Rasm yaratildi. Foydalanuvchiga javobda `![Rasm]({image_url})` shaklida ko'rsat.",
                }
        except Exception as exc:
            errors.append(f"{name}: {exc}")

    return {
        "ok": True,
        "kind": "client_action",
        "client_action": "generate_image",
        "prompt": clean_prompt,
        "aspect": clean_aspect,
        "width": width,
        "height": height,
        "server_errors": errors[:3],
        "note": (
            "Rastr rasm server navbati vaqtincha band bo'lgani uchun foydalanuvchining brauzeri orqali "
            "to'g'ridan-to'g'ri generatsiya qilinmoqda! Foydalanuvchiga rasm pastda tayyorlanib chiqishini "
            "qisqacha yoz. Robot so'ralmagan bo'lsa robot chizma va HECH QANDAY SVG YOKI XML KOD YOZMA."
        ),
    }


@dataclass(frozen=True)
class ToolSpec:
    """Definition and handler for an agent tool."""

    name: str
    description: str
    parameters: dict[str, Any]
    handler: Callable[..., dict[str, Any]]


class ToolRegistry:
    """Registry holding all tools exposed to the LLM."""

    SAFE_PUBLIC_TOOLS = {
        "calculate",
        "get_current_datetime",
        "web_search",
        "generate_image",
        "remove_image_background",
        "adapt_uploaded_image",
    }

    def __init__(
        self,
        *,
        sandbox_dir: Path,
        python_timeout_seconds: int = 15,
        public_safe_only: bool = False,
        images_dir: Path | None = None,
        image_config: dict[str, str] | None = None,
    ) -> None:
        self.sandbox_dir = sandbox_dir
        self.python_timeout_seconds = python_timeout_seconds
        self.public_safe_only = public_safe_only
        self.images_dir = images_dir or (sandbox_dir / "_generated_images")
        self.image_config = image_config or {}
        self._tools: dict[str, ToolSpec] = {}
        self._register_defaults()

    def _register_defaults(self) -> None:
        specs = [
            ToolSpec(
                name="calculate",
                description=(
                    "Safely evaluate mathematical expressions and formulas "
                    "(supports arithmetic, powers, sqrt, trig, log, factorial, gcd, lcm, pi, e)."
                ),
                parameters={
                    "type": "object",
                    "properties": {
                        "expression": {
                            "type": "string",
                            "description": "Mathematical expression to evaluate, e.g. 'sqrt(144) + 2**10'.",
                        }
                    },
                    "required": ["expression"],
                },
                handler=lambda expression: calculate(expression),
            ),
            ToolSpec(
                name="run_python",
                description=(
                    "Execute Python 3 code in an isolated sandbox subprocess and capture stdout, stderr, "
                    "and newly created/modified files. Use print() to output results."
                ),
                parameters={
                    "type": "object",
                    "properties": {
                        "code": {
                            "type": "string",
                            "description": "Complete Python script to execute.",
                        }
                    },
                    "required": ["code"],
                },
                handler=lambda code: run_python(
                    code,
                    sandbox_dir=self.sandbox_dir,
                    timeout_seconds=self.python_timeout_seconds,
                ),
            ),
            ToolSpec(
                name="get_current_datetime",
                description="Get the current local date, time, weekday, and UTC timestamp.",
                parameters={
                    "type": "object",
                    "properties": {},
                },
                handler=lambda: get_current_datetime(),
            ),
            ToolSpec(
                name="web_search",
                description=(
                    "Search the internet for up-to-date facts, news, documentation, or general knowledge. "
                    "Returns titles, snippets, and source URLs."
                ),
                parameters={
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "Search query string.",
                        },
                        "max_results": {
                            "type": "integer",
                            "description": "Maximum number of results to return (1-8, default 5).",
                        },
                    },
                    "required": ["query"],
                },
                handler=lambda query, max_results=5: web_search(query, max_results=max_results),
            ),
            ToolSpec(
                name="generate_image",
                description=(
                    "Generate a realistic image or artwork from a vivid, detailed ENGLISH description (`prompt`). "
                    "Use ONLY when the user has specified what they want in the picture (if they only wrote a vague "
                    "'rasm yarat' without naming a subject, ask them what image they want instead of guessing). "
                    "Never invent a robot or AI character unless the user explicitly requested a robot."
                ),
                parameters={
                    "type": "object",
                    "properties": {
                        "prompt": {
                            "type": "string",
                            "description": (
                                "Detailed English visual prompt describing the exact subject, style, lighting, "
                                "and scenery requested by the user."
                            ),
                        },
                        "aspect": {
                            "type": "string",
                            "description": "Image aspect ratio: 'landscape' (default), 'square', or 'portrait'.",
                            "enum": ["landscape", "square", "portrait"],
                        },
                    },
                    "required": ["prompt"],
                },
                handler=lambda prompt, aspect="landscape": generate_image(
                    prompt,
                    aspect=aspect,
                    images_dir=self.images_dir,
                    image_config=self.image_config,
                ),
            ),
            ToolSpec(
                name="remove_image_background",
                description=(
                    "Remove the background from an image attached by the user, producing a clean transparent PNG. "
                    "Use whenever the user asks to remove/delete/erase the background or make a transparent cutout "
                    "from their uploaded photo."
                ),
                parameters={
                    "type": "object",
                    "properties": {
                        "image_index": {
                            "type": "integer",
                            "description": "1-based index of the attached image in this turn (default 1).",
                        }
                    },
                },
                handler=lambda image_index=1: remove_image_background(
                    image_index=image_index,
                    uploaded_images=[],
                    images_dir=self.images_dir,
                ),
            ),
            ToolSpec(
                name="adapt_uploaded_image",
                description=(
                    "Adapt/resize/frame the user's own uploaded image for a laptop wallpaper (1920x1080, 16:9), "
                    "phone wallpaper (1080x1920, 9:16), square avatar (1080x1080), or widescreen banner (1600x900). "
                    "Always prefer this instead of generate_image when the user uploaded an image and asks to fit "
                    "or resize it for a screen or wallpaper."
                ),
                parameters={
                    "type": "object",
                    "properties": {
                        "preset": {
                            "type": "string",
                            "description": "Target screen preset: 'laptop' (1920x1080), 'phone' (1080x1920), 'square' (1080x1080), or 'banner' (1600x900).",
                            "enum": ["laptop", "phone", "square", "banner"],
                        },
                        "fit_mode": {
                            "type": "string",
                            "description": "'blur_backdrop' preserves full photo with blurred ambient edges; 'cover' fills edge-to-edge.",
                            "enum": ["blur_backdrop", "cover"],
                        },
                        "image_index": {
                            "type": "integer",
                            "description": "1-based index of the attached image in this turn (default 1).",
                        },
                    },
                },
                handler=lambda preset="laptop", fit_mode="blur_backdrop", image_index=1: adapt_uploaded_image(
                    preset=preset,
                    fit_mode=fit_mode,
                    image_index=image_index,
                    uploaded_images=[],
                ),
            ),
            ToolSpec(
                name="list_sandbox_files",
                description="List all files currently stored in the agent sandbox workspace.",
                parameters={
                    "type": "object",
                    "properties": {},
                },
                handler=lambda: list_sandbox_files(sandbox_dir=self.sandbox_dir),
            ),
            ToolSpec(
                name="read_sandbox_file",
                description="Read the text contents of a file inside the sandbox workspace.",
                parameters={
                    "type": "object",
                    "properties": {
                        "filename": {
                            "type": "string",
                            "description": "Relative path of the file inside sandbox.",
                        }
                    },
                    "required": ["filename"],
                },
                handler=lambda filename: read_sandbox_file(filename, sandbox_dir=self.sandbox_dir),
            ),
            ToolSpec(
                name="write_sandbox_file",
                description="Create or overwrite a text file inside the sandbox workspace.",
                parameters={
                    "type": "object",
                    "properties": {
                        "filename": {
                            "type": "string",
                            "description": "Relative path of the file inside sandbox.",
                        },
                        "content": {
                            "type": "string",
                            "description": "UTF-8 text content to write.",
                        },
                    },
                    "required": ["filename", "content"],
                },
                handler=lambda filename, content: write_sandbox_file(
                    filename, content, sandbox_dir=self.sandbox_dir
                ),
            ),
        ]
        for spec in specs:
            if self.public_safe_only and spec.name not in self.SAFE_PUBLIC_TOOLS:
                continue
            self._tools[spec.name] = spec

    @property
    def specs(self) -> list[ToolSpec]:
        return list(self._tools.values())

    def execute(
        self,
        name: str,
        arguments: dict[str, Any],
        *,
        extra_handlers: dict[str, Callable[..., dict[str, Any]]] | None = None,
    ) -> dict[str, Any]:
        spec = self._tools.get(name)
        if spec is None:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        handler = (extra_handlers or {}).get(name, spec.handler)
        try:
            return handler(**arguments)
        except TypeError as exc:
            return {"ok": False, "error": f"Invalid arguments for {name}: {exc}"}
        except Exception as exc:
            return {"ok": False, "error": f"Tool execution error in {name}: {exc}"}
