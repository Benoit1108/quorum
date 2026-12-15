# README assets

| File | Made by |
| --- | --- |
| `banner-dark.svg`, `banner-light.svg` | `python3 docs/assets/banner.py`: pure SVG and CSS, reduced motion shows the end state |
| `demo.gif` | `python3 docs/assets/demo.py --gif`: a simulated session, every frame drawn by the script |

The demo is not a recording: `demo.py` draws each frame of a 25-second session (chat on the left,
panel on the right) into an asciicast, then [agg](https://github.com/asciinema/agg) renders it and
`gifsicle` compresses it. Same result on every run, no tokens spent. Change the story in `story()`.
It only ever shows the demo project's ticket.
