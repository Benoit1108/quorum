# README assets

| File | Made by |
| --- | --- |
| `banner-dark.svg`, `banner-light.svg` | `python3 docs/assets/banner.py` (pure SVG and CSS; reduced motion shows the end state) |
| `demo.gif` | `docs/assets/demo.tape`, recorded with [VHS](https://github.com/charmbracelet/vhs), then sped up |

## Recording the demo

VHS needs `ttyd` and `ffmpeg`. The tape runs a real session on the demo project: it spends tokens
and takes a few minutes. The terminal is wide enough (≥ 144 columns) for the panel to open by itself.

```sh
vhs docs/assets/demo.tape
# keep the first seconds at normal speed, the waits at x8, then a 12 fps palette GIF under 8 MB
ffmpeg -i docs/assets/demo-raw.mp4 -filter_complex \
  "[0]trim=0:12,setpts=PTS-STARTPTS[a];[0]trim=12,setpts=(PTS-STARTPTS)/8[b];[a][b]concat=n=2:v=1,fps=12,scale=1280:-1:flags=lanczos,split[x][y];[x]palettegen=max_colors=128[p];[y][p]paletteuse=dither=bayer" \
  docs/assets/demo.gif
```

Then uncomment the `DEMO` line at the top of the README. Never record a real project: the demo
project only.
