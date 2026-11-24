/** One line of subjects/<KEY>/journal.jsonl (scripts/archive.py, scripts/journal.py). */
export type Event = {
  ts: string
  key: string
  phase: string
  who: string
  state: string
  note: string
  ok?: boolean
  agent_id?: string
  duration_s?: number | null
  model?: string
  auto?: boolean
}

/** What the pane read last: the subject directory attached to the session and its events. */
export type Snapshot = { dir: string | null; key: string | null; events: Event[]; at: number }

/** Folded or unfolded sections. */
export type Sections = { roles: boolean; checks: boolean; journal: boolean }

declare module 'claude-code' {
  interface PluginState {
    'quorum-panel': {
      snapshot: Shaped<Snapshot>
      sections: Shaped<Sections>
      unfolded: Shaped<string | null>
      autoOpened: Shaped<string | null>
    }
  }
}
