"""Tell the user it is their turn: desktop notification, and ntfy when configured.

Configuration (`notify` in the project pack):
  desktop: true                 notify-send, default on
  ntfy: { url: https://ntfy.sh, topicFile: ~/.config/quorum/ntfy-topic }
  open: [gnome-terminal, --tab, --, claude, attach, "{session}"]   optional, see open_session.py

The title says what kind of wait it is (a question, a permission, a blocker), the body says what.
A notification about a background session carries an "Open the session" button, which opens it in a
new terminal tab (open_session.py). The phone only ever gets the ticket key and the kind of wait,
never the note: it may carry project details, and ntfy topics are readable by anyone who knows them.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

LABELS = {
    "en": {"question": "question for you", "permission": "permission asked", "waiting": "waiting for you",
           "blocked": "blocked", "open": "Open the session"},
    "fr": {"question": "question pour toi", "permission": "permission demandée", "waiting": "attend ta réponse",
           "blocked": "bloqué", "open": "Ouvrir la session"},
}


def labels(language: str | None) -> dict:
    return LABELS.get((language or "en").split("-")[0].lower(), LABELS["en"])


def kind_of(message: str, question: Path | None = None) -> str:
    """What a Claude Code notification waits for: a permission, a question written by quorum, or input."""
    text = (message or "").lower()
    if "permission" in text:
        return "permission"
    if question is not None and question.is_file():
        return "question"
    return "waiting"


def question_line(question: Path) -> str:
    """The first meaningful line of a question.md, for the notification body."""
    try:
        for line in question.read_text().splitlines():
            line = line.strip().lstrip("#").strip()
            if line:
                return line[:200]
    except OSError:
        pass
    return ""


def send(settings: dict, key: str, title: str, body: str, *, language: str | None = None,
         session: str | None = None, config_dir: str | None = None) -> None:
    """`title` is a kind (question, permission, waiting, blocked) or free text. `session`: the id of the
    session that waits; when it runs in the background, the notification offers to open it."""
    settings = settings or {}
    words = labels(language)
    heading = f"{key} · {words.get(title, title)}"
    if settings.get("desktop", True) and shutil.which("notify-send"):
        if session:
            # Detached: notify-send waits for the click, and the hook must not.
            subprocess.Popen([sys.executable, str(Path(__file__).resolve().parent / "open_session.py"),
                              "--notify", heading, body, words["open"], session, config_dir or os.getcwd()],
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
        else:
            subprocess.run(["notify-send", "-a", "Claude Code", "-u", "critical", heading, body],
                           capture_output=True, timeout=5, check=False)
    ntfy = settings.get("ntfy") or {}
    topic_file = Path(ntfy.get("topicFile", "")).expanduser() if ntfy.get("topicFile") else None
    if topic_file and topic_file.is_file():
        topic = topic_file.read_text().strip()
        url = f"{ntfy.get('url', 'https://ntfy.sh').rstrip('/')}/{topic}"
        request = urllib.request.Request(url, data=heading.encode(), headers={"Title": "Claude Code"})
        try:
            urllib.request.urlopen(request, timeout=10).close()
        except OSError:
            pass
