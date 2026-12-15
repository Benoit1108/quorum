#!/usr/bin/env python3
"""Write docs/assets/banner-{dark,light}.svg, the animated banner of the README.

  python3 docs/assets/banner.py

The phases light up one after the other along the line, the two checkpoints in the colour of "you",
and the logo's centre ticks once the ticket ships: nothing passes on one agent's word. Pure SVG and
CSS (GitHub shows a README image as <img>: no script, no web font). Reduced motion shows the end state.
"""
from __future__ import annotations

from pathlib import Path

HERE = Path(__file__).resolve().parent
W, H = 1280, 320
CYCLE = 10  # seconds

THEMES = {
    "dark": {"bg": "#22272e", "panel": "#2d333b", "fg": "#cdd9e5", "muted": "#768390", "line": "#444c56",
             "blue": "#539bf5", "purple": "#b083f0", "amber": "#daaa3f", "cyan": "#39c5cf",
             "pink": "#e275ad", "green": "#57ab5a", "glow": "0.16"},
    "light": {"bg": "#ffffff", "panel": "#f6f8fa", "fg": "#1f2328", "muted": "#59636e", "line": "#d1d9e0",
              "blue": "#0969da", "purple": "#8250df", "amber": "#9a6700", "cyan": "#1b7c83",
              "pink": "#bf3989", "green": "#1a7f37", "glow": "0.10"},
}

# label, colour key, glyph inside the node
NODES = [("frame", "blue", ""), ("refine", "purple", ""), ("you", "amber", "✋"), ("build", "cyan", ""),
         ("review", "pink", ""), ("you", "amber", "✋"), ("ship", "green", "✓")]
X0, X1, Y = 248, 1180, 250


def pct(seconds: float) -> str:
    return f"{100 * seconds / CYCLE:.1f}%"


def node_css(i: int) -> str:
    on = 0.9 + i * 0.95
    return (f"@keyframes n{i}{{0%,{pct(on - 0.01)}{{opacity:.28}}{pct(on + 0.25)},92%{{opacity:1}}97%,100%{{opacity:.28}}}}"
            f"@keyframes r{i}{{0%,{pct(on)}{{r:0;opacity:.0}}{pct(on + 0.05)}{{r:16;opacity:.55}}{pct(on + 0.7)},100%{{r:30;opacity:0}}}}"
            f".n{i}{{animation:n{i} {CYCLE}s ease-out infinite}}.r{i}{{animation:r{i} {CYCLE}s ease-out infinite}}")


def svg(theme: str) -> str:
    t = THEMES[theme]
    step = (X1 - X0) / (len(NODES) - 1)
    length = X1 - X0
    last = 0.9 + (len(NODES) - 1) * 0.95
    css = [
        f"text{{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}}",
        f".word{{font-family:ui-sans-serif,-apple-system,'Segoe UI','Helvetica Neue',Arial,sans-serif;"
        f"font-weight:700;font-size:76px;letter-spacing:-2px;fill:{t['fg']}}}",
        f".tag{{font-family:ui-sans-serif,-apple-system,'Segoe UI','Helvetica Neue',Arial,sans-serif;"
        f"font-size:23px;fill:{t['muted']}}}",
        f".lbl{{font-size:15px;fill:{t['muted']};text-anchor:middle}}",
        f"@keyframes line{{0%,{pct(0.9)}{{stroke-dashoffset:{length}}}{pct(last)},92%{{stroke-dashoffset:0}}97%,100%{{stroke-dashoffset:{length}}}}}",
        f".progress{{stroke-dasharray:{length};animation:line {CYCLE}s linear infinite}}",
        f"@keyframes tick{{0%,{pct(last + 0.1)}{{stroke-dashoffset:40;opacity:0}}{pct(last + 0.6)},92%{{stroke-dashoffset:0;opacity:1}}97%,100%{{opacity:0}}}}",
        f".tick{{stroke-dasharray:40;animation:tick {CYCLE}s ease-out infinite}}",
        f"@keyframes dot{{0%,100%{{opacity:.35}}50%{{opacity:1}}}}",
        *[f".d{k}{{animation:dot 2.4s ease-in-out {k * 0.4:.1f}s infinite}}" for k in range(6)],
        *[node_css(i) for i in range(len(NODES))],
        "@media (prefers-reduced-motion:reduce){*{animation:none!important}"
        ".progress{stroke-dashoffset:0}.tick{stroke-dashoffset:0;opacity:1}"
        + "".join(f".n{i}{{opacity:1}}" for i in range(len(NODES))) + "}",
    ]
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" '
           f'aria-label="quorum: frame, refine, your go, build, review, your go, ship">',
           f"<style>{''.join(css)}</style>",
           "<defs>",
           f'<radialGradient id="glow" cx="0.14" cy="0.42" r="0.5"><stop offset="0" stop-color="{t["purple"]}" '
           f'stop-opacity="{t["glow"]}"/><stop offset="1" stop-color="{t["purple"]}" stop-opacity="0"/></radialGradient>',
           f'<linearGradient id="flow" gradientUnits="userSpaceOnUse" x1="{X0}" y1="0" x2="{X1}" y2="0"><stop offset="0" stop-color="{t["blue"]}"/>'
           f'<stop offset=".35" stop-color="{t["purple"]}"/><stop offset=".65" stop-color="{t["pink"]}"/>'
           f'<stop offset="1" stop-color="{t["green"]}"/></linearGradient>',
           "</defs>",
           f'<rect width="{W}" height="{H}" rx="18" fill="{t["bg"]}"/>',
           f'<rect width="{W}" height="{H}" rx="18" fill="url(#glow)"/>',
           f'<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="18" fill="none" stroke="{t["line"]}"/>']

    # Logo: six members around a centre that ticks when the ticket ships.
    cx, cy, ring = 140, 132, 54
    colours = ["blue", "purple", "cyan", "pink", "amber", "green"]
    import math
    out.append(f'<circle cx="{cx}" cy="{cy}" r="{ring}" fill="none" stroke="{t["line"]}" stroke-width="2" stroke-dasharray="3 7"/>')
    for k, c in enumerate(colours):
        a = -math.pi / 2 + k * math.pi / 3
        out.append(f'<circle class="d{k}" cx="{cx + ring * math.cos(a):.1f}" cy="{cy + ring * math.sin(a):.1f}" r="9" fill="{t[c]}"/>')
    out.append(f'<circle cx="{cx}" cy="{cy}" r="25" fill="{t["panel"]}" stroke="{t["line"]}" stroke-width="2"/>')
    out.append(f'<path class="tick" d="M{cx - 11} {cy + 1} l8 8 l15 -17" fill="none" stroke="{t["green"]}" '
               f'stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>')

    out.append(f'<text class="word" x="{X0 - 6}" y="150">quorum</text>')
    out.append(f'<text class="tag" x="{X0 - 2}" y="190">A Claude Code team that checks every claim before the next step.</text>')

    out.append(f'<line x1="{X0}" y1="{Y}" x2="{X1}" y2="{Y}" stroke="{t["line"]}" stroke-width="3" stroke-linecap="round"/>')
    out.append(f'<line class="progress" x1="{X0}" y1="{Y}" x2="{X1}" y2="{Y}" stroke="url(#flow)" stroke-width="3" stroke-linecap="round"/>')
    for i, (label, colour, glyph) in enumerate(NODES):
        x = X0 + i * step
        c = t[colour]
        out.append(f'<circle class="r{i}" cx="{x:.1f}" cy="{Y}" r="0" fill="none" stroke="{c}" stroke-width="2"/>')
        out.append(f'<g class="n{i}">')
        if glyph:
            out.append(f'<circle cx="{x:.1f}" cy="{Y}" r="15" fill="{t["bg"]}" stroke="{c}" stroke-width="3"/>')
            if glyph == "✓":
                out.append(f'<path d="M{x - 6:.1f} {Y} l4 4 l8 -9" fill="none" stroke="{c}" stroke-width="3" '
                           f'stroke-linecap="round" stroke-linejoin="round"/>')
            else:
                out.append(f'<text x="{x:.1f}" y="{Y + 5}" font-size="14" text-anchor="middle">{glyph}</text>')
        else:
            out.append(f'<circle cx="{x:.1f}" cy="{Y}" r="9" fill="{c}"/>')
        out.append(f'<text class="lbl" x="{x:.1f}" y="{Y + 42}" style="fill:{c}">{label}</text>')
        out.append("</g>")
    out.append("</svg>")
    return "\n".join(out) + "\n"


def main() -> None:
    for theme in THEMES:
        (HERE / f"banner-{theme}.svg").write_text(svg(theme))


if __name__ == "__main__":
    main()
