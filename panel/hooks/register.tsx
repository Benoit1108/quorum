import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

import type { Event, Sections } from '../types'

// Pane beside the chat for the quorum ticket of this session. It only reads:
//   ~/.local/share/quorum/sessions/<session_id>  → the subject directory (written by hooks/session.py)
//   <subject directory>/journal.jsonl              → the journal (archive.py and the role hooks)
// It opens by itself once per ticket; /quorum-panel opens it by hand. Colors are theme keys, so the
// pane follows each person's theme.

const PANE = 'quorum-panel'
const TITLE = 'Ticket'
const PERIOD_MS = 2000
const COLUMNS = 46

const snapshot = atom({ plugin: 'quorum-panel', key: 'snapshot' } as const,
  { dir: null, key: null, events: [], at: 0 }, { shape: 'snapshot-1' })
const sections = atom({ plugin: 'quorum-panel', key: 'sections' } as const,
  { roles: true, checks: true, journal: true }, { shape: 'sections-1' })
const unfolded = atom({ plugin: 'quorum-panel', key: 'unfolded' } as const, null, { shape: 'unfolded-1' })
const autoOpened = atom({ plugin: 'quorum-panel', key: 'autoOpened' } as const, null, { shape: 'auto-1' })

const C = { text: 'text', dim: 'subtle', faint: 'inactive', running: 'suggestion', done: 'success', waiting: 'warning', blocked: 'error', lead: 'claude' } as const

/** Journal phases and their short labels (8 characters at most). */
export const PHASES: [string, string][] = [
  ['frame', 'Frame'], ['refine', 'Refine'], ['dev', 'Build'], ['review', 'Review'], ['ship', 'Ship'], ['rework', 'Rework'],
]

export function parse(text: string): Event[] {
  const out: Event[] = []
  for (const line of text.split('\n')) {
    if (!line.trim()) continue
    try { out.push(JSON.parse(line) as Event) } catch { /* a line being written */ }
  }
  return out.slice(-300)
}

export type Role = { id: string; name: string; running: boolean; start: number; duration: number | null; note: string; model: string; runs: number }
export type View = { phase: number; closed: boolean; waiting: Event | null; roles: Role[]; checks: Event[]; recent: Event[]; start: number }

const secs = (e: Event) => Date.parse(e.ts) / 1000

export function analyse(ev: Event[]): View {
  const last = [...ev].reverse().find(e => PHASES.some(([p]) => p === e.phase))
  const phase = last ? PHASES.findIndex(([p]) => p === last.phase) : -1
  const iWait = ev.findLastIndex(e => e.state === 'waiting' || e.state === 'blocked')
  const resumed = iWait >= 0 && ev.slice(iWait + 1).some(e => !e.auto)
  const waiting = iWait >= 0 && !resumed ? ev[iWait] ?? null : null

  const byId = new Map<string, Role>()
  for (const e of ev) {
    if (!e.agent_id) continue
    if (e.state === 'start') {
      byId.set(e.agent_id, { id: e.agent_id, name: e.who, running: true, start: secs(e), duration: null, note: '', model: e.model ?? '', runs: 1 })
    } else if (e.state === 'done') {
      const r = byId.get(e.agent_id) ?? { id: e.agent_id, name: e.who, running: false, start: secs(e), duration: null, note: '', model: '', runs: 1 }
      byId.set(e.agent_id, { ...r, running: false, duration: e.duration_s ?? null, note: e.note ?? '' })
    }
  }
  const byName = new Map<string, Role>()
  for (const r of byId.values()) {
    const prev = byName.get(r.name)
    byName.set(r.name, prev ? { ...r, runs: prev.runs + 1 } : r)
  }
  const roles = [...byName.values()].sort((a, b) => (a.running === b.running ? a.start - b.start : a.running ? -1 : 1))
  const checks = ev.filter(e => e.state === 'check').slice(-6)
  const closed = ev.at(-1)?.state === 'done' && ev.at(-1)?.note === 'ticket closed'
  return { phase, closed, waiting, roles, checks, recent: ev.slice(-4), start: ev[0] ? secs(ev[0]) : 0 }
}

/** A check note `types: 0 errors` reads label / value. */
export function card(note: string): [string, string] {
  const i = note.indexOf(': ')
  return i > 0 ? [note.slice(0, i), note.slice(i + 2)] : ['check', note]
}

export const span = (s: number) =>
  s < 60 ? `${Math.max(0, Math.round(s))} s` : s < 3600 ? `${Math.round(s / 60)} min` : `${Math.floor(s / 3600)} h ${String(Math.round((s % 3600) / 60)).padStart(2, '0')}`
const clock = (e: Event) => e.ts.slice(11, 16)
const cut = (s: string, n: number) => (n <= 0 ? '' : s.length > n ? s.slice(0, Math.max(0, n - 1)) + '…' : s)
const gap = (n: number, ...parts: string[]) => ' '.repeat(Math.max(1, n - parts.reduce((s, p) => s + p.length, 0)))

async function refresh($: EngineInterface) {
  const home = (await $.env.get('HOME')) ?? ''
  const sid: string = await $.session.id()
  let dir: string | null = null
  try { dir = (await $.fs.read(`${home}/.local/share/quorum/sessions/${sid}`)).trim() || null } catch { dir = null }
  let events: Event[] = []
  if (dir) {
    try { events = parse(await $.fs.read(`${dir}/journal.jsonl`)) } catch { events = [] }
  }
  const key = dir ? dir.split('/').at(-1) ?? null : null
  const before = await read($, snapshot)
  const same = before.dir === dir && before.events.length === events.length && before.events.at(-1)?.ts === events.at(-1)?.ts
  const ticking = dir && analyse(events).roles.some(r => r.running)
  if (!same || ticking) await update($, snapshot, () => ({ dir, key, events, at: Date.now() }))

  // Opens by itself once per ticket: closed by you, it stays closed.
  if (key && (await read($, autoOpened)) !== key) {
    const r = await $.ui.open({ id: PANE, title: TITLE, columns: COLUMNS })
    if (r.isPlaced) await update($, autoOpened, () => key)
  }
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    await $.command.register({ name: 'quorum-panel', description: 'Open the pane of the quorum ticket in progress' })
    $.clock.every(PERIOD_MS, () => { void refresh($).catch(() => undefined) })
    void refresh($).catch(() => undefined)
    return next(e)
  })

  on('command.run', { command: 'quorum-panel' }, async $ => {
    await refresh($).catch(() => undefined)
    const r = await $.ui.open({ id: PANE, title: TITLE, columns: COLUMNS, focus: true })
    const { key } = await read($, snapshot)
    if (!r.isPlaced) return { text: 'The pane waits for a wider window.' }
    return { text: key ? `Pane of ${key} open.` : 'Pane open. No ticket is attached to this session yet.' }
  })

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    const { Box, Text, Button } = $.ui.resolve(e)
    const { key, events, at } = await read($, snapshot)
    const s = await read($, sections)
    const open = await read($, unfolded)
    const width = e.props.bodyColumns ?? COLUMNS
    const frame = { width, paddingLeft: 2, paddingRight: 2, paddingTop: 1 } as const
    const W = Math.max(30, width - 4)
    const nowS = (at || Date.now()) / 1000

    const section = (k: keyof Sections, label: string, hint = '') => {
      const left = `${s[k] ? '▾' : '▸'} ${label.toUpperCase()}`
      return (
        <Button key={`section-${k}`} plain onPress={() => { void update($, sections, x => ({ ...x, [k]: !x[k] })) }}>
          <Text color={C.dim} bold>{left}</Text>
          <Text color={C.faint}>{gap(W, left, hint)}{hint}</Text>
        </Button>
      )
    }

    if (!key) {
      return (
        <Box flexDirection="column" gap={1} {...frame}>
          <Text color={C.dim} bold>TICKET</Text>
          <Text color={C.text}>No ticket in progress in this session.</Text>
          <Text color={C.dim}>Start one with /quorum and this pane follows its phase, roles, checks and journal.</Text>
        </Box>
      )
    }

    const v = analyse(events)
    const status = v.closed ? 'done' : v.waiting ? (v.waiting.state === 'blocked' ? 'blocked' : 'waiting') : 'running'
    const color = C[status]
    const phaseName = v.closed ? 'Shipped' : v.phase >= 0 ? PHASES[v.phase]?.[1] ?? '' : 'Starting'
    const rank = v.phase >= 0 && !v.closed ? `  ${v.phase + 1}/${PHASES.length}` : ''
    const elapsed = v.start ? span(nowS - v.start) : ''
    const filled = v.closed ? W : v.phase < 0 ? 0 : Math.round((W * (v.phase + 0.5)) / PHASES.length)
    const running = v.roles.filter(r => r.running).length

    return (
      <Box flexDirection="column" gap={1} {...frame}>
        <Box flexDirection="column">
          <Text>
            <Text color={C.text} bold>{key}  </Text>
            <Text color={color} bold>{phaseName}</Text>
            <Text color={C.dim}>{rank}{gap(W, key, '  ', phaseName, rank, elapsed)}{elapsed}</Text>
          </Text>
          <Text>
            <Text color={color}>{'━'.repeat(filled)}</Text>
            <Text color={C.faint}>{'╌'.repeat(W - filled)}</Text>
          </Text>
        </Box>

        {v.waiting && (
          <Box flexDirection="column">
            <Text color={v.waiting.state === 'waiting' ? C.waiting : C.blocked} bold>{v.waiting.state === 'waiting' ? 'YOUR TURN' : 'BLOCKED'}</Text>
            <Text color={C.text}>{cut(v.waiting.note, W * 3)}</Text>
          </Box>
        )}

        <Box flexDirection="column">
          {section('roles', running ? `Roles · ${running} running` : 'Roles', 'model · time')}
          {s.roles && v.roles.length === 0 && <Text color={C.dim}>No role started yet.</Text>}
          {s.roles && v.roles.map(r => {
            const t = r.running ? span(nowS - r.start) : r.duration != null ? span(r.duration) : ''
            const right = [r.model, t].filter(Boolean).join(' · ')
            const name = `${r.name}${r.runs > 1 ? ` ×${r.runs}` : ''}`
            const nameWidth = Math.max(10, name.length)
            const room = W - 2 - nameWidth - 1 - right.length - 1
            const summary = r.running ? 'running…' : r.note || 'no summary'
            return (
              <Box flexDirection="column">
                <Button key={`role-${r.name}`} plain onPress={() => { void update($, unfolded, x => (x === r.name ? null : r.name)) }}>
                  <Text color={r.running ? C.running : C.done}>{r.running ? '● ' : '✓ '}</Text>
                  <Text color={r.running ? C.running : C.text} bold={r.running}>{name.padEnd(nameWidth)} </Text>
                  <Text color={r.running ? C.running : C.dim}>{cut(summary, room).padEnd(Math.max(0, room))} </Text>
                  <Text color={C.dim}>{right}</Text>
                </Button>
                {open === r.name && r.note && <Box paddingLeft={2}><Text color={C.text}>{r.note}</Text></Box>}
              </Box>
            )
          })}
        </Box>

        <Box flexDirection="column">
          {section('checks', "Lead's checks", 're-run, not declared')}
          {s.checks && v.checks.length === 0 && <Text color={C.dim}>No check yet.</Text>}
          {s.checks && v.checks.map(c => {
            const [label, value] = card(c.note)
            const ok = c.ok !== false
            const shown = cut(value, Math.max(8, W - 4 - Math.min(label.length, 18)))
            const name = cut(label, W - 3 - shown.length)
            return (
              <Text>
                <Text color={ok ? C.done : C.blocked}>{ok ? '✓ ' : '✗ '}</Text>
                <Text color={C.dim}>{name}</Text>
                <Text color={ok ? C.done : C.blocked} bold>{gap(W, '✓ ', name, shown)}{shown}</Text>
              </Text>
            )
          })}
        </Box>

        <Box flexDirection="column">
          {section('journal', 'Journal')}
          {s.journal && v.recent.map(r => {
            const you = r.who === 'you'
            const tone = r.who === 'lead' ? C.lead : you ? C.text : C.dim
            const label = `${r.who} ${r.state}`
            return (
              <Text>
                <Text color={C.faint}>{clock(r)} </Text>
                <Text color={tone} bold={you}>{label}</Text>
                <Text color={C.dim}>{r.note ? cut(` · ${r.note}`, W - 6 - label.length) : ''}</Text>
              </Text>
            )
          })}
        </Box>
      </Box>
    )
  })
}
