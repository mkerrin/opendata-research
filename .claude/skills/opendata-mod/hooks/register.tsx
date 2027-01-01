import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

import type {
  BoardFilter,
  Dashboard,
  Dataset,
  FieldSummary,
  LicenceSummary,
  MeasureSummary,
  PaneTab,
  Topic,
  TopicDashboards,
  TopicDatasets,
} from '../types'

const PANE = 'research-datasets'
const PANE_TITLE = 'Datasets'

const topic = atom({ plugin: 'opendata-mod', key: 'topic' } as const, null)
// Change a tag when that value's fields change: it declines what an earlier
// version stored, which outlives a reload.
const datasets = atom(
  { plugin: 'opendata-mod', key: 'datasets' } as const,
  { topic: null, list: [] },
  { shape: 'datasets-1' },
)
const dashboards = atom(
  { plugin: 'opendata-mod', key: 'dashboards' } as const,
  { topic: null, list: [] },
  { shape: 'dashboards-2' },
)
const tab = atom({ plugin: 'opendata-mod', key: 'tab' } as const, 'datasets' as PaneTab)
const boardFilter = atom(
  { plugin: 'opendata-mod', key: 'boardFilter' } as const,
  { local: true, public: true, retired: false } as BoardFilter,
  { shape: 'board-filter-1' },
)
const used = atom({ plugin: 'opendata-mod', key: 'used' } as const, {}, {
  shape: 'used-1',
})
const toggled = atom({ plugin: 'opendata-mod', key: 'toggled' } as const, [], {
  shape: 'toggled-1',
})
const cleared = atom({ plugin: 'opendata-mod', key: 'cleared' } as const, {}, {
  shape: 'cleared-1',
})

// data/<topic>/... at the workspace root: relative (data/x/) or absolute under
// the root found from the session's folder (<root>/data/x/), whatever the
// clone is called. Skips flat files in data/ and nested data/ folders such as
// data-gov-ie-mcp/data/. The optional second segment is the dataset folder
// (cso-HSM14/, dgi-<name>/, ...).
const escapeRe = (text: string) => text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')

const topicPath = (root: string | null) =>
  new RegExp(
    `(?:^|[\\s"'=]${root === null ? '' : `|${escapeRe(root)}/`})` +
      'data/([a-z0-9][a-z0-9-]*)/(?:([A-Za-z0-9][\\w.-]*)/)?',
    'g',
  )

const ARG_KEYS = ['file_path', 'path', 'command', 'notebook_path']

const MAX_CATEGORIES = 4
const MAX_TEXT = 240

/** The licence name on a dataset's one-line summary, before it is clipped. */
const MAX_LICENCE = 40

// Drawn among the footer's mode labels on its right (SessionMode), not as a
// status entry, which the engine draws on the left as "opendata-mod: ...".
const label = (name: Topic) =>
  name === null ? undefined : `Researching: ${name}`

type Found = { topic: string; folders: string[] }

/** The first topic the call names, and every dataset folder under it. */
export const findTopic = (
  args: Record<string, unknown>,
  root: string | null = null,
): Found | null => {
  const pattern = topicPath(root)

  for (const key of ARG_KEYS) {
    const value = args[key]

    if (typeof value !== 'string') {
      continue
    }

    let found: Found | null = null

    for (const match of value.matchAll(pattern)) {
      const name = match[1]

      if (name === undefined) {
        continue
      }

      found ??= { topic: name, folders: [] }

      if (name === found.topic && match[2] !== undefined) {
        found.folders.push(match[2])
      }
    }

    if (found !== null) {
      return found
    }
  }

  return null
}

// ---------------------------------------------------------------- reading

const str = (value: unknown) =>
  typeof value === 'string' && value.trim() !== '' ? value.trim() : undefined

const num = (value: unknown) =>
  typeof value === 'number' && Number.isFinite(value) ? value : undefined

const clip = (text: string | undefined, max = MAX_TEXT) =>
  text === undefined || text.length <= max ? text : `${text.slice(0, max - 1)}…`

const fmt = (value: number | undefined) =>
  value === undefined ? '?' : value.toLocaleString('en-IE')

const asRecord = (value: unknown): Record<string, unknown> =>
  typeof value === 'object' && value !== null && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : {}

const asList = (value: unknown): unknown[] => (Array.isArray(value) ? value : [])

const describeField = (raw: unknown): FieldSummary => {
  const f = asRecord(raw)
  const role = str(f.role) ?? 'field'
  const distinct = num(f.distinct)
  const parts: string[] = []

  if (role === 'time') {
    const frequency = str(f.frequency)
    const first = str(f.first)
    const last = str(f.last)

    if (frequency !== undefined) parts.push(frequency)
    if (first !== undefined || last !== undefined) {
      parts.push(`${first ?? '?'} – ${last ?? '?'}`)
    }
    if (distinct !== undefined) parts.push(`${fmt(distinct)} periods`)
  } else if (num(f.min) !== undefined || num(f.max) !== undefined) {
    parts.push(`${fmt(num(f.min))} – ${fmt(num(f.max))}`)
    if (distinct !== undefined) parts.push(`${fmt(distinct)} distinct`)
  } else {
    const categories = asList(f.categories).filter(
      (c): c is string => typeof c === 'string',
    )

    if (categories.length > 0) {
      const shown = categories.slice(0, MAX_CATEGORIES).map(c => clip(c, 40))
      const more = (distinct ?? categories.length) - shown.length
      parts.push(`${fmt(distinct ?? categories.length)}: ${shown.join(', ')}${more > 0 ? `, +${fmt(more)}` : ''}`)
    } else if (distinct !== undefined) {
      parts.push(`${fmt(distinct)} distinct`)
    }
  }

  const blanks = num(f.blanks)

  if (blanks !== undefined && blanks > 0) parts.push(`${fmt(blanks)} blank`)

  return { name: str(f.name) ?? '?', role, detail: parts.join(' · ') }
}

const describeMeasure = (raw: unknown): MeasureSummary => {
  const m = asRecord(raw)

  return {
    statistic: str(m.statistic) ?? '?',
    unit: str(m.unit) ?? '',
    range: `${fmt(num(m.min))} – ${fmt(num(m.max))}`,
  }
}

/** source.json `licence`: an object (name, attribution, ...), or a bare name in older files. Its url and policy are not shown. */
const describeLicence = (raw: unknown): LicenceSummary | undefined => {
  const plain = str(raw)

  if (plain !== undefined) return { name: clip(plain) ?? plain }

  const l = asRecord(raw)
  const name = str(l.name)

  if (name === undefined) return undefined

  return {
    name: clip(name) ?? name,
    attribution: clip(str(l.attribution)),
    requires: clip(str(l.requires)),
    restrictions: clip(str(l.restrictions)),
    checked: str(l.checked),
  }
}

/** One source.json as the pane shows it. */
export const summarise = (folder: string, text: string): Dataset => {
  const d = asRecord(JSON.parse(text))
  const snapshots = asList(d.snapshots).map(asRecord)
  const last = snapshots.at(-1)

  return {
    folder,
    source: str(d.source) ?? folder.split('-')[0] ?? '?',
    id: str(d.id) ?? folder,
    title: str(d.title) ?? folder,
    publisher: str(d.publisher),
    landingPage: str(d.landing_page),
    units: str(d.units),
    licence: describeLicence(d.licence),
    notes: clip(str(d.notes) ?? str(d.download_note)),
    filter: clip(str(d.filter) ?? str(d.slice)),
    snapshotCount: snapshots.length,
    latest:
      last === undefined
        ? undefined
        : {
            file: str(last.file) ?? str(last.folder),
            fetchedAt: str(last.fetched_at)?.slice(0, 10),
            upstreamUpdated: str(last.upstream_updated),
            latestPeriod: str(last.latest_period),
            rows: num(last.rows),
          },
    fields: asList(d.fields).map(describeField),
    measures: asList(d.measures).map(describeMeasure),
  }
}

const roots = new Map<string, string>()

/**
 * The workspace root: the session's folder or the nearest folder above it
 * that holds a data/ folder. Cached per session folder once found.
 */
const workspaceRoot = async ($: EngineInterface): Promise<string | null> => {
  const cwd = (await $.session.cwd()).replace(/\/+$/, '')
  const known = roots.get(cwd)

  if (known !== undefined) {
    return known
  }

  let dir = cwd

  for (let depth = 0; depth < 8 && dir !== ''; depth++) {
    if (await $.fs.exists(`${dir}/data`)) {
      roots.set(cwd, dir)
      return dir
    }

    dir = dir.slice(0, dir.lastIndexOf('/'))
  }

  return null
}

/** data/<name>/ under the session's folder or the nearest folder above it. */
const topicDir = async ($: EngineInterface, name: string) => {
  let dir = (await $.session.cwd()).replace(/\/+$/, '')

  for (let depth = 0; depth < 8 && dir !== ''; depth++) {
    const candidate = `${dir}/data/${name}`

    if (await $.fs.exists(candidate)) {
      return candidate
    }

    dir = dir.slice(0, dir.lastIndexOf('/'))
  }

  return null
}

const loadDatasets = async (
  $: EngineInterface,
  name: string,
): Promise<TopicDatasets> => {
  const dir = await topicDir($, name)

  if (dir === null) {
    return { topic: name, list: [] }
  }

  const entries = await $.fs.list(dir)
  const folders = entries
    .filter(entry => entry.kind === 'dir' && !entry.name.startsWith('dashboard-'))
    .map(entry => entry.name)
    .sort()

  const list = await Promise.all(
    folders.map(async folder => {
      const path = `${dir}/${folder}/source.json`

      if (!(await $.fs.exists(path))) {
        return null
      }

      try {
        return summarise(folder, await $.fs.read(path))
      } catch (error) {
        return {
          folder,
          source: '?',
          id: folder,
          title: folder,
          snapshotCount: 0,
          fields: [],
          measures: [],
          error: `source.json unreadable: ${String(error)}`,
        } satisfies Dataset
      }
    }),
  )

  return { topic: name, list: list.filter(d => d !== null) }
}

const SECTION_ID = /<(?:header|section)\b[^>]*\bid="([^"]+)"/g
const DERIVED_FOLDER = /(?:^|[\s,(])\.\.\/([A-Za-z0-9][\w.-]*)\//g

/** One dashboard-<name>/ folder: its dashboard.json, index.html sections and standalone.html. */
export const summariseDashboard = (
  folder: string,
  dir: string,
  json: string | null,
  html: string | null,
  hasStandalone: boolean,
): Dashboard => {
  const base: Dashboard = {
    folder,
    dir,
    title: folder.replace(/^dashboard-/, '').replace(/-/g, ' '),
    datasets: [],
    sources: [],
    sections: html === null ? [] : [...html.matchAll(SECTION_ID)].map(m => m[1] ?? '').filter(Boolean),
    hasStandalone,
  }

  if (json === null) {
    return { ...base, error: 'no dashboard.json' }
  }

  try {
    const d = asRecord(JSON.parse(json))
    const sets = asRecord(d.datasets)
    const sources = new Set<string>()

    // derived_from is a string ("../cso-X/2026-01-01.csv, ...") or a list of them.
    for (const value of Object.values(sets)) {
      const from = asRecord(value).derived_from
      const texts = (Array.isArray(from) ? from : [from]).filter((t): t is string => typeof t === 'string')

      for (const text of texts) {
        for (const m of text.matchAll(DERIVED_FOLDER)) {
          if (m[1] !== undefined) sources.add(m[1])
        }
      }
    }

    return {
      ...base,
      title: str(d.title) ?? base.title,
      pageVersion: num(d.page_version),
      savedAt: str(d.saved_at),
      artifactUrl: str(d.artifact_url),
      artifactStatus: str(d.artifact_status),
      publishedUrl: str(asRecord(d.published).url),
      publishedAt: str(asRecord(d.published).published_at),
      publishedVersion: num(asRecord(d.published).page_version),
      publishedCommit: str(asRecord(d.published).commit),
      retired: str(d.retired),
      datasets: Object.keys(sets),
      sources: [...sources].sort(),
    }
  } catch (error) {
    return { ...base, error: `dashboard.json unreadable: ${String(error)}` }
  }
}

const readIf = async ($: EngineInterface, path: string) =>
  (await $.fs.exists(path)) ? $.fs.read(path) : null

let startedAt: number | null | undefined

/** When this session started (ms since the epoch), or null when the engine can't say: then nothing is marked updated. */
const sessionStart = async ($: EngineInterface): Promise<number | null> => {
  if (startedAt === undefined) {
    try {
      const at = (await $.session.usage()).startedAt
      startedAt = typeof at === 'number' && at > 0 ? at : null
    } catch {
      startedAt = null
    }
  }

  return startedAt
}

type Entry = { name: string; kind: string; mtimeMs: number }

/**
 * The dashboards a shell command publishes with publish-dashboard's script, as `{ topic, folder }`: each
 * `publish_dashboard.py [...]data/<topic>/dashboard-<name>` run that is not a `--dry-run`. Commands
 * chained with `&&`, `;`, `|` or new lines are read one by one.
 */
export const publishedBoards = (command: string): { topic: string; folder: string }[] =>
  command
    .split(/&&|\|\||;|\||\n/)
    .filter(part => /publish_dashboard\.py/.test(part) && !/--dry-run\b/.test(part))
    .flatMap(part => {
      const m = part.match(/publish_dashboard\.py\s+(?:\S*\/)?data\/([^/\s]+)\/(dashboard-[^/\s'"]+)/)
      return m?.[1] !== undefined && m[2] !== undefined ? [{ topic: m[1], folder: m[2] }] : []
    })

/** The folder's files modified at or after `since`, newest first. */
export const changedSince = (entries: readonly Entry[], since: number): Entry[] =>
  entries
    .filter(entry => entry.kind === 'file' && entry.mtimeMs >= since)
    .sort((a, b) => b.mtimeMs - a.mtimeMs)

/** The web copy is the local page version. */
const isPublishedCurrent = (b: Dashboard) => b.publishedVersion !== undefined && b.publishedVersion === b.pageVersion

/** Commit times already read from git (ms since the epoch): a commit's time never changes. */
const commitTimes = new Map<string, number>()

/**
 * When each up-to-date published dashboard was published: the time of the commit its dashboard.json
 * records, read from git, so it holds however it was published (a loop, a script, another session).
 * Folders with no commit, or one git here doesn't know, are left out.
 */
const publishTimes = async ($: EngineInterface, dir: string, boards: readonly Dashboard[]) => {
  const commits = new Map(
    boards
      .filter(isPublishedCurrent)
      .flatMap(b => (b.publishedCommit !== undefined && /^[0-9a-f]{7,64}$/.test(b.publishedCommit) ? [[b.folder, b.publishedCommit] as const] : [])),
  )
  const unknown = [...new Set(commits.values())].filter(c => !commitTimes.has(c))

  if (unknown.length > 0) {
    try {
      const { exitCode, stdout } = await $.process.run(
        ['git', '-C', dir, 'log', '--no-walk', '--ignore-missing', '--format=%H %ct', ...unknown],
        { timeoutMs: 5000 },
      )

      for (const line of exitCode === 0 ? stdout.split('\n') : []) {
        const [hash, seconds] = line.trim().split(' ')
        const commit = unknown.find(c => hash?.startsWith(c))
        if (commit !== undefined && Number(seconds) > 0) commitTimes.set(commit, Number(seconds) * 1000)
      }
    } catch {
      // no git, or not a checkout: only the publish commands this session runs clear marks
    }
  }

  return new Map([...commits].flatMap(([folder, c]) => {
    const at = commitTimes.get(c)
    return at === undefined ? [] : [[folder, at] as const]
  }))
}

/** Clears dashboards' ● marks as of `at`: out of the used list, and only later file changes count. */
const clearMarks = async ($: EngineInterface, name: string, at: Record<string, number>) => {
  const folders = Object.keys(at)

  if (folders.length === 0) {
    return
  }

  await update($, cleared, map => ({ ...map, [name]: { ...(map[name] ?? {}), ...at } }))
  await update($, used, map => {
    const had = map[name] ?? []
    const kept = had.filter(f => !folders.includes(f))
    return kept.length === had.length ? map : { ...map, [name]: kept }
  })
}

const loadDashboards = async (
  $: EngineInterface,
  name: string,
): Promise<TopicDashboards> => {
  const dir = await topicDir($, name)

  if (dir === null) {
    return { topic: name, list: [] }
  }

  const folders = (await $.fs.list(dir))
    .filter(entry => entry.kind === 'dir' && entry.name.startsWith('dashboard-'))
    .map(entry => entry.name)
    .sort()

  const started = await sessionStart($)
  const clearedHere = (await read($, cleared))[name] ?? {}
  const loaded = await Promise.all(
    folders.map(async folder => {
      const at = `${dir}/${folder}`
      const [json, html, hasStandalone, entries] = await Promise.all([
        readIf($, `${at}/dashboard.json`).catch(() => null),
        readIf($, `${at}/index.html`).catch(() => null),
        $.fs.exists(`${at}/standalone.html`).catch(() => false),
        started === null ? Promise.resolve([]) : $.fs.list(at).catch(() => []),
      ])
      return { board: summariseDashboard(folder, at, json, html, hasStandalone), entries }
    }),
  )

  if (started === null) {
    return { topic: name, list: loaded.map(r => r.board) }
  }

  // A publish since the session started clears the mark, once: only files written after it count, and a
  // later tool call can mark the folder used again.
  const times = await publishTimes($, dir, loaded.map(r => r.board))
  const fresh = Object.fromEntries(
    [...times].filter(([folder, at]) => at > Math.max(started, clearedHere[folder] ?? 0)),
  )
  await clearMarks($, name, fresh)

  const list = loaded.map(({ board, entries }) => {
    const since = Math.max(started, clearedHere[board.folder] ?? 0, fresh[board.folder] ?? 0)
    const changed = changedSince(entries, since)

    return changed.length === 0
      ? board
      : { ...board, changedFiles: changed.map(f => f.name), changedAt: changed[0]?.mtimeMs }
  })

  return { topic: name, list }
}

/** Opens a local file in the default browser: xdg-open (Linux), else open (macOS). */
const openInBrowser = async ($: EngineInterface, path: string) => {
  for (const argv of [['xdg-open', path], ['open', path]]) {
    try {
      const { exitCode } = await $.process.run(argv, { timeoutMs: 15000 })
      if (exitCode === 0) return
    } catch {
      // not on this system: try the next opener
    }
  }

  $.ui.toast(`Could not open ${path} in a browser`)
}

/**
 * After a publish command: each dashboard whose dashboard.json now records the local page version as
 * published loses its ● mark, even when the publish made no new commit. Its folder leaves the used list, and only files modified after
 * the publish started mark it changed again (the script keeps dashboard.json's modification time).
 */
const clearPublished = async ($: EngineInterface, name: string, folders: string[], at: number) => {
  const dir = await topicDir($, name)

  if (dir === null) {
    return
  }

  const done: string[] = []

  for (const folder of folders) {
    const json = await readIf($, `${dir}/${folder}/dashboard.json`).catch(() => null)
    const board = summariseDashboard(folder, `${dir}/${folder}`, json, null, false)

    if (isPublishedCurrent(board)) {
      done.push(folder)
    }
  }

  await clearMarks($, name, Object.fromEntries(done.map(f => [f, at])))
}

const refresh = async ($: EngineInterface, name: string) => {
  const [loaded, boards] = await Promise.all([
    loadDatasets($, name).catch(() => ({ topic: name, list: [] })),
    loadDashboards($, name).catch(() => ({ topic: name, list: [] })),
  ])

  await update($, datasets, () => loaded)
  await update($, dashboards, () => boards)
}

// ---------------------------------------------------------------- the pane

const SOURCE_NAMES: Record<string, string> = {
  cso: 'CSO',
  dgi: 'data.gov.ie',
  eurostat: 'Eurostat',
}

/** housing-supply -> Housing supply */
const topicTitle = (name: string) => {
  const words = name.replace(/-/g, ' ')
  return words.charAt(0).toUpperCase() + words.slice(1)
}

const ROLE_ORDER = ['statistic', 'time', 'dimension', 'unit', 'measure']

const byRole = (a: FieldSummary, b: FieldSummary) => {
  const rank = (f: FieldSummary) => {
    const i = ROLE_ORDER.indexOf(f.role)
    return i === -1 ? ROLE_ORDER.length : i
  }
  return rank(a) - rank(b)
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    const current = await read($, topic)
    // Clear the status entry an earlier version set: the label is on the right now.
    $.ui.status(undefined)
    await $.command.register({
      name: 'datasets',
      description: 'Show the datasets of the current research topic in a side pane',
    })

    if (current !== null) {
      await refresh($, current)
    }

    return next(e)
  })

  on('command.run', { command: 'datasets' }, async $ => {
    const current = await read($, topic)

    if (current !== null) {
      await refresh($, current)
    }

    await $.ui.open({ id: PANE, title: PANE_TITLE, backgroundColor: 'transparent' })

    return { text: current === null ? 'Datasets pane opened (no topic yet).' : `Datasets pane opened for ${current}.` }
  })

  on('tool.call', async ($, e, next) => {
    const root = await workspaceRoot($).catch(() => null)
    const found = findTopic(e as unknown as Record<string, unknown>, root)

    if (found === null) {
      return next(e)
    }

    const isNew = found.topic !== (await read($, topic))

    if (isNew) {
      await update($, topic, () => found.topic)
      await update($, tab, () => 'datasets')
    }

    if (found.folders.length > 0) {
      await update($, used, map => {
        const had = map[found.topic] ?? []
        const added = found.folders.filter(f => !had.includes(f))
        return added.length === 0 ? map : { ...map, [found.topic]: [...had, ...added] }
      })
    }

    if (isNew) {
      await refresh($, found.topic)
      void $.ui.open({ id: PANE, title: PANE_TITLE, backgroundColor: 'transparent' })
    }

    // The call may have written a snapshot or a source.json: read again after.
    const startedCall = await $.clock.now().catch(() => Date.now())
    const result = await next(e)
    const command = (e as unknown as Record<string, unknown>).command
    const published = typeof command === 'string' ? publishedBoards(command).filter(b => b.topic === found.topic) : []

    if (published.length > 0) {
      await clearPublished($, found.topic, published.map(b => b.folder), startedCall)
    }

    await refresh($, found.topic)

    return result
  }).catch(($, e, next) => next(e))

  // "Researching: <topic>" at the right of the prompt footer, after any other mode labels.
  on('ui.render', { component: 'SessionMode' }, async ($, e, next) => {
    const text = label(await read($, topic))
    return text === undefined ? next(e) : next({ ...e, props: { ...e.props, modes: [...e.props.modes, text] } })
  })

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    const { Box, Text, Button, Link } = $.ui.resolve(e)
    const current = await read($, topic)
    const loaded = await read($, datasets)
    const usedHere = current === null ? [] : ((await read($, used))[current] ?? [])
    const flipped = await read($, toggled)
    // An earlier version had a Retired tab: anything but dashboards shows datasets.
    const shown: PaneTab = (await read($, tab)) === 'dashboards' ? 'dashboards' : 'datasets'
    const filter = await read($, boardFilter)
    const boardsLoaded = await read($, dashboards)

    if (current === null) {
      return (
        <Box flexDirection="column">
          <Text dimColor>No research topic yet.</Text>
          <Text dimColor>Open or run anything under data/&lt;topic&gt;/ and its datasets show here.</Text>
        </Box>
      )
    }

    const list = loaded.topic === current ? loaded.list : []
    const isUsed = (d: Dataset) => usedHere.includes(d.folder)
    const ordered = [...list.filter(isUsed), ...list.filter(d => !isUsed(d))]
    const isOpen = (d: Dataset) =>
      isUsed(d) !== flipped.includes(`${current}/${d.folder}`)
    const toggle = (d: Dataset) => () => {
      const id = `${current}/${d.folder}`
      void update($, toggled, all =>
        all.includes(id) ? all.filter(x => x !== id) : [...all, id],
      )
    }

    // Every dataset of this topic open or closed: flip those whose default
    // (open when used this session) differs, keep other topics' flips.
    const setAll = (open: boolean) => () => {
      const prefix = `${current}/`
      const flips = list
        .filter(d => isUsed(d) !== open)
        .map(d => `${prefix}${d.folder}`)
      void update($, toggled, all => [
        ...all.filter(x => !x.startsWith(prefix)),
        ...flips,
      ])
    }
    const anyOpen = list.some(isOpen)
    const anyClosed = list.some(d => !isOpen(d))

    const boards = boardsLoaded.topic === current ? boardsLoaded.list : []
    // Marked ● and listed first, like a used dataset: a tool call named its folder, or a file in it was written
    // since the session started (by any tool or script).
    const boardUsed = (b: Dashboard) =>
      usedHere.includes(b.folder) || (b.changedFiles !== undefined && b.changedFiles.length > 0)
    // Each dashboard is retired (kept as a record), public (on the web) or local only; the filters across the top
    // of the Dashboards tab choose which are listed, those used or changed this session first.
    const kind = (b: Dashboard): keyof BoardFilter =>
      b.retired !== undefined ? 'retired' : b.publishedUrl !== undefined ? 'public' : 'local'
    const live = boards.filter(b => b.retired === undefined)
    const retiredBoards = boards.filter(b => b.retired !== undefined)
    const count = (k: keyof BoardFilter) => boards.filter(b => kind(b) === k).length
    const listed = boards.filter(b => filter[kind(b)])
    const filterButton = (k: keyof BoardFilter, hotkey: string, text: string) => (
      <Button
        key={`filter-${k}`}
        plain
        hotkey={hotkey}
        dimColor={!filter[k]}
        onPress={() => void update($, boardFilter, f => ({ ...f, [k]: !f[k] }))}
      >
        {`${filter[k] ? '☑' : '☐'} ${text} (${count(k)})`}
      </Button>
    )
    const usedFirst = (bs: Dashboard[]) => [...bs.filter(boardUsed), ...bs.filter(b => !boardUsed(b))]
    const datasetFolders = new Set(list.map(d => d.folder))
    const setTab = (to: PaneTab) => () => void update($, tab, () => to)
    const tabButton = (to: PaneTab, hotkey: string, text: string) => (
      <Button
        key={`tab-${to}`}
        hotkey={hotkey}
        variant={shown === to ? 'primary' : 'secondary'}
        dimColor={shown !== to}
        onPress={setTab(to)}
      >
        {text}
      </Button>
    )

    const boardCard = (b: Dashboard) => (
      <Box key={b.folder} flexDirection="column" marginTop={1}>
        <Text bold={boardUsed(b)} dimColor={b.retired !== undefined} wrap="wrap">
          {boardUsed(b) ? '● ' : ''}{b.title}
        </Text>
        {b.retired !== undefined && <Text color="warning" wrap="wrap">{`retired ${b.retired}`}</Text>}
        <Text dimColor wrap="wrap">
          {[
            b.folder,
            b.pageVersion !== undefined && `page v${b.pageVersion}`,
            b.savedAt && `saved ${b.savedAt}`,
            b.publishedUrl !== undefined && (
              `on the web (v${b.publishedVersion ?? '?'})` +
              (b.pageVersion !== undefined && b.publishedVersion !== undefined && b.pageVersion > b.publishedVersion
                ? `, local v${b.pageVersion} is newer`
                : '')
            ),
            b.artifactStatus ?? (b.artifactUrl !== undefined ? 'published' : b.publishedUrl === undefined && 'local only'),
          ]
            .filter(Boolean)
            .join(' · ')}
        </Text>
        {b.error !== undefined && <Text color="warning">{b.error}</Text>}
        <Box flexDirection="column" paddingLeft={2}>
          {b.sections.length > 0 && (
            <Text wrap="wrap">
              <Text dimColor>sections: </Text>{b.sections.map(s => `#${s}`).join(' ')}
            </Text>
          )}
          {b.sources.length > 0 && (
            <Text wrap="wrap">
              <Text dimColor>data from: </Text>{b.sources.map(f => (datasetFolders.has(f) ? f : `${f}?`)).join(', ')}
            </Text>
          )}
          {b.sources.length === 0 && b.datasets.length > 0 && (
            <Text wrap="wrap"><Text dimColor>datasets: </Text>{b.datasets.join(', ')}</Text>
          )}
          {b.hasStandalone
            ? (
              <Button key={`open-${b.folder}`} plain onPress={() => openInBrowser($, `${b.dir}/standalone.html`)}>
                ↗ Open standalone.html in browser
              </Button>
            )
            : <Text color="warning">no standalone.html: build it with build_standalone.py</Text>}
          {b.publishedUrl !== undefined && (
            <Button key={`open-web-${b.folder}`} plain onPress={() => openInBrowser($, b.publishedUrl!)}>
              {`↗ Open web copy: ${b.publishedUrl}`}
            </Button>
          )}
          {b.artifactUrl !== undefined && (
            <Button key={`open-artifact-${b.folder}`} plain onPress={() => openInBrowser($, b.artifactUrl!)}>
              {`↗ Open claude.ai artifact: ${b.artifactUrl}`}
            </Button>
          )}
        </Box>
      </Box>
    )

    return (
      <Box flexDirection="column">
        <Box flexDirection="column" borderStyle="round" borderColor="claude" paddingX={1}>
          <Text dimColor size="caption">TOPIC</Text>
          <Text bold color="claude" size="heading" wrap="wrap">{topicTitle(current)}</Text>
          <Text dimColor wrap="wrap">
            data/{current}/ · {list.length} dataset{list.length === 1 ? '' : 's'} · {live.length} dashboard{live.length === 1 ? '' : 's'}{retiredBoards.length > 0 ? ` (+${retiredBoards.length} retired)` : ''} · {list.filter(isUsed).length} used this session
          </Text>
        </Box>
        <Box flexDirection="row" gap={1} marginTop={1}>
          {tabButton('datasets', '1', `Datasets (${list.length})`)}
          {tabButton('dashboards', '2', `Dashboards (${boards.length})`)}
        </Box>
        {shown === 'dashboards' && boards.length > 0 && (
          <Box flexDirection="row" gap={2}>
            {filterButton('local', 'l', 'Local only')}
            {filterButton('public', 'p', 'Public')}
            {filterButton('retired', 'r', 'Retired')}
          </Box>
        )}
        {shown === 'dashboards' && boards.length === 0 && (
          <Text dimColor>No dashboard-*/ folders under data/{current}/.</Text>
        )}
        {shown === 'dashboards' && boards.length > 0 && listed.length === 0 && (
          <Text dimColor>No dashboards match the filters: tick Local only, Public or Retired.</Text>
        )}
        {shown === 'dashboards' && usedFirst(listed).map(boardCard)}
        {shown === 'datasets' && list.length > 0 && (
          <Box flexDirection="row" gap={2}>
            <Button key="collapse-all" plain hotkey="c" dimColor={!anyOpen} onPress={setAll(false)}>
              Collapse all
            </Button>
            <Button key="expand-all" plain hotkey="e" dimColor={!anyClosed} onPress={setAll(true)}>
              Expand all
            </Button>
          </Box>
        )}
        {shown === 'datasets' && list.length === 0 && (
          <Text dimColor>No source.json found under data/{current}/.</Text>
        )}
        {shown === 'datasets' && ordered.map(d => (
          <Box key={d.folder} flexDirection="column" marginTop={1}>
            <Button key={`toggle-${d.folder}`} plain dimColor={!isUsed(d)} onPress={toggle(d)}>
              {isOpen(d) ? '▾' : '▸'} {isUsed(d) ? '● ' : ''}{d.folder}
            </Button>
            <Text bold={isUsed(d)} wrap="wrap">{d.title}</Text>
            <Text dimColor wrap="wrap">
              {[
                SOURCE_NAMES[d.source] ?? d.source,
                d.latest?.latestPeriod && `data to ${d.latest.latestPeriod}`,
                d.latest?.upstreamUpdated && `updated ${d.latest.upstreamUpdated}`,
                d.licence && clip(d.licence.name, MAX_LICENCE),
              ]
                .filter(Boolean)
                .join(' · ')}
            </Text>
            {d.error !== undefined && <Text color="error">{d.error}</Text>}
            {isOpen(d) && (
              <Box flexDirection="column" paddingLeft={2}>
                {d.latest !== undefined && (
                  <Text dimColor wrap="wrap">
                    snapshot {d.latest.file ?? '?'} · {fmt(d.latest.rows)} rows · fetched {d.latest.fetchedAt ?? '?'}
                    {d.snapshotCount > 1 ? ` · ${d.snapshotCount} snapshots` : ''}
                  </Text>
                )}
                {d.publisher !== undefined && <Text dimColor wrap="wrap">publisher: {d.publisher}</Text>}
                {d.units !== undefined && <Text dimColor wrap="wrap">units: {d.units}</Text>}
                {d.filter !== undefined && <Text dimColor wrap="wrap">slice: {d.filter}</Text>}
                {d.licence !== undefined && (
                  <Text dimColor wrap="wrap">
                    licence: {d.licence.name}
                    {d.licence.checked === undefined ? '' : ` · checked ${d.licence.checked}`}
                    {d.licence.attribution === undefined ? '' : ` · credit: ${d.licence.attribution}`}
                  </Text>
                )}
                {d.licence?.requires !== undefined && (
                  <Text dimColor wrap="wrap">requires: {d.licence.requires}</Text>
                )}
                {d.licence?.restrictions !== undefined && (
                  <Text dimColor wrap="wrap">restrictions: {d.licence.restrictions}</Text>
                )}
                {d.notes !== undefined && <Text color="warning" wrap="wrap">note: {d.notes}</Text>}
                {d.fields.length > 0 && <Text bold>Fields</Text>}
                {[...d.fields].sort(byRole).map(f => (
                  <Text wrap="wrap">
                    {f.name} <Text dimColor>({f.role}){f.detail === '' ? '' : ` ${f.detail}`}</Text>
                  </Text>
                ))}
                {d.measures.length > 0 && <Text bold>Measures</Text>}
                {d.measures.map(m => (
                  <Text wrap="wrap">
                    {m.statistic} <Text dimColor>{m.unit === '' ? '' : `${m.unit} · `}{m.range}</Text>
                  </Text>
                ))}
                {d.landingPage !== undefined && (
                  <Button key={`open-source-${d.folder}`} plain onPress={() => openInBrowser($, d.landingPage!)}>
                    {`↗ Open source page: ${d.landingPage}`}
                  </Button>
                )}
              </Box>
            )}
          </Box>
        ))}
      </Box>
    )
  })
}
