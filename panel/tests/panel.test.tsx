import { expect, test } from 'claude-code/testing'

import { analyse, card, child, parse } from '../hooks/register'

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
    if (e.key === 'snapshot') return { value: { value: { shape: 'snapshot-2', value: { dir: '/a/subjects/ACME-1', key: 'ACME-1', events: JOURNAL, at: Date.parse('2026-11-17T10:21:00+01:00'), epic: null } }, version: 1 } }
    return { value: { value: undefined, version: 0 } }
  })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect((await ui.find({ type: 'Text', text: /^ACME-1 / }))?.text).toContain('3/6')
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
  expect(await ui.find({ type: 'Text', text: /claude attach "quorum ACME-102"/ })).toBeTruthy()
  expect(await ui.find({ type: 'Text', text: /claude attach "quorum ACME-101"/ })).toBeFalsy()
  await ui.unmount()
})
