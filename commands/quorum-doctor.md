---
description: Check that quorum is correctly set up for this project - configuration, archive, forge, checks, knowledge, notifications - and say precisely what to fix.
---

Run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/doctor.py" --cwd "$PWD"` and show its output as it is.
Change nothing. Then, for each line marked `✗` or `!`, say in one sentence what it breaks and the
fix it names, in the language of `owner.language` when a configuration was found (English
otherwise). Never print a token or the content of a secret file.
