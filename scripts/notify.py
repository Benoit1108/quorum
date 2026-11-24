"""Tell the user it is their turn: desktop notification, and ntfy when configured.

Configuration (`notify` in the project pack):
  desktop: true                 notify-send, default on
  ntfy: { url: https://ntfy.sh, topicFile: ~/.config/quorum/ntfy-topic }
The phone only ever gets the ticket key and the kind of wait, never the note: it may carry
project details, and ntfy topics are readable by anyone who knows them.
"""
from __future__ import annotations

import shutil
import subprocess
import urllib.request
from pathlib import Path


def send(settings: dict, key: str, title: str, body: str) -> None:
    settings = settings or {}
    if settings.get("desktop", True) and shutil.which("notify-send"):
        subprocess.run(["notify-send", "-a", "Claude Code", "-u", "critical", f"{key}: {title}", body],
                       capture_output=True, timeout=5, check=False)
    ntfy = settings.get("ntfy") or {}
    topic_file = Path(ntfy.get("topicFile", "")).expanduser() if ntfy.get("topicFile") else None
    if topic_file and topic_file.is_file():
        topic = topic_file.read_text().strip()
        url = f"{ntfy.get('url', 'https://ntfy.sh').rstrip('/')}/{topic}"
        request = urllib.request.Request(url, data=f"{key}: {title}".encode(), headers={"Title": "Claude Code"})
        try:
            urllib.request.urlopen(request, timeout=10).close()
        except OSError:
            pass
