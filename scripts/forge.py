"""Forge adapter, first part: protected branches, read from GitLab or GitHub and cached one day.

The configuration may list them (`forge.protectedBranches: [main, release]`, or `[]` for a trunk-based
project that commits on its default branch) or ask for the forge API (`protectedBranches: api`). The
forge may answer that nothing is protected. A failed call falls back to the last cached list, then
to `main` and `master`: a guard that cannot reach the network must still guard something.
"""
from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path
from urllib.parse import quote

CACHE_SECONDS = 24 * 3600
FALLBACK = ["main", "master"]


def _fetch(forge: dict) -> list[str] | None:
    kind, project = forge.get("kind"), str(forge.get("project", ""))
    if kind == "gitlab":
        command = ["glab", "api", f"projects/{quote(project, safe='')}/protected_branches?per_page=100"]
    elif kind == "github":
        command = ["gh", "api", f"repos/{project}/branches?protected=true&per_page=100"]
    else:
        return None
    env = None
    if kind == "gitlab" and forge.get("host"):  # glab picks its host from GITLAB_HOST
        env = {**os.environ, "GITLAB_HOST": forge["host"]}
    try:
        out = subprocess.run(command, capture_output=True, text=True, timeout=5, env=env, check=True).stdout
        return sorted({branch["name"] for branch in json.loads(out)})  # may be empty: nothing protected
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        return None


def protected_branches(config_data: dict, cache_dir: Path, fetch=_fetch, clock=time.time) -> list[str]:
    forge = config_data.get("forge", {})
    setting = forge.get("protectedBranches", "api")
    if isinstance(setting, list):
        return setting
    cache = cache_dir / "protected-branches.json"
    cached = None
    if cache.is_file():
        try:
            cached = json.loads(cache.read_text())
        except ValueError:
            cached = None
    if cached and clock() - cached.get("at", 0) < CACHE_SECONDS:
        return cached["branches"]
    fresh = fetch(forge)
    if fresh is not None:  # an empty list is an answer: the forge protects no branch
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps({"at": clock(), "branches": fresh}))
        return fresh
    return cached["branches"] if cached else FALLBACK
