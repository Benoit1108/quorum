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
  /** A role's full report and the brief the lead gave it, relative to the subject directory. */
  report?: string
  brief?: string
  /** A role's verdict line (approved, changes-requested, red…), `missing` when it wrote none. */
  verdict?: string
  /** What a checkpoint asks to approve, one line each (`archive.py event … --item`). */
  items?: string[]
}

/** One ticket of an epic as the pane shows it: its entry in the epic, its own subject and journal. */
export type Child = {
  key: string
  order: number
  status: string
  title: string
  phase: string
  /** What its session waits for (a question, a permission), or null. */
  waiting: string | null
  /** Roles running in its session now. */
  running: string[]
  session: string
  mr: string
}

/** An epic attached to the session: its title and its tickets in order. */
export type Epic = { title: string; children: Child[] }

/** What the pane read last: the subject directory attached to the session, its events, the epic it is, and its title. */
export type Snapshot = { dir: string | null; key: string | null; events: Event[]; at: number; epic: Epic | null; title?: string }

/** Folded or unfolded sections. */
export type Sections = { roles: boolean; checks: boolean; journal: boolean; tickets?: boolean }

declare module 'claude-code' {
  interface PluginState {
    'quorum-panel': {
      snapshot: Shaped<Snapshot>
      sections: Shaped<Sections>
      unfolded: Shaped<string | null>
      autoOpened: Shaped<string | null>
      /** The one check or journal entry shown in full; the others keep two lines. */
      entry: Shaped<string | null>
      /** Colour per role, from the pack (`panel.colors`) over the defaults: a theme key, a name or #hex. */
      colors: Shaped<Record<string, string>>
      /** The running role's spinner frame, moved on only while a role runs. */
      frame: Shaped<number>
      /** False when the pack asks for no motion (`panel.spinner: false`): a still ● for a running role. */
      motion: Shaped<boolean>
    }
  }
}
