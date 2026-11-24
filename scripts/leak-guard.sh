#!/usr/bin/env bash
# Refuse any content that names a real project (invariant 1 of ROADMAP.md).
#
#   scripts/leak-guard.sh            scan every tracked file
#   scripts/leak-guard.sh --staged   scan what is about to be committed (pre-commit hook)
#
# The deny-list never lives in this repository, or it would be the leak itself. It is read from
# QUORUM_DENYLIST (one extended regex per line, case-insensitive; CI passes it as a secret), or
# from ~/.config/quorum/denylist. Commit messages are checked by the commit-msg hook.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"

patterns=$(mktemp); trap 'rm -f "$patterns"' EXIT
if [[ -n ${QUORUM_DENYLIST:-} ]]; then
  printf '%s\n' "$QUORUM_DENYLIST" > "$patterns"
elif [[ -r $HOME/.config/quorum/denylist ]]; then
  cp "$HOME/.config/quorum/denylist" "$patterns"
else
  echo "leak-guard: no deny-list (QUORUM_DENYLIST or ~/.config/quorum/denylist): refusing to pass blind." >&2
  exit 2
fi
sed -i -e '/^[[:space:]]*#/d' -e '/^[[:space:]]*$/d' "$patterns"
[[ -s $patterns ]] || { echo "leak-guard: empty deny-list." >&2; exit 2; }

if [[ ${1:-} == --staged ]]; then
  hits=$(git diff --cached --name-only -z --diff-filter=ACMR | xargs -0 -r git grep --cached -n -I -i -E -f "$patterns" -- 2>/dev/null || true)
  names=$(git diff --cached --name-only --diff-filter=ACMR | grep -i -E -f "$patterns" || true)
elif [[ ${1:-} == --message ]]; then
  hits=$(grep -n -i -E -f "$patterns" "$2" || true); names=""
else
  hits=$(git grep -n -I -i -E -f "$patterns" -- 2>/dev/null || true)
  names=$(git ls-files | grep -i -E -f "$patterns" || true)
fi

if [[ -n $hits || -n $names ]]; then
  echo "leak-guard: project-specific content found (invariant 1). Matching lines are not printed;" >&2
  echo "fix the files below, then retry:" >&2
  { [[ -n $hits ]] && cut -d: -f1,2 <<<"$hits"; [[ -n $names ]] && echo "$names (file name)"; } | sort -u >&2
  exit 1
fi
echo "leak-guard: clean."
