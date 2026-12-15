#!/usr/bin/env python3
"""Write docs/assets/demo.cast, a 30-second simulated quorum session, and render it to demo.gif.

  python3 docs/assets/demo.py            the .cast only
  python3 docs/assets/demo.py --gif      also docs/assets/demo.gif (needs agg and gifsicle)

Nothing is recorded: every frame is drawn here, with its delay, so the demo is the same on every run
and costs nothing. The chat is on the left, the panel on the right, as in a wide terminal. The ticket
is the demo project's (export a reading list as Markdown). Colours: the banner's (banner.py).
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
COLS, ROWS = 118, 30
LEFT, RIGHT = 69, 47           # chat width, panel width (one column of separator between them)

RGB = {"fg": (205, 217, 229), "muted": (118, 131, 144), "faint": (84, 94, 106), "line": (68, 76, 86),
       "blue": (83, 155, 245), "purple": (176, 131, 240), "amber": (218, 170, 63), "cyan": (57, 197, 207),
       "pink": (226, 117, 173), "green": (87, 171, 90), "red": (229, 83, 75), "claude": (217, 119, 87)}
# Each role in its colour, as the panel draws it (panel/hooks/register.tsx, ROLE_COLORS).
ROLE = {"analyst": "a371f7", "tester": "1b9fad", "backend": "4184e4", "frontend": "d2649f",
        "reviewer": "c04fc4", "shipper": "7d8a99"}
RGB.update({name: tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) for name, h in ROLE.items()})
# agg theme: background, foreground, then the 16 ANSI colours (GitHub Dark Dimmed).
THEME = ",".join(["22272e", "cdd9e5", "545d68", "f47067", "57ab5a", "c69026", "539bf5", "b083f0", "39c5cf",
                  "909dab", "636e7b", "ff938a", "6bc46d", "daaa3f", "6cb6ff", "dcbdfb", "56d4dd", "cdd9e5"])


def c(name: str, text: str, bold: bool = False) -> str:
    r, g, b = RGB[name]
    return f"\x1b[{'1;' if bold else ''}38;2;{r};{g};{b}m{text}\x1b[0m"


ANSI = re.compile(r"\x1b\[[0-9;]*m")


def width(text: str) -> int:
    return len(ANSI.sub("", text))


def pad(text: str, n: int) -> str:
    w = width(text)
    if w > n:  # cut on visible characters, keeping the escapes
        out, seen = "", 0
        for part in re.split(r"(\x1b\[[0-9;]*m)", text):
            if part.startswith("\x1b"):
                out += part
            else:
                out += part[: max(0, n - seen)]
                seen += len(part)
        return out + "\x1b[0m"
    return text + " " * (n - w)


PHASES = ["Frame", "Refine", "Build", "Review", "Ship"]
SPIN = "✻✳✶✷✸✹"


class Demo:
    def __init__(self) -> None:
        self.t = 0.0
        self.events: list[list] = []
        self.chat: list[str] = []
        self.prompt = ""
        self.working: str | None = None
        self.tick = 0
        self.phase = -1
        self.shipped = False
        self.waiting: str | None = None
        self.roles: list[list] = []      # [name, state, note]  state: run | done | ko
        self.checks: list[tuple] = []    # (ok, label, value)
        self.journal: list[str] = []

    # ── drawing ──────────────────────────────────────────────────────────────
    def panel(self) -> list[str]:
        out = []
        status = ("done", "green") if self.shipped else ("waiting", "amber") if self.waiting else ("running", "blue")
        out.append(" " + c("claude", "◆ quorum", True) + c("muted", " · ") + c("fg", "DEMO-5", True)
                   + " " * 12 + c(status[1], f"● {status[0]}"))
        out.append(" " + c("muted", "Export a reading list as Markdown"))
        bar = RIGHT - 16
        filled = bar if self.shipped else 0 if self.phase < 0 else round(bar * (self.phase + 0.5) / len(PHASES))
        name = "Shipped" if self.shipped else PHASES[self.phase] if self.phase >= 0 else "Starting"
        rank = "" if self.shipped or self.phase < 0 else f" {self.phase + 1}/{len(PHASES)}"
        out.append(" " + c("green" if self.shipped else "purple", "━" * filled) + c("line", "─" * (bar - filled))
                   + "  " + c("fg", name, True) + c("muted", rank))
        out.append("")
        if self.waiting:
            out.append(" " + c("amber", "▌ YOUR TURN", True))
            out.append(" " + c("amber", "▌ ") + c("fg", self.waiting))
            out.append("")
        out.append(" " + c("muted", "ROLES"))
        for name, state, note in self.roles[-6:]:
            mark = {"run": c(name, SPIN[self.tick % len(SPIN)]), "done": c("green", "✓"), "ko": c("red", "✗")}[state]
            out.append(f" {mark} " + pad(c(name, name, state == "run"), 11)
                       + c("muted", note))
        out.append("")
        out.append(" " + c("muted", "CHECKS BY THE LEAD"))
        for ok, label, value in self.checks[-5:]:
            out.append(" " + (c("green", "✓") if ok else c("red", "✗")) + " " + pad(c("fg", label), 15) + c("muted", value))
        out.append("")
        out.append(" " + c("muted", "JOURNAL"))
        for line in self.journal[-4:]:
            out.append(" " + c("faint", "· ") + c("muted", line))
        return out

    def screen(self) -> str:
        body = ROWS - 4
        chat = list(self.chat)
        if self.working:
            chat += ["", c("claude", SPIN[self.tick % len(SPIN)] + " ") + c("claude", self.working)
                     + c("muted", "  (esc to interrupt)")]
        chat = chat[-(body - 1):]
        chat = [""] + chat + [""] * (body - 1 - len(chat))
        panel = self.panel()
        panel = panel + [""] * (ROWS - len(panel))
        lines = []
        sep = c("line", "│")
        for i in range(body):
            lines.append(pad(" " + chat[i], LEFT) + sep + pad(panel[i], RIGHT))
        cursor = c("fg", "▌") if self.tick % 6 < 4 else " "
        box = [c("line", "╭" + "─" * (LEFT - 3) + "╮"),
               c("line", "│") + pad(" " + c("fg", "> ") + c("fg", self.prompt) + cursor, LEFT - 3) + c("line", "│"),
               c("line", "╰" + "─" * (LEFT - 3) + "╯"),
               "  " + c("muted", "⏵⏵ auto mode on · quorum")]
        for i, line in enumerate(box):
            lines.append(pad(" " + line, LEFT) + sep + pad(panel[body + i], RIGHT))
        return "\x1b[H" + "\r\n".join(lines)

    def emit(self, delay: float) -> None:
        self.t += delay
        self.tick += 1
        self.events.append([round(self.t, 3), "o", self.screen()])

    # ── story verbs ──────────────────────────────────────────────────────────
    def wait(self, seconds: float, step: float = 0.12) -> None:
        n = max(1, round(seconds / step))
        for _ in range(n):
            self.emit(step)

    def type(self, text: str) -> None:
        for i in range(len(text)):
            self.prompt = text[: i + 1]
            self.emit(0.055)
        self.emit(0.35)

    def send(self) -> None:
        self.chat += ["", c("muted", "> ") + c("fg", self.prompt)]
        self.prompt = ""
        self.emit(0.2)

    def say(self, *lines: str) -> None:
        self.chat.append("")
        first, *rest = lines
        self.chat.append(c("fg", "⏺ ") + first)
        self.chat += ["  " + c("muted", "⎿ ") + line for line in rest]

    def role(self, name: str, state: str, note: str) -> None:
        for r in self.roles:
            if r[0] == name:
                r[1], r[2] = state, note
                return
        self.roles.append([name, state, note])


def story() -> Demo:
    d = Demo()
    d.emit(0.0)
    d.wait(0.6)
    d.type("/quorum DEMO-5")
    d.send()

    # Frame
    d.phase = 0
    d.journal.append("frame: real state, frozen base")
    d.say(c("fg", "Framing ", True) + c("purple", "DEMO-5", True) + c("fg", " · Export a reading list as Markdown"),
          "base " + c("fg", "main @ 4f2c1a9") + ", frozen · branch feat/5-markdown-export")
    d.wait(1.2)

    # Refine
    d.phase = 1
    d.role("analyst", "run", "refining")
    d.working = "analyst · reading the ticket, the code and the guides"
    d.wait(2.2)
    d.working = None
    d.role("analyst", "done", "4 criteria · 2m 10s")
    d.journal.append("analyst: 4 criteria, nothing left open")
    d.say(c("amber", "Checkpoint 1", True) + c("fg", " · the criteria, numbered"),
          c("fg", "C1 ") + "GET /lists/:id/export.md returns the list",
          c("fg", "C2 ") + "items keep their order and their notes",
          c("fg", "C3 ") + "a private list answers 404 to a stranger",
          c("fg", "C4 ") + "an Export button on the list page")
    d.waiting = "checkpoint 1: your go on C1-C4"
    d.wait(1.6)
    d.type("go")
    d.send()
    d.waiting = None
    d.journal.append("you: go on the criteria")

    # Build
    d.phase = 2
    d.role("tester", "run", "red first")
    d.working = "tester · writing the tests from C1-C4"
    d.wait(1.4)
    d.role("tester", "done", "7 tests, all red")
    d.checks.append((True, "red first", "7 failed, as expected"))
    d.say(c("tester", "tester ", True) + c("muted", "says: 7 tests, red"), "lead re-runs: " + c("green", "7 failed ✓") + " as expected")
    d.role("backend", "run", "C1-C3")
    d.role("frontend", "run", "C4")
    d.working = "backend · frontend · until the tests pass"
    d.wait(2.0)
    d.working = None
    d.role("backend", "done", "C1-C3 · 4m 02s")
    d.role("frontend", "done", "C4 · 3m 15s")
    d.checks.append((True, "unit + api", "7/7"))
    d.checks.append((True, "types · lint", "clean"))
    d.journal.append("lead: re-ran tests, types, lint")
    d.say(c("backend", "backend", True) + c("muted", ", ") + c("frontend", "frontend ", True) + c("muted", "say: tests pass"),
          "lead re-runs: " + c("green", "7/7 ✓") + " · types " + c("green", "✓") + " · lint " + c("green", "✓"))
    d.wait(1.0)

    # Review
    d.phase = 3
    d.role("reviewer", "run", "loop 1")
    d.working = "reviewer · the diff, without the developer's context"
    d.wait(1.5)
    d.working = None
    d.role("reviewer", "ko", "loop 1 · 1 remark")
    d.checks.append((False, "review loop 1", "C3 untested on a token"))
    d.say(c("reviewer", "reviewer ", True) + c("fg", "· loop 1"),
          c("red", "✗ ") + "C3: a shared token on a private list is not tested", "back to tester and backend")
    d.wait(1.2)
    d.role("reviewer", "run", "loop 2")
    d.working = "tester · backend · reviewer, on the delta"
    d.wait(1.5)
    d.working = None
    d.role("reviewer", "done", "loop 2 · approved")
    d.checks.append((True, "review loop 2", "approved, 8/8"))
    d.journal.append("reviewer: approved at loop 2")
    d.say(c("reviewer", "reviewer ", True) + c("fg", "· loop 2"), c("green", "✓ ") + "approved · lead re-runs: " + c("green", "8/8 ✓"))
    d.wait(0.8)

    # Ship
    d.phase = 4
    d.role("shipper", "done", "3 commits · MR draft")
    d.say(c("amber", "Checkpoint 2", True) + c("fg", " · the delivery"),
          c("fg", "3 commits ") + "export · Export button · test of C3",
          c("fg", "MR draft ") + "Export a reading list as Markdown · closes #5",
          c("fg", "left out ") + "PDF export, noted as a follow-up")
    d.waiting = "checkpoint 2: commits, push, MR"
    d.wait(1.8)
    d.type("go")
    d.send()
    d.waiting = None
    d.working = "pushing · opening the merge request · following the pipeline"
    d.wait(1.4)
    d.working = None
    d.shipped = True
    d.checks.append((True, "pipeline", "green"))
    d.journal.append("ship: MR !42 opened, pipeline green")
    d.say(c("green", "Shipped ", True) + c("fg", "· MR !42 opened, pipeline ") + c("green", "✓ green"),
          "every step re-run by the lead · journal in the archive")
    d.wait(3.5)
    return d


def main(argv: list[str]) -> int:
    demo = story()
    cast = HERE / "demo.cast"
    header = {"version": 2, "width": COLS, "height": ROWS, "env": {"TERM": "xterm-256color"}}
    with open(cast, "w") as handle:
        handle.write(json.dumps(header) + "\n")
        handle.write(json.dumps([0, "o", "\x1b[2J\x1b[?25l"]) + "\n")
        for event in demo.events:
            handle.write(json.dumps(event, ensure_ascii=False) + "\n")
    print(f"{cast.name}: {len(demo.events)} frames, {demo.t:.1f} s")
    if "--gif" in argv:
        if not (shutil.which("agg") and shutil.which("gifsicle")):
            print("needs agg and gifsicle")
            return 1
        raw = HERE / "demo-raw.gif"
        subprocess.run(["agg", "--font-size", "14", "--line-height", "1.3", "--theme", THEME, "--fps-cap", "15",
                        "--last-frame-duration", "4", str(cast), str(raw)], check=True)
        subprocess.run(["gifsicle", "-O3", "--lossy=40", "--colors", "128", str(raw), "-o", str(HERE / "demo.gif")], check=True)
        raw.unlink()
        print(f"demo.gif: {(HERE / 'demo.gif').stat().st_size // 1024} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
