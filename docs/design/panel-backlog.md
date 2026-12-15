# Panel rendering: backlog

> From a UX review of the chat rows and the pane against the README demo, 2026-12-15, on 72b087f.
> Checked since: journal times are local (`archive.py` writes `astimezone()`), not an issue.
>
> **Done 2026-12-15**, every point below, with these choices:
> - 3: the review had the two greys the wrong way round, seen on a recording: `subtle` is the fainter one.
>   Text that informs is `inactive`; `subtle` only draws the bars' track.
> - Roles launched in one message ("2 background agents launched") keep the engine's look: no hook sees that group.
> - 5: a role is lost when the ticket closed, or Claude Code ended it or no longer holds it after 2 minutes
>   (`LOST_S`); unknown when the agent list cannot be read.
> - 6: roles on violet, cyan, blue, pink, magenta, indigo, teal, brown and slate, none on green, amber, red
>   or the lead's orange.
> - 19: `panel.spinner: false` gives a still dot; glyph width is left to the font.
> - Checkpoint content: `archive.py event … --item "<line>"`, repeatable, stored as `items`; the lead lists
>   the criteria at checkpoint 1 and the commits at checkpoint 2.
> - Ticket failure: `archive.py close <KEY> --abandoned "<why>"`; a blocked ticket was already `● blocked`.
> - Tokens next to `Shipped`: not journaled per ticket in the pane; the total duration is shown.

## Improve

**High**
1. **A finished role is always a green ✓ in the pane.** `Role` carries no verdict, so a review that
   asked for changes reads as a success, and `reviewer ×2` hides a failed first loop. Keep the
   verdict on `Role` and draw it with `verdict()`, as the chat does.
2. **`model · time` hint with no model in the rows**, and `↗` never explained. Fill the model from
   the `start` event or drop it from the hint; add `↗ open` to the hint.
3. **Faint text unreadable on dark themes** (`inactive`): section headers, hints, clocks, the model in
   the chat. Keep `inactive` for decoration (bar track); `subtle` for anything that informs.
4. **Times freeze while waiting**: `nowS` comes from the last snapshot. Use the clock at render while
   waiting; once closed, a fixed total.
5. **A role interrupted without a `done` spins forever.** To check: whether `SubagentStop` fires on an
   interrupt. Otherwise mark it lost once Claude Code no longer holds it.

**Medium**
6. **Role colours collide with meaning**: reviewer ≈ the lead's orange, shipper ≈ success green,
   ux ≈ your amber, backend ≈ a11y. Move roles off green, amber, red and orange.
7. **Checks take two lines each, values bold green**: one line `✓ label  value` as in the demo, bold
   only on ✗. The pane does not scroll: this is what overflows first.
8. **The same fact up to four times** (chat, band, pane block, journal). The journal keeps what the
   other sections do not show: your decisions, phase changes, closure.
9. **Journal wording is machine state** (`lead start`, `lead check`): phrase it as the demo does.
10. **Narrow pane**: name column shorter than `reviewer ×2`, hints wrapping under ~40 columns.
11. **`✋` in the band**, the only emoji: `▌ YOUR TURN` as in the pane.
12. **Key spelled `42` in the chat, `#42` in the pane**: one `shortKey` everywhere.
13. **`✓ you`**: ✓ means success elsewhere; `› you`.
14. **`failed` / `interrupted` in the chat is colour only**: prefix `✗`.
15. **Role notes cut at ~70 characters**, often before their figure: figures first, ctrl+o for all.
16. **Running row in three colours** (orange spinner, role name, blue summary): spinner in the role's
    colour, summary `subtle`.
17. **Epic and ticket views drift**: bar track `╌` against `─`, waiting `!` against `▌`.
18. **`● waiting` in the header** can mean waiting for a role: `● your turn`.

**Low**
19. Spinner glyphs of uneven width in some fonts; a `panel.spinner: false` option for less motion.
20. Role descriptions repeat the ticket key (`Refine #42`): strip it.
21. A folded section shows nothing: a count (`▸ LEAD'S CHECKS 5 ✓ 1 ✗`).
22. Epic rows without title or session: check their empty states.

## Add

- **High**: a failed or lost role state in the pane (see 5).
- **Medium**: the checkpoint's content in the chat row (C1-C4 listed, as the demo shows), from a
  multi-line note or a file the lead points to.
- **Medium**: a failed or aborted state for the ticket in the header.
- **Low**: a one-line hint that rows unfold on click.
- **Low**: total duration (and tokens, if journaled) next to `Shipped`.

## Recording

- Render with `agg --line-height 1.3`, as `demo.py` does: the default height packs the lines.
