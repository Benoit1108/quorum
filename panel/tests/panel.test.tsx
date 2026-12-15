import { expect, test } from 'claude-code/testing'

import { SPIN, analyse, archiveCall, card, child, clamp, colorOf, items, journalLabel, lost, parse, shortKey, verdict, withoutKey, words, wrap } from '../hooks/register'

const PANE = {
  plugin: 'quorum-panel',
  component: 'Pane',
  requestId: 'quorum-panel',
  props: { title: 'Ticket', isFocused: false, bodyColumns: 46, placement: 'dock', scroll: { offset: 0, bodyRows: 40 }, view: {} },
} as const

const JOURNAL = [
  { ts: '2026-11-17T10:00:00+01:00', key: 'ACME-1', phase: 'frame', who: 'lead', state: 'start', note: 'base frozen' },
  { ts: '2026-11-17T10:01:00+01:00', key: 'ACME-1', phase: 'dev', who: 'lead', state: 'start', note: 'tester first' },
  { ts: '2026-11-17T10:02:00+01:00', key: 'ACME-1', phase: 'dev', who: 'tester', state: 'start', note: '', agent_id: 'a1', model: 'opus', auto: true },
  { ts: '2026-11-17T10:13:00+01:00', key: 'ACME-1', phase: 'dev', who: 'tester', state: 'done', note: '9 tests, all red', agent_id: 'a1', duration_s: 660, auto: true },
  { ts: '2026-11-17T10:14:00+01:00', key: 'ACME-1', phase: 'dev', who: 'lead', state: 'check', note: 'tests re-run: 9 red', ok: true },
  { ts: '2026-11-17T10:15:00+01:00', key: 'ACME-1', phase: 'dev', who: 'backend', state: 'start', note: '', agent_id: 'a2', model: 'opus', auto: true },
  { ts: '2026-11-17T10:20:00+01:00', key: 'ACME-1', phase: 'dev', who: 'lead', state: 'waiting', note: 'open question from backend' },
]

test('the journal reads as phase, roles, wait and checks', () => {
  const v = analyse(parse(JOURNAL.map(e => JSON.stringify(e)).join('\n') + '\n{"half-written'))
  expect(v.phase).toBe(2)
  expect(v.waiting?.note).toBe('open question from backend')
  expect(v.roles.map(r => `${r.name}:${r.running}`)).toEqual(['backend:true', 'tester:false'])
  expect(v.checks.map(c => c.note)).toEqual(['tests re-run: 9 red'])
  expect(card('types: 0 errors')).toEqual(['types', '0 errors'])
})

test('you or the lead clear the wait, a role event does not', () => {
  const withRole = [...JOURNAL, { ts: '2026-11-17T10:21:00+01:00', key: 'ACME-1', phase: 'dev', who: 'backend', state: 'done', note: '', agent_id: 'a2', auto: true }]
  expect(analyse(withRole).waiting).not.toBe(null)
  const resumed = [...withRole, { ts: '2026-11-17T10:22:00+01:00', key: 'ACME-1', phase: 'dev', who: 'you', state: 'done', note: 'answered' }]
  expect(analyse(resumed).waiting).toBe(null)
})

test('the pane shows the ticket, the wait and the roles', async ($, on) => {
  on('state.get', (_, e: any) => {
    if (e.key === 'snapshot') return { value: { value: { shape: 'snapshot-2', value: { dir: '/a/subjects/ACME-1', key: 'ACME-1', events: JOURNAL, at: Date.parse('2026-11-17T10:21:00+01:00'), epic: null, title: 'Export a reading list' } }, version: 1 } }
    return { value: { value: undefined, version: 0 } }
  })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect((await ui.find({ type: 'Text', text: /^◆ quorum · ACME-1 / }))?.text).toMatch(/● your turn$/)
  expect(await ui.find({ type: 'Text', text: /^Export a reading list$/ })).toBeTruthy()
  expect((await ui.find({ type: 'Text', text: /^━.*Build 3\/5/ }))?.text).toContain('Build 3/5 · 21 min')
  expect(await ui.find({ type: 'Text', text: /YOUR TURN/ })).toBeTruthy()
  expect(await ui.find({ type: 'Button', text: /backend.*6 min/ })).toBeTruthy()
  await ui.unmount()
})

test('without an attached ticket, the pane says so', async ($, on) => {
  on('state.get', () => ({ value: { value: undefined, version: 0 } }))
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect((await ui.find({ type: 'Text', text: /No ticket/ }))?.text).toBe('No ticket in progress in this session.')
  await ui.unmount()
})

const EPIC_JOURNAL = [
  { ts: '2026-11-17T09:00:00+01:00', key: 'ACME-100', phase: 'run', who: 'lead', state: 'start', note: 'tickets run one after the other' },
]

test('a ticket of an epic reads its wait and its running roles from its journal', () => {
  const waiting = child({ key: 'ACME-102', order: 2, status: 'running', session: 'quorum ACME-102' }, { title: 'Summary page', phase: 'dev' },
    [...JOURNAL.slice(0, 6), { ts: '2026-11-17T10:20:00+01:00', key: 'ACME-102', phase: 'dev', who: 'lead', state: 'waiting', note: 'session waits: Claude needs your permission to use Bash', auto: true }])
  expect(waiting.waiting).toBe('session waits: Claude needs your permission to use Bash')
  expect(waiting.running).toEqual(['backend'])
  const closed = child({ key: 'ACME-101', order: 1, status: 'delivered', mr: '!12' }, null,
    [{ ts: '2026-11-17T09:00:00+01:00', key: 'ACME-101', phase: 'ship', who: 'lead', state: 'done', note: 'ticket closed' }])
  expect(closed.waiting).toBe(null)
})

test('the pane of an epic lists its tickets, what waits, and how to open its session', async ($, on) => {
  const epic = {
    title: 'Sharing',
    children: [
      { key: 'ACME-101', order: 1, status: 'delivered', title: 'Entry point', phase: 'ship', waiting: null, running: [], session: 'quorum ACME-101', mr: '!12' },
      { key: 'ACME-102', order: 2, status: 'waiting', title: 'Summary page', phase: 'ship', waiting: 'checkpoint 2: commit plan and merge request', running: [], session: 'quorum ACME-102', mr: '' },
      { key: 'ACME-103', order: 3, status: 'pending', title: 'Engine', phase: 'frame', waiting: null, running: [], session: '', mr: '' },
    ],
  }
  on('state.get', (_, e: any) => {
    if (e.key === 'snapshot') return { value: { value: { shape: 'snapshot-2', value: { dir: '/a/subjects/ACME-100', key: 'ACME-100', events: EPIC_JOURNAL, at: Date.parse('2026-11-17T10:00:00+01:00'), epic } }, version: 1 } }
    return { value: { value: undefined, version: 0 } }
  })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect((await ui.find({ type: 'Text', text: /^EPIC ACME-100/ }))?.text).toContain('1/3 delivered')
  expect(await ui.find({ type: 'Button', text: /1 ACME-101.*!12/ })).toBeTruthy()
  expect(await ui.find({ type: 'Text', text: /checkpoint 2: commit plan/ })).toBeTruthy()
  const link = await ui.find({ type: 'Link', text: /claude attach "quorum ACME-102"/ })
  expect(link?.props?.href).toBe('quorum-session://quorum%20ACME-102')
  expect(await ui.find({ type: 'Link', text: /claude attach "quorum ACME-101"/ })).toBeFalsy()
  await ui.unmount()
})

test('long notes wrap on the pane width and fold to two lines', () => {
  const note = 'Security fixes re-run: integration orders 412 OK, unit orders 655 OK, static analysis 0 errors'
  const lines = wrap(note, 36)
  expect(lines.every(l => l.length <= 36)).toBe(true)
  expect(lines.join(' ')).toBe(note)
  const two = clamp(lines, 2, 36)
  expect(two.length).toBe(2)
  expect(two[1]?.endsWith('…')).toBe(true)
  expect(clamp(['short'], 2, 36)).toEqual(['short'])
})

function mountTicket($: any, on: any, extra: Record<string, unknown> = {}) {
  on('state.get', (_: unknown, e: any) => {
    if (e.key === 'snapshot') return { value: { value: { shape: 'snapshot-2', value: { dir: '/a/subjects/ACME-1', key: 'ACME-1', events: JOURNAL, at: Date.parse('2026-11-17T10:21:00+01:00'), epic: null } }, version: 1 } }
    if (e.key in extra) return { value: { value: extra[e.key], version: 1 } }
    return { value: { value: undefined, version: 0 } }
  })
  return $.ui.mount({ ...PANE, surface: 'terminal' })
}

test('a role Claude Code still holds opens in the main view', async ($, on) => {
  const viewed: unknown[] = []
  on('agent.list', () => ({ value: [{ id: 'a2', type: 'quorum:backend', status: 'running', description: 'backend', kind: 'local_agent', taskStatus: 'running', label: '', startTime: 0, cwd: '/', hasRow: true, tokenCount: 0, tokenSamples: [] }] }))
  on('ui.view', (_: unknown, e: any) => { viewed.push(e); return { value: {} } })
  const ui = await mountTicket($, on)
  await ui.press({ key: 'role-a2' })
  expect(viewed).toEqual([{ agentId: 'a2' }])
  await ui.unmount()
})

const LONG = { ts: '2026-11-17T10:20:30+01:00', key: 'ACME-1', phase: 'dev', who: 'lead', state: 'start',
  note: 'Security fixes re-run: .env BASE_URL=https://api.invalid ; integration 787 OK, unit 980 OK, PHPStan 0' }

test('a journal entry shows two lines while folded', async ($, on) => {
  JOURNAL.push(LONG)
  try {
    const ui = await mountTicket($, on)
    expect(await ui.find({ type: 'Text', text: /PHPStan 0/ })).toBeFalsy()
    await ui.unmount()
  } finally { JOURNAL.pop() }
})

test('the unfolded journal entry shows all of its note', async ($, on) => {
  JOURNAL.push(LONG)
  try {
    const ui = await mountTicket($, on, { entry: { shape: 'entry-1', value: `journal-${LONG.ts}-3` } })
    expect(await ui.find({ type: 'Text', text: /PHPStan 0/ })).toBeTruthy()
    await ui.unmount()
  } finally { JOURNAL.pop() }
})

test('an epic refining shows its analysts, and a GitHub key reads #n', async ($, on) => {
  const events = [
    { ts: '2026-12-04T12:14:00+01:00', key: '1', phase: 'refine', who: 'lead', state: 'start', note: 'analysts in parallel' },
    { ts: '2026-12-04T12:14:10+01:00', key: '1', phase: 'refine', who: 'analyst', state: 'start', note: '', agent_id: 'x1', model: 'opus', auto: true },
  ]
  const epic = { title: 'Share a reading list', children: [
    { key: '2', order: 1, status: 'pending', title: 'Share token', phase: '', waiting: null, running: [], session: '', mr: '' }] }
  on('state.get', (_, e: any) => {
    if (e.key === 'snapshot') return { value: { value: { shape: 'snapshot-2', value: { dir: '/a/subjects/1', key: '1', events, at: Date.parse('2026-12-04T12:15:00+01:00'), epic } }, version: 1 } }
    return { value: { value: undefined, version: 0 } }
  })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect((await ui.find({ type: 'Text', text: /^EPIC #1/ }))?.text).toContain('0/1 delivered')
  expect(await ui.find({ type: 'Button', text: /analyst.*running/ })).toBeTruthy()
  expect(await ui.find({ type: 'Button', text: /1 #2 Share token/ })).toBeTruthy()
  await ui.unmount()
})

test('two analysts running in parallel are two rows; finished runs of a role fold into one', () => {
  const ev = [
    { ts: '2026-12-04T12:14:00+01:00', key: '1', phase: 'refine', who: 'analyst', state: 'start', note: '', agent_id: 'x1', auto: true },
    { ts: '2026-12-04T12:14:01+01:00', key: '1', phase: 'refine', who: 'analyst', state: 'start', note: '', agent_id: 'x2', auto: true },
  ]
  expect(analyse(ev).roles.map(r => r.id)).toEqual(['x1', 'x2'])
  const done = [...ev, ...ev.map(e => ({ ...e, state: 'done', ts: '2026-12-04T12:20:00+01:00' }))]
  const roles = analyse(done).roles
  expect(roles.length).toBe(1)
  expect(roles[0]?.runs).toBe(2)
})

test('a pending ticket shows no wait left from before the epic was planned', () => {
  const old = [{ ts: '2026-12-02T15:24:10+01:00', key: 'ACME-5', phase: 'refine', who: 'lead', state: 'blocked', note: 'tracker refused the comment' }]
  expect(child({ key: 'ACME-5', order: 5, status: 'pending' }, null, old).waiting).toBe(null)
  expect(child({ key: 'ACME-5', order: 5, status: 'running' }, null, old).waiting).toBe('tracker refused the comment')
})

const TOOL = (tool: string, input: unknown, extra: Record<string, unknown> = {}) => ({
  plugin: 'quorum-panel', component: 'ToolUse', requestId: 't1', surface: 'terminal',
  props: { tool_use_id: 't1', tool, input, isRunning: false, isErrored: false, isInterrupted: false, ...extra },
}) as const

test('the lead\'s archive calls are read as sh reads them', () => {
  expect(words(`python3 "$Q/archive.py" check ACME-1 "unit tests" "7/7, 0 \\"skipped\\"" --ok`))
    .toEqual(['python3', '$Q/archive.py', 'check', 'ACME-1', 'unit tests', '7/7, 0 "skipped"', '--ok'])
  expect(archiveCall(`python3 "$Q/archive.py" event ACME-1 dev lead waiting 'checkpoint 1: your go'`))
    .toEqual({ verb: 'event', key: 'ACME-1', args: ['dev', 'lead', 'waiting', 'checkpoint 1: your go'] })
  expect(archiveCall('python3 archive.py --archive /tmp/a close ACME-1')).toEqual({ verb: 'close', key: 'ACME-1', args: [] })
  expect(archiveCall('python3 archive.py show ACME-1 && rm -rf x')).toBe(null)
  expect(archiveCall('ls -la')).toBe(null)
})

test('verdicts and colours', () => {
  expect(verdict('changes-requested')?.[1]).toBe('changes requested')
  expect(verdict('red')?.[0]).toBe('✓')
  expect(verdict(undefined)).toBe(null)
  expect(colorOf('tester')).toBe('#1b9fad')
  expect(colorOf('tester', { tester: 'magenta' })).toBe('magenta')
  expect(colorOf('stranger')).toBe('text')
})

test('a check the lead re-runs reads as such in the chat', async ($, on) => {
  on('state.get', () => ({ value: { value: undefined, version: 0 } }))
  const ui = await $.ui.mount(TOOL('Bash', { command: 'python3 "$Q/archive.py" check ACME-1 "unit + api" "7/7" --ok' }))
  expect(await ui.find({ type: 'Text', text: /lead re-runs/ })).toBeTruthy()
  expect(await ui.find({ type: 'Text', text: /7\/7 ✓/ })).toBeTruthy()
  await ui.unmount()
})

test('a wait reads as its checkpoint, that it is your turn, and what is asked', async ($, on) => {
  on('state.get', () => ({ value: { value: undefined, version: 0 } }))
  const ui = await $.ui.mount(TOOL('Bash', { command: 'python3 archive.py event ACME-1 refine lead waiting "Checkpoint 1: your go on C1-C4"' }))
  expect(await ui.find({ type: 'Text', text: /^Checkpoint 1$/ })).toBeTruthy()
  expect(await ui.find({ type: 'Text', text: /your turn · Refine/ })).toBeTruthy()
  expect(await ui.find({ type: 'Text', text: /^your go on C1-C4$/ })).toBeTruthy()
  await ui.unmount()
})

test('a role\'s call shows its name and, once done, its verdict from the journal', async ($, on) => {
  const events = [...JOURNAL, { ts: '2026-11-17T10:30:00+01:00', key: 'ACME-1', phase: 'review', who: 'reviewer', state: 'done',
    note: 'C3 untested on a shared token', agent_id: 'r1', auto: true, verdict: 'changes-requested' }]
  on('state.get', (_, e: any) => {
    if (e.key === 'snapshot') return { value: { value: { shape: 'snapshot-2', value: { dir: '/a/subjects/ACME-1', key: 'ACME-1', events, at: 0, epic: null } }, version: 1 } }
    return { value: { value: undefined, version: 0 } }
  })
  const ui = await $.ui.mount(TOOL('Agent', { subagent_type: 'quorum:reviewer', description: 'review', prompt: '…' }, { output: { agentId: 'r1', content: [] } }))
  expect(await ui.find({ type: 'Text', text: /reviewer/ })).toBeTruthy()
  expect(await ui.find({ type: 'Text', text: /changes requested/ })).toBeTruthy()
  await ui.unmount()
})

test('a role\'s call is one row of its own, and the engine\'s row once expanded', async ($, on) => {
  on('state.get', () => ({ value: { value: undefined, version: 0 } }))
  on('ui.render', { component: 'ToolUse' }, (t, e: any) => { const { Text } = t.ui.resolve(e); return <Text>engine row</Text> })
  const input = { subagent_type: 'quorum:analyst', description: 'Refine ACME-1', prompt: '…', model: 'haiku' }
  const compact = await $.ui.mount(TOOL('Agent', input, { isRunning: true }))
  expect(await compact.find({ type: 'Text', text: /engine row/ })).toBeFalsy()
  expect(await compact.find({ type: 'Text', text: /^analyst$/ })).toBeTruthy()
  expect(await compact.find({ type: 'Text', text: /Refine ACME-1/ })).toBeTruthy()
  expect(await compact.find({ type: 'Text', text: /working…/ })).toBeTruthy()
  await compact.unmount()
  const expanded = await $.ui.mount(TOOL('Agent', input, { isExpanded: true }))
  expect(await expanded.find({ type: 'Text', text: /engine row/ })).toBeTruthy()
  await expanded.unmount()
})

test('other tool rows are left alone', async ($, on) => {
  on('state.get', () => ({ value: { value: undefined, version: 0 } }))
  const ui = await $.ui.mount(TOOL('Bash', { command: 'ls -la' }))
  expect(await ui.find({ type: 'Text', text: /lead re-runs/ })).toBeFalsy()
  await ui.unmount()
})

test('a group holding the lead\'s archive calls unfolds into rows', async ($, on) => {
  on('state.get', () => ({ value: { value: undefined, version: 0 } }))
  let seen: boolean | undefined
  on('ui.render', { component: 'ToolGroup' }, (t, e: any) => { seen = e.props.isExpanded; const { Text } = t.ui.resolve(e); return <Text>group</Text> })
  const ui = await $.ui.mount({ plugin: 'quorum-panel', component: 'ToolGroup', requestId: 'g1', surface: 'terminal',
    props: { calls: [{ tool: 'Bash', input: { command: 'python3 archive.py check ACME-1 "unit" "7/7" --ok' }, isRunning: false }], isActive: false, isExpanded: false } } as any)
  expect(seen).toBe(true)
  await ui.unmount()
})

test('roles launched together unfold, each into its own row', async ($, on) => {
  on('state.get', () => ({ value: { value: undefined, version: 0 } }))
  let seen: boolean | undefined
  on('ui.render', { component: 'ToolGroup' }, (t, e: any) => { seen = e.props.isExpanded; const { Text } = t.ui.resolve(e); return <Text>group</Text> })
  const ui = await $.ui.mount({ plugin: 'quorum-panel', component: 'ToolGroup', requestId: 'g2', surface: 'terminal',
    props: { calls: [{ tool: 'Agent', input: { subagent_type: 'quorum:backend', description: 'Build C1-C3' }, isRunning: true },
      { tool: 'Agent', input: { subagent_type: 'quorum:frontend', description: 'Build C4' }, isRunning: true }], isActive: true, isExpanded: false } } as any)
  expect(seen).toBe(true)
  await ui.unmount()
})

test('a running role turns like Claude Code\'s spinner in the pane', async ($, on) => {
  on('state.get', (_, e: any) => {
    if (e.key === 'snapshot') return { value: { value: { shape: 'snapshot-2', value: { dir: '/a/subjects/ACME-1', key: 'ACME-1', events: JOURNAL, at: Date.parse('2026-11-17T10:21:00+01:00'), epic: null } }, version: 1 } }
    if (e.key === 'frame') return { value: { value: { shape: 'frame-1', value: 4 }, version: 1 } }
    return { value: { value: undefined, version: 0 } }
  })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect((await ui.find({ type: 'Button', text: /backend/ }))?.text.startsWith(`${SPIN[4]} `)).toBe(true)
  await ui.unmount()
})

test('the journal keeps phases, your answers and the end, in words', () => {
  const v = analyse(JOURNAL)
  // Role starts and ends, checks and the wait on screen are shown elsewhere.
  expect(v.recent.map(journalLabel)).toEqual(['Frame started', 'Build started'])
  expect(journalLabel({ ts: '', key: 'ACME-1', phase: 'refine', who: 'you', state: 'done', note: 'go' })).toBe('you')
  expect(journalLabel({ ts: '', key: 'ACME-1', phase: 'ship', who: 'lead', state: 'done', note: 'ticket closed' })).toBe('')
})

test('a role\'s row in the pane carries its verdict, and a role that will not end is lost', async ($, on) => {
  const events = [...JOURNAL.slice(0, 2),
    { ts: '2026-11-17T10:02:00+01:00', key: 'ACME-1', phase: 'review', who: 'reviewer', state: 'start', note: '', agent_id: 'r1', auto: true },
    { ts: '2026-11-17T10:05:00+01:00', key: 'ACME-1', phase: 'review', who: 'reviewer', state: 'done', note: 'C3 untested. More.', agent_id: 'r1', auto: true, verdict: 'changes-requested' },
    { ts: '2026-11-17T10:06:00+01:00', key: 'ACME-1', phase: 'review', who: 'tester', state: 'start', note: '', agent_id: 't9', auto: true }]
  on('agent.list', () => ({ value: [] }))
  on('state.get', (_: unknown, e: any) => {
    if (e.key === 'snapshot') return { value: { value: { shape: 'snapshot-2', value: { dir: '/a/subjects/ACME-1', key: 'ACME-1', events, at: Date.parse('2026-11-17T10:21:00+01:00'), epic: null } }, version: 1 } }
    return { value: { value: undefined, version: 0 } }
  })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect((await ui.find({ type: 'Button', text: /reviewer/ }))?.text).toMatch(/^✗ reviewer +C3 untested /)
  expect((await ui.find({ type: 'Button', text: /tester/ }))?.text).toMatch(/^✗ tester +ended with no report/)
  await ui.unmount()
  const role = analyse(events).roles.find(r => r.name === 'tester')!
  expect(lost(role, null, role.start + 999, false)).toBe(false)
  expect(lost(role, new Map([['t9', { description: '', status: 'running' }]]), role.start + 999, false)).toBe(false)
  expect(lost(role, new Map(), role.start + 999, false)).toBe(true)
})

test('checks take one line each and fold to a count', async ($, on) => {
  const events = [...JOURNAL, { ts: '2026-11-17T10:16:00+01:00', key: 'ACME-1', phase: 'dev', who: 'lead', state: 'check', note: 'lint: 2 errors', ok: false }]
  on('state.get', (_: unknown, e: any) => {
    if (e.key === 'snapshot') return { value: { value: { shape: 'snapshot-2', value: { dir: '/a/subjects/ACME-1', key: 'ACME-1', events, at: Date.parse('2026-11-17T10:21:00+01:00'), epic: null } }, version: 1 } }
    if (e.key === 'sections') return { value: { value: { shape: 'sections-1', value: { roles: true, checks: false, journal: true } }, version: 1 } }
    return { value: { value: undefined, version: 0 } }
  })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect((await ui.find({ type: 'Button', text: /LEAD'S CHECKS/ }))?.text).toMatch(/1 ✓ 1 ✗$/)
  await ui.unmount()
})

test('chat rows: the key reads #n, the session key leaves descriptions, a checkpoint lists its items', async ($, on) => {
  expect(shortKey('42')).toBe('#42')
  expect(shortKey('ACME-1')).toBe('ACME-1')
  expect(withoutKey('Refine #42', '42')).toBe('Refine')
  expect(withoutKey('Tests for #42', '42')).toBe('Tests')
  expect(withoutKey('Review ACME-1, loop 2', 'ACME-1')).toBe('Review, loop 2')
  expect(items(['refine', 'lead', 'waiting', 'Checkpoint 1: go', '--item', 'C1 export', '--item', 'C2 order'])).toEqual(['C1 export', 'C2 order'])
  on('state.get', () => ({ value: { value: undefined, version: 0 } }))
  const ui = await $.ui.mount(TOOL('Bash', { command: 'python3 archive.py event ACME-1 refine lead waiting "Checkpoint 1: your go" --item "C1 export as Markdown"' }))
  expect(await ui.find({ type: 'Text', text: /^C1 export as Markdown$/ })).toBeTruthy()
  await ui.unmount()
})

test('an abandoned ticket does not read as shipped', async ($, on) => {
  const events = [...JOURNAL, { ts: '2026-11-17T10:30:00+01:00', key: 'ACME-1', phase: 'dev', who: 'lead', state: 'done', note: 'ticket abandoned: duplicate' }]
  on('state.get', (_: unknown, e: any) => {
    if (e.key === 'snapshot') return { value: { value: { shape: 'snapshot-2', value: { dir: '/a/subjects/ACME-1', key: 'ACME-1', events, at: 0, epic: null } }, version: 1 } }
    return { value: { value: undefined, version: 0 } }
  })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect((await ui.find({ type: 'Text', text: /^◆ quorum/ }))?.text).toMatch(/● abandoned$/)
  expect(await ui.find({ type: 'Text', text: /Abandoned · 30 min/ })).toBeTruthy()
  await ui.unmount()
})
