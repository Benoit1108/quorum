"""quorum's private Python library folder: PyYAML and jsonschema without touching the system.

Imported first by every module that needs them: it puts the folder on `sys.path`. The session hook
fills it once, at the first session start where the libraries are missing (`install`).
"""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

PYLIB = Path(os.environ.get("QUORUM_PYLIB", "~/.local/share/quorum/pylib")).expanduser()
NEEDED = {"yaml": "pyyaml", "jsonschema": "jsonschema"}

if PYLIB.is_dir() and str(PYLIB) not in sys.path:
    sys.path.append(str(PYLIB))


def missing() -> list[str]:
    return [package for module, package in NEEDED.items() if importlib.util.find_spec(module) is None]


def install() -> str | None:
    """Install what is missing into PYLIB; returns the error, or None."""
    packages = missing()
    if not packages:
        return None
    PYLIB.mkdir(parents=True, exist_ok=True)
    try:
        result = subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check",
                                 "--target", str(PYLIB), *packages], capture_output=True, text=True, timeout=180)
    except (OSError, subprocess.TimeoutExpired) as error:
        return str(error)
    if result.returncode != 0:
        return (result.stderr or result.stdout).strip()[-500:]
    if str(PYLIB) not in sys.path:
        sys.path.append(str(PYLIB))
    importlib.invalidate_caches()
    return None if not missing() else "installed, but still not importable"
