#!/usr/bin/env python3
"""Open a background Claude Code session in a new terminal tab, from a click.

  open_session.py <session>                 open it (an id, a name, or a quorum-session:// link)
  open_session.py --install                 register quorum-session:// links (Linux, xdg): the
                                            panel's ticket rows then open their session on click
  open_session.py --notify <title> <body> <button> <session-id> <dir>
                                            used by notify.py: a notification with a button that
                                            opens the session, when it runs in the background

The terminal command comes from `notify.open` in the project pack (an argument list where
`{session}` is replaced), else from the first terminal found: gnome-terminal, ptyxis, konsole,
wezterm, x-terminal-emulator, or Terminal on macOS.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import urllib.parse
from pathlib import Path

SCHEME = "quorum-session"

TERMINALS = [
    ("gnome-terminal", ["gnome-terminal", "--tab", "--", "claude", "attach", "{session}"]),
    ("ptyxis", ["ptyxis", "--tab", "--", "claude", "attach", "{session}"]),
    ("konsole", ["konsole", "--new-tab", "-e", "claude", "attach", "{session}"]),
    ("wezterm", ["wezterm", "cli", "spawn", "--", "claude", "attach", "{session}"]),
    ("x-terminal-emulator", ["x-terminal-emulator", "-e", "claude", "attach", "{session}"]),
    ("osascript", ["osascript", "-e", 'tell application "Terminal" to do script "claude attach \'{session}\'"']),
]


def target_of(argument: str) -> str:
    """`quorum-session://quorum%20ACME-12` → `quorum ACME-12`; anything else is taken as it is."""
    if argument.startswith(f"{SCHEME}:"):
        argument = argument.split(":", 1)[1].lstrip("/")
        argument = urllib.parse.unquote(argument).rstrip("/")
    return argument


def link(session: str) -> str:
    return f"{SCHEME}://{urllib.parse.quote(session, safe='')}"


def command(session: str, configured: list | None = None, which=shutil.which) -> list[str] | None:
    template = configured
    if not template:
        template = next((argv for name, argv in TERMINALS if which(name)), None)
    if not template:
        return None
    return [part.replace("{session}", session) for part in template]


def configured_open(directory: str) -> list | None:
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from quorum_config import ConfigError, load
        try:
            return load(Path(directory)).get("notify.open")
        except ConfigError:
            return None
    except Exception:  # no configuration library: fall back on the terminals found
        return None


def open_session(session: str, directory: str = ".") -> bool:
    argv = command(session, configured_open(directory))
    if not argv:
        return False
    subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)
    return True


def background_id(session_id: str) -> str | None:
    """The short id `claude attach` takes, when the session runs in the background; None otherwise."""
    try:
        out = subprocess.run(["claude", "agents", "--json"], capture_output=True, text=True, timeout=20).stdout
        for agent in json.loads(out or "[]"):
            if agent.get("sessionId") == session_id and agent.get("kind") == "background":
                return agent.get("id") or session_id
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return None


def notify(title: str, body: str, button: str, session_id: str, directory: str) -> None:
    base = ["notify-send", "-a", "Claude Code", "-u", "critical"]
    short = background_id(session_id)
    if not short:
        subprocess.run(base + [title, body], capture_output=True, timeout=10, check=False)
        return
    try:
        # Waits for the click (or the notification's closing); detached from the hook by notify.py.
        clicked = subprocess.run(base + ["-A", f"open={button}", "--wait", title, body],
                                 capture_output=True, text=True, timeout=6 * 3600).stdout.strip()
    except subprocess.SubprocessError:
        return
    if clicked == "open":
        open_session(short, directory)


def install() -> int:
    if sys.platform == "darwin" or not shutil.which("xdg-mime"):
        print("quorum-session links: Linux with xdg-utils only. Use `claude attach <name>` instead.")
        return 1
    applications = Path.home() / ".local/share/applications"
    applications.mkdir(parents=True, exist_ok=True)
    desktop = applications / "quorum-session.desktop"
    desktop.write_text("[Desktop Entry]\nType=Application\nName=quorum session\nNoDisplay=true\n"
                       f"Exec={sys.executable} {Path(__file__).resolve()} %u\n"
                       f"MimeType=x-scheme-handler/{SCHEME};\n")
    subprocess.run(["xdg-mime", "default", desktop.name, f"x-scheme-handler/{SCHEME}"], check=False)
    if shutil.which("update-desktop-database"):
        subprocess.run(["update-desktop-database", str(applications)], capture_output=True, check=False)
    print(f"{SCHEME}:// links now open their session in a new terminal tab ({desktop}).")
    return 0


def main(argv: list[str]) -> int:
    if argv[:1] == ["--install"]:
        return install()
    if argv[:1] == ["--notify"] and len(argv) == 6:
        notify(*argv[1:])
        return 0
    if len(argv) != 1:
        print(__doc__)
        return 2
    return 0 if open_session(target_of(argv[0])) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
