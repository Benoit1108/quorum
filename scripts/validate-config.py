#!/usr/bin/env python3
"""Validate a quorum project configuration against schema/config.schema.json.

  scripts/validate-config.py <config.yaml> [...]

Needs PyYAML and jsonschema (declared in the README). Exit 1 on the first invalid file.
"""
import json
import sys
from pathlib import Path

try:
    import pylib  # noqa: F401,E402 — quorum's private library folder on sys.path
    import yaml
    from jsonschema import Draft202012Validator
except ImportError as error:  # pragma: no cover
    sys.exit(f"missing dependency: {error.name} (pip install pyyaml jsonschema)")

SCHEMA = Path(__file__).resolve().parent.parent / "schema" / "config.schema.json"


def main(paths: list[str]) -> int:
    if not paths:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    validator = Draft202012Validator(json.loads(SCHEMA.read_text()), format_checker=Draft202012Validator.FORMAT_CHECKER)
    status = 0
    for path in paths:
        data = yaml.safe_load(Path(path).read_text())
        errors = sorted(validator.iter_errors(data), key=lambda e: list(e.path))
        if errors:
            status = 1
            for error in errors:
                where = "/".join(str(p) for p in error.path) or "(root)"
                print(f"{path}: {where}: {error.message}")
        else:
            print(f"{path}: valid")
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
