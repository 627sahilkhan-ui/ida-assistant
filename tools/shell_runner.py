"""Safe subprocess test runner for the Phase 3 Tester node.

Runs test commands with shell=False and explicit timeouts so the multi-agent
workflow can verify code edits without exposing arbitrary shell injection.
"""

from __future__ import annotations

import os
import shlex
import subprocess
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class TestRunResult:
    """Structured result returned by the Tester node."""

    passed: bool
    returncode: int
    command: list[str]
    stdout: str
    stderr: str
    duration_s: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def default_test_command() -> list[str]:
    return [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"]


def parse_command(command: str | list[str] | None) -> list[str]:
    if command is None:
        return default_test_command()
    if isinstance(command, list):
        return [str(part) for part in command if str(part)]
    return shlex.split(command, posix=False)


def run_tests(
    command: str | list[str] | None = None,
    *,
    cwd: Path | str | None = None,
    timeout: float = 60.0,
) -> TestRunResult:
    """Execute a test command inside `cwd` and return structured pass/fail info."""
    cmd = parse_command(command)
    work_dir = Path(cwd).resolve() if cwd else Path.cwd().resolve()
    start = time.perf_counter()

    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"

    try:
        completed = subprocess.run(
            cmd,
            cwd=str(work_dir),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            shell=False,
            env=env,
        )
        duration = round(time.perf_counter() - start, 3)
        return TestRunResult(
            passed=completed.returncode == 0,
            returncode=completed.returncode,
            command=cmd,
            stdout=completed.stdout[-4000:],
            stderr=completed.stderr[-4000:],
            duration_s=duration,
        )
    except subprocess.TimeoutExpired as exc:
        duration = round(time.perf_counter() - start, 3)
        return TestRunResult(
            passed=False,
            returncode=-1,
            command=cmd,
            stdout=(exc.stdout or "")[-2000:] if isinstance(exc.stdout, str) else "",
            stderr=f"Test command timed out after {timeout}s",
            duration_s=duration,
        )
    except OSError as exc:
        duration = round(time.perf_counter() - start, 3)
        return TestRunResult(
            passed=False,
            returncode=-1,
            command=cmd,
            stdout="",
            stderr=str(exc),
            duration_s=duration,
        )
