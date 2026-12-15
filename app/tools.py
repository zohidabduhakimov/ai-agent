from __future__ import annotations

import ast
from dataclasses import dataclass
from datetime import datetime, timezone
from html.parser import HTMLParser
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import Any, Callable
import urllib.parse
import urllib.request

MAX_OUTPUT_CHARS = 8000
MAX_FILE_READ_BYTES = 32_768
MAX_EXPONENT = 1000
MAX_FACTORIAL = 2000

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


@dataclass(frozen=True)
class ToolSpec:
    """Definition and handler for an agent tool."""

    name: str
    description: str
    parameters: dict[str, Any]
    handler: Callable[..., dict[str, Any]]


class ToolRegistry:
    """Registry holding all tools exposed to the LLM."""

    SAFE_PUBLIC_TOOLS = {"calculate", "get_current_datetime", "web_search"}

    def __init__(
        self,
        *,
        sandbox_dir: Path,
        python_timeout_seconds: int = 15,
        public_safe_only: bool = False,
    ) -> None:
        self.sandbox_dir = sandbox_dir
        self.python_timeout_seconds = python_timeout_seconds
        self.public_safe_only = public_safe_only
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

    def execute(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        spec = self._tools.get(name)
        if spec is None:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        try:
            return spec.handler(**arguments)
        except TypeError as exc:
            return {"ok": False, "error": f"Invalid arguments for {name}: {exc}"}
        except Exception as exc:
            return {"ok": False, "error": f"Tool execution error in {name}: {exc}"}
