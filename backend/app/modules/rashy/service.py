"""Safe subprocess bridge between OmniMind AI and an isolated eniyos/rashy installation.

Safety policy:
- Web API calls strictly enforce `--dry-run --no-tap` (never injects live OS input).
- Task prompts pass through OmniMind AI Harness `validate_input()` guardrails first.
- Providers are restricted to an explicit local allowlist (`fake:demo`, `ollama:*`).
- Execution runs inside `backend/data/rashy_runs` so session logs stay gitignored.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

from fastapi import HTTPException, status

from app.harness.guardrails import validate_input
from app.rsi.experience_collector import record_experience

_REPO_ROOT = Path(__file__).resolve().parents[4]
_ISOLATED_EXE = _REPO_ROOT / "integrations" / "rashy" / ".venv" / "Scripts" / "rashy.exe"
_ISOLATED_POSIX = _REPO_ROOT / "integrations" / "rashy" / ".venv" / "bin" / "rashy"
_RUNS_DIR = _REPO_ROOT / "backend" / "data" / "rashy_runs"

_CMD_LINE_RE = re.compile(r"^\[\s*[\d.]+\]\s+cmd\s+(\S+)\s+(.+)$")
_GATE_LINE_RE = re.compile(r"^\[\s*[\d.]+\]\s+gate:\s+(.+)$")
_RESULT_LINE_RE = re.compile(r"^\[\s*[\d.]+\]\s+result:\s+(.+)$")
_ALLOWED_PROVIDER_RE = re.compile(r"^(fake:demo|ollama:[A-Za-z0-9._:/-]+)$")


def find_rashy_executable() -> Path | None:
    if _ISOLATED_EXE.exists():
        return _ISOLATED_EXE
    if _ISOLATED_POSIX.exists():
        return _ISOLATED_POSIX
    on_path = shutil.which("rashy")
    return Path(on_path) if on_path else None


def _run_cli(args: list[str], *, timeout_s: int = 30) -> tuple[int, str]:
    exe = find_rashy_executable()
    if not exe:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Rashy is not installed. Run the isolated setup under integrations/rashy/.venv.",
        )
    _RUNS_DIR.mkdir(parents=True, exist_ok=True)
    try:
        proc = subprocess.run(
            [str(exe), *args],
            cwd=str(_RUNS_DIR),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_s,
            check=False,
        )
        combined = "\n".join(part for part in (proc.stdout.strip(), proc.stderr.strip()) if part)
        return proc.returncode, combined
    except subprocess.TimeoutExpired as exc:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail=f"Rashy command timed out after {timeout_s}s.",
        ) from exc


def parse_dry_run_output(output: str) -> dict[str, Any]:
    commands: list[dict[str, str]] = []
    gates: list[str] = []
    result_summary = ""
    for raw in output.splitlines():
        line = raw.strip()
        m_cmd = _CMD_LINE_RE.match(line)
        if m_cmd:
            commands.append({"step": m_cmd.group(1), "command": m_cmd.group(2).strip()})
            continue
        m_gate = _GATE_LINE_RE.match(line)
        if m_gate:
            gates.append(m_gate.group(1).strip())
            continue
        m_res = _RESULT_LINE_RE.match(line)
        if m_res:
            result_summary = m_res.group(1).strip()
    return {
        "commands": commands,
        "safety_gates": gates,
        "result_summary": result_summary,
    }


def get_status() -> dict[str, Any]:
    exe = find_rashy_executable()
    version = None
    if exe:
        try:
            code, out = _run_cli(["--version"], timeout_s=10)
            if code == 0:
                version = out.splitlines()[0].strip()
        except Exception:
            version = None
    return {
        "installed": exe is not None,
        "version": version,
        "executable": str(exe) if exe else None,
        "mode_policy": "dry-run-only",
        "allowed_providers": ["fake:demo", "ollama:qwen3:4b"],
        "mcp_command": f'"{exe}" mcp' if exe else "rashy mcp",
        "platform_note": (
            "Windows preview mode: Rashy captures screens via mss and enforces "
            "dry-run-only planning with safety-gate checks from the OmniMind web API."
        ),
    }


def run_doctor() -> dict[str, Any]:
    code, out = _run_cli(["doctor"], timeout_s=20)
    return {
        "exit_code": code,
        "output": out,
        "ollama_reachable": "ollama" in out.lower() and "reachable" in out.lower(),
    }


def run_dry_run(
    *,
    workspace_id: str,
    task_text: str,
    provider: str = "fake:demo",
    max_turns: int = 2,
) -> dict[str, Any]:
    if not _ALLOWED_PROVIDER_RE.match(provider):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provider must be 'fake:demo' or an 'ollama:<model>' identifier.",
        )

    guard = validate_input(task_text, max_chars=500, block_injections=True)
    if not guard.allowed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=guard.reason or "Task blocked by AI Harness guardrails.",
        )

    bounded_turns = max(1, min(int(max_turns), 4))
    timeout_s = 30 if provider == "fake:demo" else 120
    start = time.perf_counter()
    code, out = _run_cli(
        [
            "run",
            "--provider",
            provider,
            "--decider",
            "local",
            "--dry-run",
            "--no-tap",
            "--max-turns",
            str(bounded_turns),
            "--text",
            guard.sanitized_text,
        ],
        timeout_s=timeout_s,
    )
    latency_ms = max(1, int((time.perf_counter() - start) * 1000))
    parsed = parse_dry_run_output(out)

    try:
        record_experience(
            workspace_id=workspace_id,
            prompt=guard.sanitized_text,
            response_text=parsed["result_summary"] or out[:400],
            task_type="computer_use_dry_run",
            provider="rashy",
            model=provider,
            prompt_version="rashy-0.3.0",
            latency_ms=latency_ms,
            tokens_per_sec=0.0,
            verification_risk="low" if code == 0 else "high",
            error_type=None if code == 0 else "rashy_cli_error",
        )
    except Exception:
        pass

    return {
        "exit_code": code,
        "provider": provider,
        "mode": "dry-run",
        "latency_ms": latency_ms,
        "commands": parsed["commands"],
        "safety_gates": parsed["safety_gates"],
        "result_summary": parsed["result_summary"],
        "raw_output": out,
    }


def list_notes() -> dict[str, Any]:
    code, out = _run_cli(["notes", "list"], timeout_s=10)
    return {"exit_code": code, "output": out}


def add_note(app_name: str, note: str) -> dict[str, Any]:
    clean_app = app_name.strip()
    clean_note = note.strip()
    if not clean_app or len(clean_app) > 64:
        raise HTTPException(status_code=400, detail="App name must be 1–64 characters.")
    if not clean_note or len(clean_note) > 200:
        raise HTTPException(status_code=400, detail="Note must be 1–200 characters.")
    code, out = _run_cli(["notes", "add", clean_app, clean_note], timeout_s=10)
    return {"exit_code": code, "output": out}


def remove_notes(app_name: str) -> dict[str, Any]:
    clean_app = app_name.strip()
    if not clean_app or len(clean_app) > 64:
        raise HTTPException(status_code=400, detail="App name must be 1–64 characters.")
    code, out = _run_cli(["notes", "remove", clean_app], timeout_s=10)
    return {"exit_code": code, "output": out}
