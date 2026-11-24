#!/usr/bin/env bash
# Build and install the local editor extension that styles guides in the Markdown preview.
#   scripts/install-preview-style.sh [codium|code]   (default: codium if present, else code)
# `markdown.styles` is not enough: its paths resolve against the folder open in the editor.
# Needs npx (it fetches @vscode/vsce) and the editor's CLI. Run it again after editing the CSS.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
editor=${1:-$(command -v codium >/dev/null && echo codium || echo code)}
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
cp "$here/knowledge/preview/package.json" "$here/knowledge/preview/guides.css" "$tmp/"
printf '# quorum guides style\nLocal extension built by quorum.\n' > "$tmp/README.md"
( cd "$tmp" && npx --yes @vscode/vsce@3 package --allow-missing-repository --skip-license -o guides-style.vsix >/dev/null )
"$editor" --install-extension "$tmp/guides-style.vsix" --force
echo "Installed. Reload the editor window, then open a guide in the preview."
