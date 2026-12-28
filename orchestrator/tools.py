"""Sandboxed tools exposed to agents. Writes are limited to task `outputs` globs; commands to an allowlist, no shell."""
import fnmatch
import pathlib
import shlex
import subprocess

ROOT = pathlib.Path(__file__).resolve().parent.parent

TOOLS = [
    {"name": "read_file", "description": "Read a repo file (truncated if large).",
     "input_schema": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}},
    {"name": "write_file", "description": "Create/overwrite a file inside the task's allowed output paths.",
     "input_schema": {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}},
                      "required": ["path", "content"]}},
    {"name": "run", "description": "Run an allowlisted command (no shell, no pipes).",
     "input_schema": {"type": "object", "properties": {"cmd": {"type": "string"}}, "required": ["cmd"]}},
    {"name": "finish", "description": "End the task. handoff <=120 words per contracts/handoff.md.",
     "input_schema": {"type": "object", "properties": {"status": {"enum": ["done", "blocked"]},
                                                      "handoff": {"type": "string"}}, "required": ["status", "handoff"]}},
]


def clip(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    h = limit * 2 // 3
    return text[:h] + f"\n...[{len(text) - limit} chars cut]...\n" + text[-(limit - h):]


def safe_path(rel: str) -> pathlib.Path:
    p = (ROOT / rel).resolve()
    if ROOT not in p.parents and p != ROOT:
        raise ValueError("path escapes repo")
    return p


def can_write(rel: str, globs: list[str]) -> bool:
    rel = pathlib.PurePosixPath(rel).as_posix()
    return any(fnmatch.fnmatch(rel, g) for g in globs)


def can_run(cmd: str, allowed: list[str]) -> bool:
    if any(c in cmd for c in ";&|><`$\n"):
        return False
    return any(cmd == a or cmd.startswith(a + " ") for a in allowed)


def run_cmd(cmd: str, timeout: int = 120) -> tuple[int, str]:
    try:
        r = subprocess.run(shlex.split(cmd), cwd=ROOT, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout + r.stderr)
    except FileNotFoundError:
        return 127, f"tool not found: {cmd.split()[0]}"
    except subprocess.TimeoutExpired:
        return 124, "timeout"
