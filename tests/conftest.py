"""Shared test helpers: script imports, fixture paths, a clean language environment."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "skills" / "tofucheck" / "scripts"
FIXTURES = ROOT / "tests" / "fixtures"

# Appended (not prepended) so a script can never shadow an installed package.
if str(SCRIPTS) not in sys.path:
    sys.path.append(str(SCRIPTS))

LANG_VARS = ("TOFUCHECK_LANG", "LC_ALL", "LC_MESSAGES", "LANG")


@pytest.fixture(autouse=True)
def clean_env(monkeypatch, tmp_path):
    """English by default, and never touch the real index cache."""
    for var in LANG_VARS:
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("TOFUCHECK_CACHE_DIR", str(tmp_path / "cache"))


@pytest.fixture
def fonts() -> Path:
    return FIXTURES / "fonts"


@pytest.fixture
def pdfs() -> Path:
    return FIXTURES / "pdf"


@pytest.fixture
def logs() -> Path:
    return FIXTURES / "logs"


@pytest.fixture
def cli(capsys):
    """Run ``module.main(args)`` in-process and return (exit code, stdout, stderr)."""

    def run(main, *args: str) -> tuple[int, str, str]:
        capsys.readouterr()
        try:
            code = main(list(args))
        except SystemExit as exc:  # argparse --help / usage errors
            code = exc.code if isinstance(exc.code, int) else 1
        captured = capsys.readouterr()
        return code, captured.out, captured.err

    return run


def run_script(name: str, *args: str, env: dict[str, str] | None = None, stdin: str | None = None, cwd=None):
    """Run a script as a real process (the way an agent does)."""
    full_env = {k: v for k, v in os.environ.items() if k not in LANG_VARS}
    full_env.update(env or {})
    return subprocess.run(
        [sys.executable, str(SCRIPTS / name), *args],
        capture_output=True,
        text=True,
        input=stdin,
        env=full_env,
        timeout=120,
        cwd=cwd,
    )
