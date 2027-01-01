export type Topic = string | null

/** One field of a snapshot, as describe_fields.py saved it, cut to one line. */
export type FieldSummary = { name: string; role: string; detail: string }

export type MeasureSummary = { statistic: string; unit: string; range: string }

/** A dataset's reuse terms, from source.json `licence` (see opendata-research §2.2). */
export type LicenceSummary = {
  /** e.g. "CC BY 4.0", or "none stated" when the publisher gives no terms. */
  name: string
  attribution?: string
  requires?: string
  restrictions?: string
  /** Date the terms were last checked. */
  checked?: string
}

/** What the pane shows of one data/<topic>/<folder>/source.json. */
export type Dataset = {
  folder: string
  source: string
  id: string
  title: string
  publisher?: string
  landingPage?: string
  units?: string
  licence?: LicenceSummary
  notes?: string
  filter?: string
  snapshotCount: number
  latest?: {
    file?: string
    fetchedAt?: string
    upstreamUpdated?: string
    latestPeriod?: string
    rows?: number
  }
  fields: FieldSummary[]
  measures: MeasureSummary[]
  /** The source.json could not be read or parsed. */
  error?: string
}

/** The datasets of one topic, read from their source.json files. */
export type TopicDatasets = { topic: Topic; list: Dataset[] }

/** What the pane shows of one data/<topic>/dashboard-<name>/ folder. */
export type Dashboard = {
  folder: string
  /** Absolute path of the folder, for file:// links. */
  dir: string
  title: string
  pageVersion?: number
  savedAt?: string
  artifactUrl?: string
  /** e.g. "deleted 2026-11-20", from dashboard.json. */
  artifactStatus?: string
  /** Address of the copy on the web (GitHub Pages), from dashboard.json `published.url` (publish-dashboard skill). */
  publishedUrl?: string
  /** `published.published_at`: date the web copy was published. */
  publishedAt?: string
  /** `published.page_version`: page version of the web copy, to spot a newer local page. */
  publishedVersion?: number
  /** `published.commit`: the public-branch commit that published it; its time clears the ● mark. */
  publishedCommit?: string
  /** When and why it was retired (dashboard.json `retired`, save-dashboard skill): kept as a record, replaced by another. */
  retired?: string
  /** Dataset ids the page loads (dashboard.json `datasets` keys). */
  datasets: string[]
  /** Dataset folders of this topic its data is derived from (`derived_from`). */
  sources: string[]
  /** ids of the page's header and sections, in page order (index.html). */
  sections: string[]
  hasStandalone: boolean
  /**
   * Files in the folder modified since this session started (page, data, dashboard.json, standalone.html), newest
   * first: the dashboard was updated this session, however the files were written. Absent when none were.
   */
  changedFiles?: string[]
  /** Modification time (ms since the epoch) of the newest of `changedFiles`. */
  changedAt?: number
  /** dashboard.json could not be read or parsed. */
  error?: string
}

/** The dashboards of one topic. */
export type TopicDashboards = { topic: Topic; list: Dashboard[] }

/** Per topic, per dashboard folder: when it was last published this session (ms since the epoch). */
export type ClearedAt = { [topic: string]: { [folder: string]: number } }

/** Which tab of the pane is shown. */
export type PaneTab = 'datasets' | 'dashboards'

/** Which dashboards the Dashboards tab lists: local only, on the web (public), retired. */
export type BoardFilter = { local: boolean; public: boolean; retired: boolean }

declare module 'claude-code' {
  interface PluginState {
    'opendata-mod': {
      topic: Topic
      datasets: Shaped<TopicDatasets>
      dashboards: Shaped<TopicDashboards>
      /** The pane's tab; back to datasets when the topic changes. */
      tab: PaneTab
      /** The Dashboards tab's filters; local and public on, retired off, at first. */
      boardFilter: Shaped<BoardFilter>
      /** Dataset folders touched this session, per topic. */
      used: Shaped<Record<string, string[]>>
      /** `<topic>/<folder>` whose open/closed state the person flipped. */
      toggled: Shaped<string[]>
      /**
       * When each dashboard was last published this session (ms since the epoch), per topic and folder:
       * only files modified after it mark the dashboard changed again.
       */
      cleared: Shaped<ClearedAt>
    }
  }
}
