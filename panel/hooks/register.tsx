import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

import type { Child, Epic, Event, Sections } from '../types'

// Pane beside the chat for the quorum ticket of this session. It only reads:
//   ~/.local/share/quorum/sessions/<session_id>  → the subject directory (written by hooks/session.py)
//   <subject directory>/journal.jsonl              → the journal (archive.py and the role hooks)
// It opens by itself once per ticket; /quorum-panel opens it by hand, on the terminal's own background. Colors are theme keys, so the
// pane follows each person's theme. On an epic it lists the epic's tickets, read from their sibling
// subject directories, with what each ticket's background session waits for and how to open it.

const PANE = 'quorum-panel'
const TITLE = 'quorum'
const PERIOD_MS = 2000
/** The running role's spinner, as Claude Code's own: a frame every SPIN_MS, only while a role runs. */
const SPIN_MS = 160
export const SPIN = ['·', '✢', '✳', '✶', '✻', '✽', '✻', '✶', '✳', '✢']
let spinning = false
/** A role started this long ago that Claude Code no longer holds, with no end in the journal, is lost. */
const LOST_S = 120
const COLUMNS = 46

const snapshot = atom({ plugin: 'quorum-panel', key: 'snapshot' } as const,
  { dir: null, key: null, events: [], at: 0, epic: null }, { shape: 'snapshot-2' })
const sections = atom({ plugin: 'quorum-panel', key: 'sections' } as const,
  { roles: true, checks: true, journal: true }, { shape: 'sections-1' })
const unfolded = atom({ plugin: 'quorum-panel', key: 'unfolded' } as const, null, { shape: 'unfolded-1' })
const entry = atom({ plugin: 'quorum-panel', key: 'entry' } as const, null, { shape: 'entry-1' })
const autoOpened = atom({ plugin: 'quorum-panel', key: 'autoOpened' } as const, null, { shape: 'auto-1' })
const colors = atom({ plugin: 'quorum-panel', key: 'colors' } as const, {} as Record<string, string>, { shape: 'colors-1' })
const spinFrame = atom({ plugin: 'quorum-panel', key: 'frame' } as const, 0, { shape: 'frame-1' })
const motion = atom({ plugin: 'quorum-panel', key: 'motion' } as const, true, { shape: 'motion-1' })

// Of the two greys, `subtle` is the fainter one, on dark and light themes: decoration only (a bar's track).
// Anything that informs is `dim` (`inactive`) at least.
const C = { text: 'text', dim: 'inactive', faint: 'subtle', running: 'suggestion', done: 'success', waiting: 'warning', blocked: 'error', lead: 'claude' } as const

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

export type Role = { id: string; name: string; running: boolean; start: number; duration: number | null; note: string; model: string; runs: number; report: string; brief: string; verdict: string }
export type View = { phase: number; closed: boolean; abandoned: boolean; waiting: Event | null; roles: Role[]; checks: Event[]; recent: Event[]; start: number; end: number }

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
      byId.set(e.agent_id, { id: e.agent_id, name: e.who, running: true, start: secs(e), duration: null, note: '', model: e.model ?? '', runs: 1, report: '', brief: '', verdict: '' })
    } else if (e.state === 'done') {
      const r = byId.get(e.agent_id) ?? { id: e.agent_id, name: e.who, running: false, start: secs(e), duration: null, note: '', model: '', runs: 1, report: '', brief: '', verdict: '' }
      byId.set(e.agent_id, { ...r, running: false, duration: e.duration_s ?? null, note: e.note ?? '', report: e.report ?? '', brief: e.brief ?? '', verdict: e.verdict ?? '' })
    }
  }
  // A running role keeps its own row (two analysts in parallel are two rows); finished runs of a role fold into
  // one, which shows the latest run's verdict.
  const grouped = new Map<string, Role>()
  for (const r of byId.values()) {
    const k = r.running ? `running:${r.id}` : r.name
    const prev = grouped.get(k)
    grouped.set(k, prev ? { ...r, runs: prev.runs + 1 } : r)
  }
  const roles = [...grouped.values()].sort((a, b) => (a.running === b.running ? a.start - b.start : a.running ? -1 : 1))
  const checks = ev.filter(e => e.state === 'check').slice(-6)
  const lastNote = ev.at(-1)?.state === 'done' && ev.at(-1)?.who === 'lead' ? ev.at(-1)?.note ?? '' : ''
  const abandoned = lastNote.startsWith('ticket abandoned')
  const closed = lastNote === 'ticket closed' || abandoned
  // The journal keeps what the other sections do not show: phases, your answers, the end; not the roles, the
  // checks, nor the wait the YOUR TURN block already shows.
  const recent = ev.filter(e => !e.agent_id && e.state !== 'check' && e !== waiting).slice(-4)
  return { phase, closed, abandoned, waiting, roles, checks, recent, start: ev[0] ? secs(ev[0]) : 0, end: closed && ev.at(-1) ? secs(ev.at(-1)!) : 0 }
}

type Held = Map<string, { description: string; status: string }>

/** A role the journal still calls running though it will not end: the ticket closed, or Claude Code ended it or
 * no longer holds it (an interrupt writes no end). Unknown when the agent list could not be read. */
export function lost(r: Role, held: Held | null, nowS: number, closed: boolean): boolean {
  if (!r.running) return false
  if (closed) return true
  if (!held) return false
  const a = held.get(r.id)
  return a ? ['completed', 'failed', 'killed'].includes(a.status) : nowS - r.start > LOST_S
}

async function heldAgents($: EngineInterface): Promise<Held | null> {
  try { return new Map((await $.agent.list()).map(a => [a.id, { description: a.description, status: a.status }] as const)) } catch { return null }
}

/** A check note `types: 0 errors` reads label / value. */
export function card(note: string): [string, string] {
  const i = note.indexOf(': ')
  return i > 0 ? [note.slice(0, i), note.slice(i + 2)] : ['check', note]
}

/** One ticket of an epic from its entry in the epic, its subject.json and its journal. */
export function child(entry: { key: string; order: number; status: string; session?: string; mr?: string },
  subject: { title?: string; phase?: string } | null, events: Event[]): Child {
  const v = analyse(events)
  return {
    key: entry.key, order: entry.order, status: entry.status, title: subject?.title ?? '', phase: subject?.phase ?? '',
    // Only a ticket in progress waits: a pending one may carry a wait from before the epic was planned.
    waiting: v.closed || !['running', 'waiting', 'blocked'].includes(entry.status) ? null : v.waiting?.note ?? null,
    running: v.roles.filter(r => r.running).map(r => r.name),
    session: entry.session ?? '', mr: entry.mr ?? '',
  }
}

/** Words laid on lines of `width` columns; a word longer than a line is split. */
export function wrap(text: string, width: number): string[] {
  const out: string[] = []
  let line = ''
  for (const word of text.split(/\s+/).filter(Boolean)) {
    line = !line ? word : line.length + 1 + word.length <= width ? `${line} ${word}` : (out.push(line), word)
    while (line.length > width) { out.push(line.slice(0, width)); line = line.slice(width) }
  }
  if (line) out.push(line)
  return out
}

/** The first `n` lines, the last one ending with … when text was left out. */
export function clamp(lines: string[], n: number, width: number): string[] {
  if (lines.length <= n) return lines
  const kept = lines.slice(0, n)
  const last = kept[n - 1] ?? ''
  kept[n - 1] = (last.length >= width ? last.slice(0, width - 1) : last) + '…'
  return kept
}

export const span = (s: number) =>
  s < 60 ? `${Math.max(0, Math.round(s))} s` : s < 3600 ? `${Math.round(s / 60)} min` : `${Math.floor(s / 3600)} h ${String(Math.round((s % 3600) / 60)).padStart(2, '0')}`
const clock = (e: Event) => e.ts.slice(11, 16)
/** A numeric key reads #42, as GitHub writes it; any other key as it is. */
export const shortKey = (key: string) => (/^\d+$/.test(key) ? `#${key}` : key)
/** A role's description without the session's ticket key, which every row would repeat. */
export function withoutKey(description: string, key: string | null): string {
  if (!key) return description
  const k = key.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  return description.replace(new RegExp(`\\s*(for |on )?#?${k}\\b`, 'g'), '').replace(/\s+([,·])/g, '$1').trim() || description
}

/** `claude-haiku-5-5` reads Haiku 5.5, as Claude Code names it; anything else as it is. */
export function modelName(id: string): string {
  const m = /^claude-([a-z]+)-(\d+)(?:-(\d{1,2}))?(?:-\d{8})?(?:\[.*\])?$/.exec(id)
  return m ? `${m[1]![0]!.toUpperCase()}${m[1]!.slice(1)} ${m[2]}${m[3] ? `.${m[3]}` : ''}` : id
}

/** The `--item` lines of an archive call: what a checkpoint asks to approve. */
export function items(args: string[]): string[] {
  return args.flatMap((a, i) => (a === '--item' && args[i + 1] !== undefined ? [args[i + 1]!] : []))
}

/** The first sentence of a note, where its figures are; the rest is in the report. */
export const firstSentence = (s: string) => { const i = s.search(/[.;](\s|$)/); return i > 0 ? s.slice(0, i) : s }
const cut = (s: string, n: number) => (n <= 0 ? '' : s.length > n ? s.slice(0, Math.max(0, n - 1)) + '…' : s)
/** A folded checks section: `5 ✓ 1 ✗`. */
const checkCount = (checks: Event[]) => {
  const ko = checks.filter(c => c.ok === false).length
  return [checks.length - ko ? `${checks.length - ko} ✓` : '', ko ? `${ko} ✗` : ''].filter(Boolean).join(' ')
}

/** A journal entry in words, as the demo says it: `Refine started`, `you`, `ticket closed`. */
export function journalLabel(e: Event): string {
  const phase = PHASE_NAME[e.phase] ?? e.phase
  if (e.who === 'you') return 'you'
  if (e.state === 'waiting') return 'waited for you'
  if (e.state === 'blocked') return 'blocked'
  if (e.state === 'start') return `${phase} started`
  if (e.note === 'ticket closed' || e.note.startsWith('ticket abandoned')) return ''
  return `${phase} done`
}

const gap = (n: number, ...parts: string[]) => ' '.repeat(Math.max(1, n - parts.reduce((s, p) => s + p.length, 0)))


/** Each role's colour by default: mid tones that read on dark and light themes, kept off the colours that mean
 * something (success green, your amber, error red, the lead's orange). The pack overrides them (`panel.colors`). */
export const ROLE_COLORS: Record<string, string> = {
  analyst: '#a371f7', tester: '#1b9fad', backend: '#4184e4', frontend: '#d2649f', reviewer: '#c04fc4',
  shipper: '#7d8a99', security: '#6466d8', a11y: '#2a9d8f', ux: '#a87c5a', lead: 'claude', you: 'warning',
}
export const colorOf = (role: string, custom: Record<string, string> = {}) => custom[role] ?? ROLE_COLORS[role] ?? C.text

/** A role's verdict line as a mark, a word and a tone. */
export function verdict(v: string | undefined): [string, string, string] | null {
  switch (v) {
    case 'approved': return ['✓', 'approved', C.done]
    case 'ready': return ['✓', 'ready', C.done]
    case 'done': return ['✓', 'done', C.done]
    case 'red': return ['✓', 'red first, as expected', C.done]
    case 'changes-requested': return ['✗', 'changes requested', C.blocked]
    case 'open-questions': return ['?', 'open questions', C.waiting]
    case 'partial': return ['!', 'partial', C.waiting]
    case 'blocked': return ['✗', 'blocked', C.blocked]
    case 'missing': return ['·', 'no verdict line', C.dim]
    default: return null
  }
}

/** Shell words of one command line: quotes and backslashes as sh reads them, no expansion. */
export function words(line: string): string[] {
  const out: string[] = []
  let cur = '', any = false, q: string | null = null
  for (let i = 0; i < line.length; i++) {
    const ch = line[i]!
    if (q) {
      if (ch === q) q = null
      else if (ch === '\\' && q === '"' && i + 1 < line.length && '"\\$`'.includes(line[i + 1]!)) cur += line[++i]
      else cur += ch
    } else if (ch === "'" || ch === '"') { q = ch; any = true }
    else if (ch === '\\' && i + 1 < line.length) { cur += line[++i]; any = true }
    else if (/\s/.test(ch)) { if (cur || any) out.push(cur); cur = ''; any = false }
    else if (ch === ';' || ch === '&' || ch === '|') { if (cur || any) out.push(cur); cur = ''; any = false; out.push(ch) }
    else cur += ch
  }
  if (cur || any) out.push(cur)
  return out
}

export type ArchiveCall = { verb: string; key: string; args: string[] }

/** The lead's `archive.py <verb> <KEY> …` call, when the command is that alone; null otherwise. */
export function archiveCall(command: string): ArchiveCall | null {
  if (!command.includes('archive.py')) return null
  const w = words(command.trim())
  if (w.some(x => x === ';' || x === '&' || x === '|')) return null
  const i = w.findIndex(x => /(^|\/)archive\.py$/.test(x))
  if (i < 0) return null
  let rest = w.slice(i + 1)
  if (rest[0] === '--archive') rest = rest.slice(2)
  const [verb, key, ...args] = rest
  return verb && key ? { verb, key, args } : null
}

const PHASE_NAME: Record<string, string> = { frame: 'Frame', refine: 'Refine', dev: 'Build', review: 'Review', ship: 'Ship', rework: 'Rework', run: 'Epic', close: 'Close' }

async function readJson($: EngineInterface, path: string): Promise<any> {
  try { return JSON.parse(await $.fs.read(path)) } catch { return null }
}

/** The epic this subject directory is, with its tickets; null for a ticket. */
async function readEpic($: EngineInterface, dir: string): Promise<Epic | null> {
  const subject = await readJson($, `${dir}/subject.json`)
  if (subject?.kind !== 'epic') return null
  const parent = dir.split('/').slice(0, -1).join('/')
  const children: Child[] = []
  for (const entry of subject.children ?? []) {
    let events: Event[] = []
    try { events = parse(await $.fs.read(`${parent}/${entry.key}/journal.jsonl`)) } catch { events = [] }
    children.push(child(entry, await readJson($, `${parent}/${entry.key}/subject.json`), events))
  }
  return { title: subject.title ?? '', children }
}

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
  const settings = await readJson($, `${home}/.local/share/quorum/sessions/${sid}.panel.json`)
  const custom = settings?.colors && typeof settings.colors === 'object' ? settings.colors as Record<string, string> : {}
  if (JSON.stringify(await read($, colors)) !== JSON.stringify(custom)) await update($, colors, () => custom)
  // `panel.spinner: false` in the pack: a still ● for a running role, for whoever prefers no motion.
  const moving = settings?.spinner !== false
  if ((await read($, motion)) !== moving) await update($, motion, () => moving)
  const epic = dir ? await readEpic($, dir) : null
  const title: string = dir ? (await readJson($, `${dir}/subject.json`))?.title ?? '' : ''
  const before = await read($, snapshot)
  const same = before.dir === dir && before.events.length === events.length && before.events.at(-1)?.ts === events.at(-1)?.ts
    && JSON.stringify(before.epic) === JSON.stringify(epic) && (before.title ?? '') === title
  const v = analyse(events)
  const held = await heldAgents($)
  const nowS = Date.now() / 1000
  const ticking = !!dir && v.roles.some(r => r.running && !lost(r, held, nowS, v.closed))
  spinning = ticking && moving
  // A wait ticks too: its elapsed time goes on while it waits for you.
  if (!same || ticking || (dir && v.waiting && !v.closed)) await update($, snapshot, () => ({ dir, key, events, at: Date.now(), epic, title }))

  // Opens by itself once per ticket: closed by you, it stays closed.
  if (key && (await read($, autoOpened)) !== key) {
    const r = await $.ui.open({ id: PANE, title: TITLE, columns: COLUMNS, backgroundColor: 'transparent' })
    if (r.isPlaced) await update($, autoOpened, () => key)
  }
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    await $.command.register({ name: 'quorum-panel', description: 'Open the pane of the quorum ticket in progress' })
    $.clock.every(PERIOD_MS, () => { void refresh($).catch(() => undefined) })
    $.clock.every(SPIN_MS, () => { if (spinning) void update($, spinFrame, n => (n + 1) % SPIN.length).catch(() => undefined) })
    void refresh($).catch(() => undefined)
    return next(e)
  })

  on('command.run', { command: 'quorum-panel' }, async $ => {
    await refresh($).catch(() => undefined)
    const r = await $.ui.open({ id: PANE, title: TITLE, columns: COLUMNS, backgroundColor: 'transparent', focus: true })
    const { key } = await read($, snapshot)
    if (!r.isPlaced) return { text: 'The pane waits for a wider window.' }
    return { text: key ? `Pane of ${key} open.` : 'Pane open. No ticket is attached to this session yet.' }
  })

  // The chat: a role's call is one row of its own, bullet and role in its colour, then its verdict from the journal.
  // Expanded (ctrl+o), the engine's row shows everything.
  on('ui.render', { component: 'ToolUse' }, async ($, e, next) => {
    const p = e.props as { tool: string; input: any; isRunning: boolean; isErrored: boolean; isInterrupted?: boolean; isExpanded?: boolean; output?: any }
    if (p.tool === 'Agent' || p.tool === 'Task') {
      const type: string = p.input?.subagent_type ?? ''
      if (!type.startsWith('quorum:') || p.isExpanded) return next(e)
      const role = type.slice('quorum:'.length)
      const { Box, Text } = $.ui.resolve(e)
      const custom = await read($, colors)
      const { events, key } = await read($, snapshot)
      const W = Math.max(40, ((e.props as any).bodyColumns ?? 100) - 6)
      const id: string | undefined = p.output?.agentId
      const started = id ? events.find(x => x.agent_id === id && x.state === 'start') : undefined
      const done = id ? events.find(x => x.agent_id === id && x.state === 'done') : undefined
      const failed = p.isErrored || p.isInterrupted
      const badge = p.isRunning || failed ? null : verdict(done?.verdict)
      // The session's own ticket key says nothing on its rows: `Refine #42` reads `Refine`.
      const description = withoutKey(String(p.input?.description ?? ''), key)
      const model = modelName(String(p.output?.resolvedModel ?? p.input?.model ?? started?.model ?? ''))
      const bullet = failed ? C.blocked : colorOf(role, custom)
      const note = done?.note && !p.isRunning ? firstSentence(done.note) : ''
      return (
        <Box flexDirection="column">
          <Text>
            <Text color={bullet}>{'● '}</Text>
            <Text color={colorOf(role, custom)} bold>{role}</Text>
            {description && <Text color={C.dim}>{' · '}{cut(description, W - role.length - model.length - 8)}</Text>}
            {model && <Text color={C.dim}>{'  '}{model}</Text>}
          </Text>
          {(p.isRunning || failed || badge || note) && (
            <Text>
              <Text color={C.dim}>{'  ⎿ '}</Text>
              {p.isRunning && <Text color={C.dim}>working…</Text>}
              {failed && <Text color={C.blocked}>{p.isInterrupted ? '✗ interrupted' : '✗ failed'}</Text>}
              {badge && <Text color={badge[2]}>{badge[0]} {badge[1]}</Text>}
              {note && <Text color={C.dim}>{badge ? ' · ' : ''}{cut(note, W - 6 - (badge ? badge[1].length + 5 : 0))}</Text>}
            </Text>
          )}
        </Box>
      )
    }
    if (p.tool !== 'Bash' || p.isErrored) return next(e)
    const call = archiveCall(String(p.input?.command ?? ''))
    if (!call) return next(e)
    const { Box, Text } = $.ui.resolve(e)
    const custom = await read($, colors)
    const W = Math.max(40, ((e.props as any).bodyColumns ?? 100) - 6)
    if (call.verb === 'check') {
      const [label = '', value = ''] = call.args
      const ok = !call.args.includes('--ko')
      return (
        <Text>
          <Text color={ok ? C.done : C.blocked} bold>{'↺ '}</Text>
          <Text color={C.dim}>lead re-runs · </Text>
          <Text color={C.text} bold>{label}</Text>
          <Text color={ok ? C.done : C.blocked}>{'  '}{cut(value, W - label.length - 20)} {ok ? '✓' : '✗'}</Text>
        </Text>
      )
    }
    if (call.verb === 'event') {
      const [phase = '', who = '', state = '', note = ''] = call.args
      const name = PHASE_NAME[phase] ?? phase
      if (state === 'waiting' || state === 'blocked') {
        // `Checkpoint 1: your go on C1-C4` reads as a title and what is asked, as in the README's demo.
        const wait = state === 'waiting'
        const tone = wait ? C.waiting : C.blocked
        // What is to approve follows, one `--item` a line (the criteria, the commits), as the demo lists them.
        const [title, asked] = note.includes(': ') ? card(note) : [wait ? 'Your turn' : 'Blocked', note]
        const lines = [asked, ...items(call.args)].filter(Boolean)
        return (
          <Box flexDirection="column">
            <Text>
              <Text color={tone}>{'● '}</Text>
              <Text color={tone} bold>{cut(title, W - name.length - 16)}</Text>
              <Text color={C.dim}>{' · '}{wait ? 'your turn' : 'blocked'}{' · '}{name}</Text>
            </Text>
            {lines.flatMap(line => wrap(line, W - 4).map((part, i) => (
              <Text><Text color={C.dim}>{i === 0 ? '  ⎿ ' : '    '}</Text><Text color={C.text}>{part}</Text></Text>
            )))}
          </Box>
        )
      }
      if (who === 'you') {
        return <Text><Text color={colorOf('you', custom)} bold>{'› you  '}</Text><Text color={C.text}>{cut(note, W - 8)}</Text></Text>
      }
      if (state === 'start') {
        return <Text><Text color={colorOf('lead', custom)} bold>{'▸ '}{name}</Text><Text color={C.dim}>{'  '}{cut(note, W - name.length - 4)}</Text></Text>
      }
      return <Text><Text color={C.done} bold>{'✓ '}{name}</Text><Text color={C.dim}>{'  '}{cut(note, W - name.length - 4)}</Text></Text>
    }
    if (call.verb === 'new') {
      const t = call.args.indexOf('--title')
      const title = t >= 0 ? call.args[t + 1] ?? '' : ''
      const k = shortKey(call.key)
      return <Text><Text color={colorOf('lead', custom)} bold>{'◆ quorum'}</Text><Text color={C.dim}>{' · '}</Text><Text color={C.text} bold>{k}</Text><Text color={C.dim}>{title ? `  ${cut(title, W - k.length - 14)}` : ''}</Text></Text>
    }
    if (call.verb === 'close') {
      const a = call.args.indexOf('--abandoned')
      if (a >= 0) {
        const why = call.args[a + 1] ?? ''
        return <Text><Text color={C.blocked} bold>{'✗ '}{shortKey(call.key)}</Text><Text color={C.blocked}>{'  abandoned'}</Text><Text color={C.dim}>{why ? ` · ${cut(why, W - 20)}` : ''}</Text></Text>
      }
      return <Text><Text color={C.done} bold>{'◆ '}{shortKey(call.key)}</Text><Text color={C.done}>{'  closed'}</Text></Text>
    }
    return next(e)
  })

  // A group of shell calls holding the lead's archive calls draws each call, so the rows above show.
  on('ui.render', { component: 'ToolGroup' }, async ($, e, next) => {
    // Roles launched in one message are drawn by the engine as one group no hook sees: they keep its look.
    const mine = e.props.calls.some(c => c.tool === 'Bash' && archiveCall(String((c.input as any)?.command ?? '')))
    return mine && !e.props.isExpanded ? next({ ...e, props: { ...e.props, isExpanded: true } }) : next(e)
  })

  // Above the prompt while the lead waits for you: what it waits for.
  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    if (e.props.hasSurvey || e.props.isWorking) return next(e)
    const { key, events } = await read($, snapshot)
    const v = key ? analyse(events) : null
    if (!v?.waiting || v.closed) return next(e)
    const { Text } = $.ui.resolve(e)
    const wait = v.waiting.state === 'waiting'
    const room = Math.max(20, e.props.bodyColumns - key!.length - 18)
    return (
      <Text>
        <Text color={wait ? C.waiting : C.blocked} bold>{wait ? '▌ YOUR TURN ' : '▌ BLOCKED '}</Text>
        <Text color={C.dim}>{shortKey(key!)} · </Text>
        <Text color={C.text}>{cut(v.waiting.note, room)}</Text>
      </Text>
    )
  })

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    const { Box, Text, Button, Link } = $.ui.resolve(e)
    const snap = await read($, snapshot)
    const { key, events, at, epic, title = '' } = snap
    const s = await read($, sections)
    const open = await read($, unfolded)
    const shown = await read($, entry)
    const viewing = e.props.view?.agentId
    const held = await heldAgents($)
    const custom = await read($, colors)
    const tick = await read($, spinFrame)
    const moving = await read($, motion)
    const width = e.props.bodyColumns ?? COLUMNS
    const frame = { width, paddingLeft: 2, paddingRight: 2, paddingTop: 1 } as const
    const W = Math.max(24, width - 4)
    // Section hints give way first on a narrow pane.
    const roomy = W >= 40
    const v0 = analyse(events)
    // Closed, the times stop at the end; open, they run on the last refresh, which a wait keeps ticking.
    const nowS = v0.closed && v0.end ? v0.end : (at || Date.now()) / 1000

    // A journal entry: two lines, or all of it once pressed (one entry at a time, so the pane never overflows).
    const journalEntry = (r: Event, i: number) => {
      const you = r.who === 'you'
      const tone = you ? colorOf('you', custom) : r.state === 'blocked' ? C.blocked : r.state === 'waiting' ? C.waiting : C.lead
      const label = journalLabel(r)
      const id = `journal-${r.ts}-${i}`
      const all = wrap([label, r.note].filter(Boolean).join(' · '), W - 6)
      const lines = shown === id ? all : clamp(all, 2, W - 6)
      const first = lines[0] ?? label
      return (
        <Box flexDirection="column">
          <Button key={id} plain onPress={() => { void update($, entry, x => (x === id ? null : id)) }}>
            <Text color={C.dim}>{clock(r)} </Text>
            <Text color={tone} bold={you}>{first.slice(0, label.length)}</Text>
            <Text color={C.dim}>{first.slice(label.length)}</Text>
          </Button>
          {lines.slice(1).map(line => <Text color={C.dim}>{'      '}{line}</Text>)}
        </Box>
      )
    }
    // A role Claude Code no longer holds: the lead's brief (6 lines) and its report's summary, read from the archive.
    const roleDetail = async (r: Role) => {
      let brief = ''
      if (r.brief && snap.dir) { try { brief = await $.fs.read(`${snap.dir}/${r.brief}`) } catch { brief = '' } }
      return (
        <Box flexDirection="column" paddingLeft={2}>
          <Text color={C.dim} bold>BRIEF</Text>
          {brief ? clamp(wrap(brief, W - 2), 6, W - 2).map(line => <Text color={C.text}>{line}</Text>) : <Text color={C.dim}>{r.running ? 'kept when the role ends' : 'not kept'}</Text>}
          <Text color={C.dim} bold>REPORT{r.report ? ` · ${r.report}` : ''}</Text>
          {wrap(r.note || 'no summary', W - 2).map(line => <Text color={C.text}>{line}</Text>)}
        </Box>
      )
    }
    // A section's title; folded, it says what it holds (`folded`), so nothing disappears without a trace.
    const section = (k: keyof Sections, label: string, hint = '', folded = '') => {
      const open = s[k] !== false
      const left = `${open ? '▾' : '▸'} ${label.toUpperCase()}`
      const right = open ? (roomy ? hint : '') : folded
      return (
        <Button key={`section-${k}`} plain onPress={() => { void update($, sections, x => ({ ...x, [k]: x[k] === false })) }}>
          <Text color={C.dim} bold>{left}</Text>
          <Text color={C.dim}>{right ? `${gap(W, left, right)}${right}` : ''}</Text>
        </Button>
      )
    }

    // What the lead waits for, behind a bar in its tone: the note, then what is to approve (five lines at most).
    const waitBlock = (w: Event) => {
      const tone = w.state === 'waiting' ? C.waiting : C.blocked
      const lines = clamp([w.note, ...(w.items ?? [])].flatMap(x => wrap(x, W - 2)), 5, W - 2)
      return (
        <Box flexDirection="column">
          <Text color={tone} bold>{'▌ '}{w.state === 'waiting' ? 'YOUR TURN' : 'BLOCKED'}</Text>
          {lines.map(line => <Text><Text color={tone}>{'▌ '}</Text><Text color={C.text}>{line}</Text></Text>)}
        </Box>
      )
    }
    // Roles of this session: in a ticket's session, and in an epic's session while it refines.
    const rolesBox = (v: View, detail: Awaited<ReturnType<typeof roleDetail>> | null) => {
      const isLost = (r: Role) => lost(r, held, nowS, v.closed)
      const running = v.roles.filter(r => r.running && !isLost(r)).length
      const names = v.roles.map(r => `${r.name}${r.runs > 1 ? ` ×${r.runs}` : ''}`)
      const nameWidth = Math.min(14, Math.max(8, ...names.map(n => n.length)))
      const anyModel = v.roles.some(r => r.model)
      const anyLive = v.roles.some(r => held?.has(r.id))
      const hint = [anyModel ? 'model' : '', 'time', anyLive ? '↗ open' : ''].filter(Boolean).join(' · ')
      return (
          <Box flexDirection="column">
            {section('roles', running ? `Roles · ${running} running` : 'Roles', hint, `${v.roles.length}`)}
            {s.roles && v.roles.length === 0 && <Text color={C.dim}>No role started yet.</Text>}
            {s.roles && v.roles.map((r, i) => {
              const gone = isLost(r)
              const live = !!held?.has(r.id)
              const t = r.running && !gone ? span(nowS - r.start) : r.duration != null ? span(r.duration) : ''
              const right = cut([modelName(r.model), t].filter(Boolean).join(' · ') + (live ? ' ↗' : ''), Math.max(6, Math.floor(W / 3)))
              const name = cut(names[i] ?? r.name, nameWidth)
              const room = W - 2 - nameWidth - 1 - right.length - 1
              const summary = gone ? 'ended with no report' : r.running ? held?.get(r.id)?.description || 'running…' : firstSentence(r.note) || 'no summary'
              // Its verdict, not a bare ✓: a review that asks for changes is not a success.
              const said = verdict(r.verdict)
              const [mark, tone] = gone ? ['✗', C.blocked] : r.running ? [moving ? SPIN[tick] ?? '·' : '●', colorOf(r.name, custom)] : said ? [said[0], said[2]] : ['✓', C.done]
              // A role Claude Code still holds opens in the main view, as from the tasks list; else it unfolds here.
              const press = async () => {
                if (live && !(await $.ui.view({ agentId: r.id })).deny) return
                await update($, unfolded, x => (x === r.id ? null : r.id))
              }
              return (
                <Box flexDirection="column">
                  <Button key={`role-${r.id}`} plain onPress={() => { void press() }}>
                    <Text color={tone}>{mark} </Text>
                    <Text color={colorOf(r.name, custom)} bold={(r.running && !gone) || r.id === viewing}>{name.padEnd(nameWidth)} </Text>
                    <Text color={gone ? C.blocked : C.dim}>{cut(summary, room).padEnd(Math.max(0, room))} </Text>
                    <Text color={C.dim}>{right}</Text>
                  </Button>
                  {open === r.id && detail}
                </Box>
              )
            })}
          </Box>
      )
    }
    const epicView = (v: View, detail: Awaited<ReturnType<typeof roleDetail>> | null) => {
      const kids = epic?.children ?? []
      const delivered = kids.filter(c => c.status === 'delivered').length
      const counted = kids.filter(c => c.status !== 'skipped').length
      const epicKey = shortKey(key ?? '')
      const head = counted ? `${delivered}/${counted} delivered` : 'tickets to plan'
      const elapsed = v.start ? span(nowS - v.start) : ''
      const filled = counted ? Math.round((W * delivered) / counted) : 0
      const mark: Record<string, [string, string]> = {
        delivered: ['✓ ', C.done], running: ['● ', C.running], waiting: ['▌ ', C.waiting], blocked: ['✗ ', C.blocked],
        skipped: ['– ', C.dim], pending: ['○ ', C.dim],
      }
      return (
        <Box flexDirection="column" gap={1} {...frame}>
          <Box flexDirection="column">
            <Text>
              <Text color={C.dim} bold>EPIC </Text>
              <Text color={C.text} bold>{epicKey}  </Text>
              <Text color={C.dim}>{head}{gap(W, 'EPIC ', epicKey, '  ', head, elapsed)}{elapsed}</Text>
            </Text>
            {epic?.title ? <Text color={C.dim}>{cut(epic.title, W)}</Text> : null}
            <Text>
              <Text color={C.done}>{'━'.repeat(filled)}</Text>
              <Text color={C.faint}>{'─'.repeat(W - filled)}</Text>
            </Text>
          </Box>

          {v.waiting && waitBlock(v.waiting)}

          <Box flexDirection="column">
            {section('tickets', 'Tickets', 'phase · merge request', `${delivered}/${counted}`)}
            {s.tickets !== false && kids.length === 0 && <Text color={C.dim}>No ticket planned yet.</Text>}
            {s.tickets !== false && kids.map(c => {
              const waits = c.waiting && c.status !== 'delivered' && c.status !== 'skipped'
              const [icon, tone] = waits ? mark.waiting! : mark[c.status] ?? mark.pending!
              const phase = PHASES.find(([p]) => p === c.phase)?.[1] ?? ''
              const right = c.status === 'delivered' ? c.mr : c.status === 'running' || waits ? [phase, ...c.running].filter(Boolean).join(' · ') : c.status
              const name = `${c.order} ${/^\d+$/.test(c.key) ? '#' : ''}${c.key}`
              const room = W - 2 - name.length - 1 - right.length - 1
              return (
                <Box flexDirection="column">
                  <Button key={`ticket-${c.key}`} plain onPress={() => { void update($, unfolded, x => (x === c.key ? null : c.key)) }}>
                    <Text color={tone}>{icon}</Text>
                    <Text color={c.status === 'running' ? C.running : C.text} bold={c.status === 'running'}>{name} </Text>
                    <Text color={C.dim}>{cut(c.title || 'no title yet', room).padEnd(Math.max(0, room))} </Text>
                    <Text color={waits ? C.waiting : C.dim}>{right}</Text>
                  </Button>
                  {waits && <Box paddingLeft={2}><Text color={C.waiting}>{cut(c.waiting ?? '', W * 2)}</Text></Box>}
                  {(waits || open === c.key) && c.session && (
                    <Box paddingLeft={2}>
                      <Link href={`quorum-session://${encodeURIComponent(c.session)}`} label={`claude attach "${c.session}"`} />
                    </Box>
                  )}
                  {open === c.key && c.title && <Box paddingLeft={2}><Text color={C.text}>{c.title}</Text></Box>}
                </Box>
              )
            })}
          </Box>

          {v.roles.length > 0 && rolesBox(v, detail)}
          <Box flexDirection="column">
            {section('journal', 'Journal', '', `${v.recent.length}`)}
            {s.journal && v.recent.map((r, i) => journalEntry(r, i))}
          </Box>
          <Text color={C.dim}>Rows unfold when pressed.</Text>
        </Box>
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

    const v = v0
    const unfoldedRole = v.roles.find(r => r.id === open)
    const detail = unfoldedRole ? await roleDetail(unfoldedRole) : null
    if (epic) return epicView(v, detail)
    const status = v.abandoned ? 'blocked' : v.closed ? 'done' : v.waiting ? (v.waiting.state === 'blocked' ? 'blocked' : 'waiting') : 'running'
    const color = C[status]
    // `waiting` alone could be a role being waited for: the header says whose turn it is.
    const stateWord = v.abandoned ? 'abandoned' : status === 'waiting' ? 'your turn' : status
    const phaseName = v.abandoned ? 'Abandoned' : v.closed ? 'Shipped' : v.phase >= 0 ? PHASES[v.phase]?.[1] ?? '' : 'Starting'
    // Rework is a sixth phase only once a ticket is in it: a first run reads 1/5 to 5/5.
    const steps = v.phase === PHASES.length - 1 ? PHASES.length : PHASES.length - 1
    const rank = v.phase >= 0 && !v.closed ? ` ${v.phase + 1}/${steps}` : ''
    const elapsed = v.start ? span(nowS - v.start) : ''
    // As in the README's demo: quorum, the ticket and its state; its title; the bar, then the phase.
    const ticketKey = shortKey(key)
    const state = `● ${stateWord}`
    const stage = `  ${phaseName}${rank}`
    const bar = Math.max(8, W - stage.length - (elapsed ? elapsed.length + 3 : 0))
    const filled = v.closed ? bar : v.phase < 0 ? 0 : Math.min(bar, Math.round((bar * (v.phase + 0.5)) / steps))

    return (
      <Box flexDirection="column" gap={1} {...frame}>
        {viewing && (
          <Button key="back" plain onPress={() => { void $.ui.view({}) }}>
            <Text color={C.running}>◂ back to the lead's conversation</Text>
          </Button>
        )}
        <Box flexDirection="column">
          <Text>
            <Text color={C.lead} bold>{'◆ quorum'}</Text>
            <Text color={C.dim}>{' · '}</Text>
            <Text color={C.text} bold>{ticketKey}</Text>
            <Text color={color}>{gap(W, '◆ quorum · ', ticketKey, state)}{state}</Text>
          </Text>
          {title ? <Text color={C.dim}>{cut(title, W)}</Text> : null}
          <Text>
            <Text color={v.abandoned ? C.blocked : v.closed ? C.done : C.lead}>{'━'.repeat(filled)}</Text>
            <Text color={C.faint}>{'─'.repeat(bar - filled)}</Text>
            <Text color={C.text} bold>{stage}</Text>
            <Text color={C.dim}>{elapsed ? ` · ${elapsed}` : ''}</Text>
          </Text>
        </Box>

        {v.waiting && waitBlock(v.waiting)}

        {rolesBox(v, detail)}

        <Box flexDirection="column">
          {section('checks', "Lead's checks", 're-run, not declared', checkCount(v.checks))}
          {s.checks && v.checks.length === 0 && <Text color={C.dim}>No check yet.</Text>}
          {s.checks && (() => {
            // One line each, label then value, as in the demo; pressed, the value shows in full. Bold only on ✗.
            const labels = v.checks.map(c => card(c.note)[0])
            const labelWidth = Math.min(Math.floor(W / 2), Math.max(6, ...labels.map(l => l.length)))
            return v.checks.map((c, i) => {
              const [label, value] = card(c.note)
              const ok = c.ok !== false
              const id = `check-${c.ts}-${i}`
              const room = W - 2 - labelWidth - 2
              const rest = shown === id ? wrap(value, room) : [cut(value, room)]
              return (
                <Box flexDirection="column">
                  <Button key={id} plain onPress={() => { void update($, entry, x => (x === id ? null : id)) }}>
                    <Text color={ok ? C.done : C.blocked}>{ok ? '✓ ' : '✗ '}</Text>
                    <Text color={C.text}>{cut(label, labelWidth).padEnd(labelWidth)}  </Text>
                    <Text color={ok ? C.dim : C.blocked} bold={!ok}>{rest[0] ?? ''}</Text>
                  </Button>
                  {rest.slice(1).map(line => <Text color={ok ? C.dim : C.blocked}>{' '.repeat(labelWidth + 4)}{line}</Text>)}
                </Box>
              )
            })
          })()}
        </Box>

        <Box flexDirection="column">
          {section('journal', 'Journal', '', `${v.recent.length}`)}
          {s.journal && v.recent.length === 0 && <Text color={C.dim}>Nothing yet beyond the sections above.</Text>}
          {s.journal && v.recent.map((r, i) => journalEntry(r, i))}
        </Box>
        <Text color={C.dim}>Rows unfold when pressed.</Text>
      </Box>
    )
  })
}
