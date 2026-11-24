#!/usr/bin/env python3
"""Print a value of the current project's quorum configuration, as JSON.

  scripts/config-get.py                  the whole configuration, plus `_path` and `_archive`
  scripts/config-get.py checks.back      one dotted key (null when absent)
  scripts/config-get.py --cwd DIR KEY    for another directory
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from quorum_config import ConfigError, load  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--cwd", default=".")
    parser.add_argument("key", nargs="?")
    args = parser.parse_args()
    try:
        config = load(Path(args.cwd))
    except ConfigError as error:
        print(json.dumps({"error": str(error)}))
        return 1
    if args.key:
        print(json.dumps(config.get(args.key), ensure_ascii=False, indent=2))
    else:
        print(json.dumps({**config.data, "_path": str(config.path), "_archive": str(config.archive)}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
