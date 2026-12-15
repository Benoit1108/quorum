#!/usr/bin/env python3
"""Write docs/assets/flow-{dark,light}.svg, the "How it works" diagram of the README.

  python3 docs/assets/flow.py

Two rows sized for GitHub's README column (960 wide, readable once scaled down): refinement, then
delivery. Colours say who acts: the lead (blue), the roles (purple), you (amber). The ↺ badge marks a
step whose claims the lead re-runs. The arrows flow slowly; reduced motion stops them.
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from banner import THEMES  # noqa: E402

W, H = 960, 440
SANS = "ui-sans-serif,-apple-system,'Segoe UI','Helvetica Neue',Arial,sans-serif"
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"

# x, y, w, h, kind, title, lines, re-run badge
CARD_H = 100
CARDS = [
    (150, 50, 186, CARD_H, "lead", "Frame", ["real state of the code", "frozen base, scope"], False),
    (366, 50, 186, CARD_H, "role", "Refine", ["analyst: questions,", "numbered criteria"], True),
    (582, 50, 186, CARD_H, "you", "Your go", ["checkpoint 1:", "the criteria"], False),
    (24, 240, 206, 112, "role", "Build", ["tester first: red tests", "backend · frontend", "ux · a11y · security"], True),
    (258, 240, 170, 112, "role", "Review", ["reviewer without", "the dev's context,", "2 loops at most"], True),
    (456, 240, 170, 112, "you", "Your go", ["checkpoint 2:", "commits, MR draft"], False),
    (654, 240, 170, 112, "lead", "Ship", ["commits, push,", "merge request,", "pipeline followed"], True),
]
KIND = {"lead": ("blue", "LEAD"), "role": ("purple", "ROLES"), "you": ("amber", "YOU")}


def esc(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def svg(theme: str) -> str:
    t = THEMES[theme]
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" '
         'aria-label="How quorum works: frame, refine by the analyst, your go on the criteria, build with tester '
         'first, review, your go on the delivery, ship, merge request; human review comes back as rework. '
         'The lead re-runs the claims of every role.">',
         "<style>",
         f"text{{font-family:{SANS}}}.mono{{font-family:{MONO}}}",
         f".title{{font-size:19px;font-weight:700;fill:{t['fg']}}}",
         f".sub{{font-size:13.5px;fill:{t['muted']}}}",
         ".kind{font-size:11px;font-weight:700;letter-spacing:1.4px}",
         f".pill{{font-size:14px;font-weight:600;fill:{t['fg']}}}",
         f".note{{font-size:13.5px;fill:{t['muted']}}}",
         "@keyframes flow{to{stroke-dashoffset:-24}}",
         f".arrow{{fill:none;stroke:{t['muted']};stroke-width:2;stroke-dasharray:6 6;animation:flow 1.6s linear infinite}}",
         f".rework{{fill:none;stroke:{t['green']};stroke-width:2;stroke-dasharray:3 6;animation:flow 2.4s linear infinite}}",
         "@media (prefers-reduced-motion:reduce){.arrow,.rework{animation:none}}",
         "</style>",
         "<defs>",
         f'<marker id="head" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
         f'<path d="M0 0 L10 5 L0 10 z" fill="{t["muted"]}"/></marker>',
         f'<marker id="headg" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
         f'<path d="M0 0 L10 5 L0 10 z" fill="{t["green"]}"/></marker>',
         "</defs>",
         f'<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="16" fill="{t["bg"]}" stroke="{t["line"]}"/>']

    def arrow(d: str, cls: str = "arrow", head: str = "head") -> None:
        o.append(f'<path class="{cls}" d="{d}" marker-end="url(#{head})"/>')

    # Row labels
    o.append(f'<text class="kind" x="24" y="32" fill="{t["muted"]}">1 · REFINE THE TICKET</text>')
    o.append(f'<text class="kind" x="24" y="226" fill="{t["muted"]}">2 · DELIVER IT</text>')

    # Ticket pill
    o.append(f'<rect x="24" y="80" width="98" height="40" rx="20" fill="{t["panel"]}" stroke="{t["line"]}" stroke-width="1.5"/>')
    o.append(f'<text class="pill mono" x="73" y="105" text-anchor="middle">ticket</text>')
    arrow("M124 100 H146")

    for x, y, w, h, kind, title, lines, rerun in CARDS:
        colour = t[KIND[kind][0]]
        o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="{t["panel"]}" stroke="{t["line"]}" stroke-width="1.5"/>')
        o.append(f'<rect x="{x + 1}" y="{y + 1}" width="5" height="{h - 2}" rx="2.5" fill="{colour}"/>')
        o.append(f'<text class="kind" x="{x + 18}" y="{y + 22}" fill="{colour}">{KIND[kind][1]}</text>')
        o.append(f'<text class="title" x="{x + 18}" y="{y + 45}">{esc(title)}</text>')
        for i, line in enumerate(lines):
            o.append(f'<text class="sub" x="{x + 18}" y="{y + 66 + i * 17}">{esc(line)}</text>')
        if rerun:
            bx, by = x + w - 20, y + 20
            o.append(f'<circle cx="{bx}" cy="{by}" r="11" fill="{t["bg"]}" stroke="{t["green"]}" stroke-width="1.5"/>')
            o.append(f'<text x="{bx}" y="{by + 5}" text-anchor="middle" font-size="14" font-weight="700" fill="{t["green"]}">↺</text>')

    # Row 1 arrows
    arrow("M338 100 H362")
    arrow("M554 100 H578")
    # Row 1 → row 2: down from the first go, back to the start of Build
    arrow("M675 152 V186 Q675 196 665 196 H206 Q196 196 196 206 V236")
    # Row 2 arrows
    arrow("M232 296 H254")
    arrow("M430 296 H452")
    arrow("M628 296 H650")
    arrow("M826 296 H846")

    # Merge request pill
    o.append(f'<rect x="850" y="276" width="88" height="40" rx="20" fill="{t["green"]}"/>')
    o.append(f'<text x="894" y="301" text-anchor="middle" font-size="14" font-weight="700" fill="{t["bg"]}" class="mono">MR</text>')

    # Rework loop: human review on the MR comes back through Ship
    arrow("M894 318 V382 Q894 392 884 392 H749 Q739 392 739 382 V356", cls="rework", head="headg")
    o.append(f'<text class="note" x="884" y="420" text-anchor="end"><tspan fill="{t["green"]}" font-weight="700">rework</tspan>'
             f'  human review threads → fixups and draft answers</text>')

    # Legend
    lx, ly = 800, 72
    o.append(f'<circle cx="{lx + 11}" cy="{ly + 11}" r="11" fill="{t["bg"]}" stroke="{t["green"]}" stroke-width="1.5"/>')
    o.append(f'<text x="{lx + 11}" y="{ly + 16}" text-anchor="middle" font-size="14" font-weight="700" fill="{t["green"]}">↺</text>')
    o.append(f'<text class="note" x="{lx + 30}" y="{ly + 9}">the lead re-runs</text>')
    o.append(f'<text class="note" x="{lx + 30}" y="{ly + 27}">what the step claims</text>')
    o.append(f'<text class="note" x="{lx + 30}" y="{ly + 45}">before the next one</text>')

    o.append("</svg>")
    return "\n".join(o) + "\n"


def main() -> None:
    for theme in THEMES:
        (HERE / f"flow-{theme}.svg").write_text(svg(theme))


if __name__ == "__main__":
    main()
