"""Find and load the configuration of the project quorum is working on.

Lookup order, first match wins:
  1. the file named by the QUORUM_CONFIG environment variable;
  2. `.quorum/config.yaml` in the working directory or one of its parents;
  3. the projects map `~/.config/quorum/projects.yaml`: `{<directory prefix>: <config file>}`, longest
     prefix wins. It lets a pack live outside a repository you cannot add files to.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pylib  # noqa: F401,E402 — quorum's private library folder on sys.path
import yaml

PROJECTS_MAP = Path("~/.config/quorum/projects.yaml").expanduser()
DEFAULT_ARCHIVE_ROOT = Path("~/.local/share/quorum").expanduser()


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class Config:
    path: Path
    data: dict[str, Any]

    @property
    def name(self) -> str:
        return self.data["name"]

    @property
    def archive(self) -> Path:
        custom = self.data.get("archive")
        return Path(custom).expanduser() if custom else DEFAULT_ARCHIVE_ROOT / self.name

    def get(self, dotted: str, default: Any = None) -> Any:
        """`checks.back.types` → the value, or `default` when any part is missing."""
        node: Any = self.data
        for part in dotted.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node


def find(cwd: Path | None = None, env: dict[str, str] | None = None, projects_map: Path = PROJECTS_MAP) -> Path | None:
    env = os.environ if env is None else env
    if env.get("QUORUM_CONFIG"):
        return Path(env["QUORUM_CONFIG"]).expanduser()
    cwd = (cwd or Path.cwd()).resolve()
    for directory in (cwd, *cwd.parents):
        candidate = directory / ".quorum" / "config.yaml"
        if candidate.is_file():
            return candidate
    if projects_map.is_file():
        mapping = yaml.safe_load(projects_map.read_text()) or {}
        best: tuple[int, Path] | None = None
        for prefix, config in mapping.items():
            root = Path(prefix).expanduser().resolve()
            if cwd == root or root in cwd.parents:
                depth = len(root.parts)
                if best is None or depth > best[0]:
                    best = (depth, Path(config).expanduser())
        if best:
            return best[1]
    return None


def load(cwd: Path | None = None, env: dict[str, str] | None = None, projects_map: Path = PROJECTS_MAP) -> Config:
    path = find(cwd, env, projects_map)
    if path is None:
        raise ConfigError("no quorum configuration for this directory (QUORUM_CONFIG, .quorum/config.yaml or ~/.config/quorum/projects.yaml)")
    if not path.is_file():
        raise ConfigError(f"configuration file not found: {path}")
    data = yaml.safe_load(path.read_text()) or {}
    if not isinstance(data, dict) or "name" not in data:
        raise ConfigError(f"{path}: not a quorum configuration (no `name`)")
    return Config(path=path, data=data)
