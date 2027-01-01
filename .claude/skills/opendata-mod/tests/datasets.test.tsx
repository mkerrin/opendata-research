import { expect, test } from 'claude-code/testing'
import { publishedBoards } from '../hooks/register'
import type { TestBody } from 'claude-code/testing'

// A made-up checkout: the mod must not care where the workspace lives or what
// its folder is called.
const ROOT = '/work/open-data-clone'
const TOPIC = `${ROOT}/data/housing-supply`

const SOURCE = JSON.stringify({
  source: 'cso',
  id: 'HSM14',
  title: 'Housing completions',
  publisher: 'Central Statistics Office',
  landing_page: 'https://data.cso.ie/table/HSM14',
  units: 'Number',
  licence: {
    name: 'CC BY 4.0',
    url: 'https://creativecommons.org/licenses/by/4.0/',
    policy: 'https://www.cso.ie/en/aboutus/whoweare/copyrightpolicy/',
    attribution: 'Source: Central Statistics Office, Ireland',
    restrictions: 'CSO logo may not be used for commercial purposes.',
    checked: '2026-11-20',
  },
  snapshots: [
    { file: '2026-10-18.csv', fetched_at: '2026-10-18T10:00:00Z', upstream_updated: '2026-10-01', latest_period: '2026M09', rows: 1234 },
  ],
  fields: [
    { name: 'VALUE', role: 'measure', distinct: 900, min: 0, max: 4567 },
    { name: 'Month', role: 'time', frequency: 'monthly', distinct: 120, first: '2016 January', last: '2026 September' },
    { name: 'County', role: 'dimension', distinct: 26, categories: ['Carlow', 'Cavan', 'Clare', 'Cork', 'Donegal'] },
  ],
  measures: [{ statistic: 'Completions', unit: 'Number', min: 0, max: 4567 }],
})

const BOARD = `${TOPIC}/dashboard-monthly`

const BOARD_JSON = JSON.stringify({
  title: 'Housing supply, monthly',
  artifact_url: null,
  page_version: 10,
  saved_at: '2026-11-20',
  datasets: {
    completions: { derived_from: '../cso-HSM14/2026-10-18.csv' },
    pipeline: { derived_from: ['../cso-NDM01/2026-10-01.csv'] },
  },
})

const BOARD_HTML = '<div class="hs"><header class="hs-head" id="summary"><h1>x</h1></header><section class="hs-card" id="completions-chart"><h2>y</h2></section></div>'

const PANE = {
  plugin: 'opendata-mod',
  component: 'Pane',
  requestId: 'research-datasets',
  surface: 'terminal',
  props: {
    title: 'Datasets',
    isFocused: false,
    bodyColumns: 50,
    placement: 'dock',
    scroll: { offset: 0, bodyRows: 40 },
    view: {},
  },
} as const

type Entry = { name: string; kind: 'file' | 'dir'; size: number; mtimeMs: number; isLink: boolean }
const file = (name: string, mtimeMs: number): Entry => ({ name, kind: 'file', size: 10, mtimeMs, isLink: false })

const engine = (
  on: Parameters<TestBody>[1],
  source: string | (() => string) = SOURCE,
  boardJson: string | (() => string) = BOARD_JSON,
  board?: { startedAt: number; files: Entry[]; now?: number; onTool?: () => void },
) => {
  if (board !== undefined) {
    on('session.usage', () => ({ value: { startedAt: board.startedAt, context: {}, rateLimits: {} } as never }))
    if (board.now !== undefined) {
      const now = board.now
      on('clock.now', () => ({ value: now }))
    }
  }
  on('ui.status', () => ({ value: undefined }))
  on('ui.open', () => ({ value: { isPlaced: true } }))
  on('tool.call', () => {
    board?.onTool?.()
    return { result: {} }
  })
  on('session.cwd', () => ({ value: ROOT }))
  on('fs.exists', (_, e) => ({
    value: [
      `${ROOT}/data`,
      TOPIC,
      `${TOPIC}/cso-HSM14/source.json`,
      `${BOARD}/dashboard.json`,
      `${BOARD}/index.html`,
      `${BOARD}/standalone.html`,
    ].includes(e.path),
  }))
  on('fs.list', (_, e) => ({
    value: board !== undefined && e.path === BOARD ? board.files : [
      { name: 'cso-HSM14', kind: 'dir', size: 0, mtimeMs: 0, isLink: false },
      { name: 'cso-NOSRC', kind: 'dir', size: 0, mtimeMs: 0, isLink: false },
      { name: 'dashboard-monthly', kind: 'dir', size: 0, mtimeMs: 0, isLink: false },
      { name: 'notes.org', kind: 'file', size: 10, mtimeMs: 0, isLink: false },
    ],
  }))
  on('fs.read', (_, e) => ({
    value: e.path.endsWith('dashboard.json')
      ? (typeof boardJson === 'function' ? boardJson() : boardJson)
      : e.path.endsWith('index.html') ? BOARD_HTML : typeof source === 'function' ? source() : source,
  }))
}

test('a dataset the session used shows its metadata and fields', async ($, on) => {
  engine(on)

  // @ts-ignore TS2589: the tool-call union is too deep for tsc here; runs fine
  await $.tool.call({ tool: 'Read', file_path: `${TOPIC}/cso-HSM14/2026-10-18.csv` })

  const ui = await $.ui.mount(PANE)

  expect((await ui.find({ type: 'Text', text: /1 dataset · 1 dashboard · 1 used/ }))).toBeTruthy()
  expect((await ui.find({ type: 'Text', text: /^Housing supply$/ }))).toBeTruthy()
  expect((await ui.find({ type: 'Text', text: /data to 2026M09 · updated 2026-10-01/ }))).toBeTruthy()
  expect((await ui.find({ type: 'Text', text: /1,234 rows/ }))).toBeTruthy()
  expect((await ui.find({ type: 'Text', text: /Carlow, Cavan, Clare, Cork, \+22/ }))).toBeTruthy()
  expect((await ui.find({ type: 'Text', text: /2016 January – 2026 September/ }))).toBeTruthy()
  await ui.unmount()
})

test('each dataset shows its licence, credit and restrictions when open, but not its terms link', async ($, on) => {
  engine(on)

  await $.tool.call({ tool: 'Read', file_path: `${TOPIC}/notes.org` })

  const ui = await $.ui.mount(PANE)

  expect(await ui.find({ type: 'Text', text: /updated 2026-10-01 · CC BY 4\.0/ })).toBeTruthy()
  expect(await ui.find({ type: 'Text', text: /credit:/ })).toBeFalsy()

  await ui.press({ key: 'toggle-cso-HSM14' })
  expect(
    await ui.find({
      type: 'Text',
      text: /licence: CC BY 4\.0 · checked 2026-11-20 · credit: Source: Central Statistics Office, Ireland/,
    }),
  ).toBeTruthy()
  expect(await ui.find({ type: 'Text', text: /terms:/ })).toBeFalsy()
  expect(await ui.find({ type: 'Text', text: /restrictions: CSO logo/ })).toBeTruthy()
  await ui.unmount()
})

test('the source page button opens the dataset landing page in the default browser', async ($, on) => {
  engine(on)
  const ran: string[][] = []
  on('process.run', (_, e) => {
    ran.push([...e.argv])
    return { value: { exitCode: 0, stdout: '', stderr: '', isStdoutTruncated: false, isStderrTruncated: false } }
  })

  // @ts-ignore TS2589: the tool-call union is too deep for tsc here; runs fine
  await $.tool.call({ tool: 'Read', file_path: `${TOPIC}/cso-HSM14/2026-10-18.csv` })
  const ui = await $.ui.mount(PANE)
  expect(await ui.find({ text: /Open source page: https:\/\/data\.cso\.ie\/table\/HSM14/ })).toBeTruthy()
  await ui.press({ key: 'open-source-cso-HSM14' })
  expect(ran).toEqual([['xdg-open', 'https://data.cso.ie/table/HSM14']])
  await ui.unmount()
})

test('a licence saved as a bare name still shows', async ($, on) => {
  engine(on, JSON.stringify({ ...JSON.parse(SOURCE), licence: 'OGL v3' }))

  await $.tool.call({ tool: 'Read', file_path: `${TOPIC}/cso-HSM14/2026-10-18.csv` })

  const ui = await $.ui.mount(PANE)

  expect(await ui.find({ type: 'Text', text: /updated 2026-10-01 · OGL v3/ })).toBeTruthy()
  expect(await ui.find({ type: 'Text', text: /licence: OGL v3$/ })).toBeTruthy()
  await ui.unmount()
})

test('an unused dataset starts closed and opens on press', async ($, on) => {
  engine(on)

  await $.tool.call({ tool: 'Read', file_path: `${TOPIC}/notes.org` })

  const ui = await $.ui.mount(PANE)

  expect(await ui.find({ type: 'Text', text: /0 used/ })).toBeTruthy()
  expect(await ui.find({ type: 'Text', text: /1,234 rows/ })).toBeFalsy()

  await ui.press({ key: 'toggle-cso-HSM14' })
  expect(await ui.find({ type: 'Text', text: /1,234 rows/ })).toBeTruthy()
  await ui.unmount()
})

test('collapse all closes every dataset, expand all opens them', async ($, on) => {
  engine(on)

  // @ts-ignore TS2589: the tool-call union is too deep for tsc here; runs fine
  await $.tool.call({ tool: 'Read', file_path: `${TOPIC}/cso-HSM14/2026-10-18.csv` })

  const ui = await $.ui.mount(PANE)

  expect(await ui.find({ type: 'Text', text: /1,234 rows/ })).toBeTruthy()
  await ui.press({ key: 'collapse-all' })
  expect(await ui.find({ type: 'Text', text: /1,234 rows/ })).toBeFalsy()
  await ui.press({ key: 'expand-all' })
  expect(await ui.find({ type: 'Text', text: /1,234 rows/ })).toBeTruthy()
  await ui.unmount()
})

test('the dashboards tab lists each dashboard with its sections and sources', async ($, on) => {
  engine(on)

  // @ts-ignore TS2589: the tool-call union is too deep for tsc here; runs fine
  await $.tool.call({ tool: 'Read', file_path: `${TOPIC}/cso-HSM14/2026-10-18.csv` })

  const ui = await $.ui.mount(PANE)

  // Datasets is the default tab; the dashboard folder is not listed as a dataset.
  expect(await ui.find({ type: 'Text', text: /1 dataset · 1 dashboard · 1 used/ })).toBeTruthy()
  expect(await ui.find({ type: 'Text', text: /^Housing completions$/ })).toBeTruthy()
  expect(await ui.find({ type: 'Text', text: /Housing supply, monthly/ })).toBeFalsy()

  await ui.press({ key: 'tab-dashboards' })
  expect(await ui.find({ type: 'Text', text: /Housing supply, monthly/ })).toBeTruthy()
  expect(await ui.find({ type: 'Text', text: /dashboard-monthly · page v10 · saved 2026-11-20 · local only/ })).toBeTruthy()
  expect(await ui.find({ type: 'Text', text: /#summary #completions-chart/ })).toBeTruthy()
  expect(await ui.find({ type: 'Text', text: /cso-HSM14, cso-NDM01\?/ })).toBeTruthy()
  expect(await ui.find({ type: 'Text', text: /^Housing completions$/ })).toBeFalsy()

  await ui.press({ key: 'tab-datasets' })
  expect(await ui.find({ type: 'Text', text: /^Housing completions$/ })).toBeTruthy()
  await ui.unmount()
})

test('a dashboard published on the web shows its address, opens it, and flags a newer local page', async ($, on) => {
  const url = 'https://example.github.io/repo/dashboards/housing-supply/dashboard-monthly/standalone.html'
  engine(on, SOURCE, JSON.stringify({
    ...JSON.parse(BOARD_JSON),
    published: { url, published_at: '2026-12-11', page_version: 9, branch: 'public' },
  }))
  const ran: string[][] = []
  on('process.run', (_, e) => {
    ran.push([...e.argv])
    return { value: { exitCode: 0, stdout: '', stderr: '', isStdoutTruncated: false, isStderrTruncated: false } }
  })

  await $.tool.call({ tool: 'Read', file_path: `${TOPIC}/notes.org` })
  const ui = await $.ui.mount(PANE)
  await ui.press({ key: 'tab-dashboards' })
  expect(await ui.find({ type: 'Text', text: /saved 2026-11-20 · on the web \(v9\), local v10 is newer$/ })).toBeTruthy()
  expect(await ui.find({ type: 'Text', text: /local only/ })).toBeFalsy()
  expect(await ui.find({ text: /Open web copy: https:\/\/example\.github\.io\/repo\/dashboards/ })).toBeTruthy()
  await ui.press({ key: 'open-web-dashboard-monthly' })
  expect(ran).toEqual([['xdg-open', url]])
  await ui.unmount()
})

test('a retired dashboard is hidden until the Retired filter is ticked, then shows when and why', async ($, on) => {
  engine(on, SOURCE, JSON.stringify({
    ...JSON.parse(BOARD_JSON),
    retired: '2026-12-18: its charts moved into dashboard-revenue',
  }))

  await $.tool.call({ tool: 'Read', file_path: `${TOPIC}/notes.org` })
  const ui = await $.ui.mount(PANE)
  expect(await ui.find({ type: 'Text', text: /1 dataset · 0 dashboards \(\+1 retired\) · / })).toBeTruthy()
  expect(await ui.find({ key: 'tab-retired' })).toBeFalsy()
  await ui.press({ key: 'tab-dashboards' })
  expect(await ui.find({ text: /☐ Retired \(1\)/ })).toBeTruthy()
  expect(await ui.find({ type: 'Text', text: /No dashboards match the filters/ })).toBeTruthy()
  expect(await ui.find({ type: 'Text', text: /Housing supply, monthly/ })).toBeFalsy()
  await ui.press({ key: 'filter-retired' })
  expect(await ui.find({ text: /☑ Retired \(1\)/ })).toBeTruthy()
  expect(await ui.find({ type: 'Text', text: /^Housing supply, monthly$/ })).toBeTruthy()
  expect(await ui.find({ type: 'Text', text: /^retired 2026-12-18: its charts moved into dashboard-revenue$/ })).toBeTruthy()
  await ui.unmount()
})

test('the Local only and Public filters hide and show dashboards by where they are', async ($, on) => {
  engine(on)

  await $.tool.call({ tool: 'Read', file_path: `${TOPIC}/notes.org` })
  const ui = await $.ui.mount(PANE)
  await ui.press({ key: 'tab-dashboards' })
  expect(await ui.find({ text: /☑ Local only \(1\)/ })).toBeTruthy()
  expect(await ui.find({ text: /☑ Public \(0\)/ })).toBeTruthy()
  expect(await ui.find({ type: 'Text', text: /^Housing supply, monthly$/ })).toBeTruthy()
  await ui.press({ key: 'filter-local' })
  expect(await ui.find({ text: /☐ Local only \(1\)/ })).toBeTruthy()
  expect(await ui.find({ type: 'Text', text: /Housing supply, monthly/ })).toBeFalsy()
  await ui.press({ key: 'filter-local' })
  expect(await ui.find({ type: 'Text', text: /^Housing supply, monthly$/ })).toBeTruthy()
  await ui.unmount()
})

test('the open button opens standalone.html in the default browser', async ($, on) => {
  engine(on)
  const ran: string[][] = []
  on('process.run', (_, e) => {
    ran.push([...e.argv])
    return { value: { exitCode: 0, stdout: '', stderr: '', isStdoutTruncated: false, isStderrTruncated: false } }
  })

  await $.tool.call({ tool: 'Read', file_path: `${TOPIC}/notes.org` })
  const ui = await $.ui.mount(PANE)
  await ui.press({ key: 'tab-dashboards' })
  await ui.press({ key: 'open-dashboard-monthly' })
  expect(ran).toEqual([['xdg-open', `${BOARD}/standalone.html`]])
  await ui.unmount()
})

test('a new topic shows the datasets tab again', async ($, on) => {
  engine(on)

  await $.tool.call({ tool: 'Read', file_path: `${TOPIC}/notes.org` })
  const ui = await $.ui.mount(PANE)
  await ui.press({ key: 'tab-dashboards' })
  expect(await ui.find({ type: 'Text', text: /Housing supply, monthly/ })).toBeTruthy()
  await ui.unmount()

  await $.tool.call({ tool: 'Read', file_path: `${ROOT}/data/rental-housing/notes.org` })
  await $.tool.call({ tool: 'Read', file_path: `${TOPIC}/notes.org` })
  const again = await $.ui.mount(PANE)
  expect(await again.find({ type: 'Text', text: /^Housing completions$/ })).toBeTruthy()
  await again.unmount()
})

test('a dashboard whose files were written this session is marked ● like a used dataset', async ($, on) => {
  const START = Date.UTC(2026, 11, 27, 9, 0)
  engine(on, SOURCE, BOARD_JSON, {
    startedAt: START,
    files: [file('dashboard.json', START + 60_000), file('index.html', START - 86_400_000)],
  })

  // No tool call names the dashboard folder: only its files changed.
  await $.tool.call({ tool: 'Read', file_path: `${TOPIC}/notes.org` })
  const ui = await $.ui.mount(PANE)
  await ui.press({ key: 'tab-dashboards' })
  expect(await ui.find({ type: 'Text', text: /^● Housing supply, monthly$/ })).toBeTruthy()
  await ui.unmount()
})

test('a dashboard with no file written this session is not marked', async ($, on) => {
  const START = Date.UTC(2026, 11, 27, 9, 0)
  engine(on, SOURCE, BOARD_JSON, { startedAt: START, files: [file('dashboard.json', START - 1), file('index.html', START - 5)] })

  await $.tool.call({ tool: 'Read', file_path: `${TOPIC}/notes.org` })
  const ui = await $.ui.mount(PANE)
  await ui.press({ key: 'tab-dashboards' })
  expect(await ui.find({ type: 'Text', text: /^Housing supply, monthly$/ })).toBeTruthy()
  expect(await ui.find({ type: 'Text', text: /●/ })).toBeFalsy()
  await ui.unmount()
})

// publish_dashboard.py keeps dashboard.json's modification time and adds a published block holding the page version.
const PUBLISHED_JSON = JSON.stringify({
  ...JSON.parse(BOARD_JSON),
  published: { url: 'https://example.org/dashboards/housing-supply/dashboard-monthly/standalone.html', published_at: '2026-12-27', page_version: 10 },
})
const PUBLISH = `python3 -I .claude/skills/publish-dashboard/publish_dashboard.py data/housing-supply/dashboard-monthly`

const publishRun = async (
  $: Parameters<TestBody>[0],
  on: Parameters<TestBody>[1],
  files: Entry[],
  command: string,
  after: string,
) => {
  const START = Date.UTC(2026, 11, 27, 9, 0)
  let json = BOARD_JSON
  // The tool call is the publish: it writes the published block.
  engine(on, SOURCE, () => json, { startedAt: START, files, now: START + 120_000, onTool: () => { json = after } })
  // @ts-ignore TS2589: the tool-call union is too deep for tsc here; runs fine
  await $.tool.call({ tool: 'Bash', command })
  const ui = await $.ui.mount(PANE)
  await ui.press({ key: 'tab-dashboards' })
  return ui
}

const START_ = Date.UTC(2026, 11, 27, 9, 0)

test('publishing a dashboard removes its changed mark', async ($, on) => {
  // Rebuilt this session (one minute in), then published (two minutes in).
  const ui = await publishRun($, on, [file('standalone.html', START_ + 60_000)], PUBLISH, PUBLISHED_JSON)
  expect(await ui.find({ type: 'Text', text: /^Housing supply, monthly$/ })).toBeTruthy()
  expect(await ui.find({ type: 'Text', text: /●/ })).toBeFalsy()
  await ui.unmount()
})

test('a file changed after the publish marks the dashboard again', async ($, on) => {
  const ui = await publishRun($, on, [file('index.html', START_ + 180_000)], PUBLISH, PUBLISHED_JSON)
  expect(await ui.find({ type: 'Text', text: /^● Housing supply, monthly$/ })).toBeTruthy()
  await ui.unmount()
})

test('a dry run keeps the mark', async ($, on) => {
  const dry = await publishRun($, on, [file('standalone.html', START_ + 60_000)], `${PUBLISH} --dry-run`, PUBLISHED_JSON)
  expect(await dry.find({ type: 'Text', text: /^● Housing supply, monthly$/ })).toBeTruthy()
  await dry.unmount()
})

test('a publish that failed keeps the mark', async ($, on) => {
  const ui = await publishRun($, on, [file('standalone.html', START_ + 60_000)], PUBLISH, BOARD_JSON)
  expect(await ui.find({ type: 'Text', text: /^● Housing supply, monthly$/ })).toBeTruthy()
  await ui.unmount()
})

test('publishedBoards reads each publish in a command, skipping dry runs', async () => {
  expect(publishedBoards(`${PUBLISH} && python3 -I x/publish_dashboard.py /w/data/energy/dashboard-oil --dry-run`))
    .toEqual([{ topic: 'housing-supply', folder: 'dashboard-monthly' }])
  expect(publishedBoards('cd /w && python3 -I .claude/skills/publish-dashboard/publish_dashboard.py /w/data/energy/dashboard-oil/; echo ok'))
    .toEqual([{ topic: 'energy', folder: 'dashboard-oil' }])
  expect(publishedBoards('python3 -I publish_dashboard.py --site')).toEqual([])
})

// Publishes no command here names (a loop's `dashboard-$x`, a script, another session) are found by the time of
// the commit dashboard.json records.
const COMMIT = 'e8e55eb749d11b5b42e652612349cf656096dee9'
const LOOP = 'for x in monthly; do python3 -I .claude/skills/publish-dashboard/publish_dashboard.py data/housing-supply/dashboard-$x; done'
const committed = (over: Record<string, unknown> = {}) => {
  const json = JSON.parse(PUBLISHED_JSON)
  return JSON.stringify({ ...json, ...over, published: { ...json.published, commit: COMMIT } })
}

const gitRun = async (
  $: Parameters<TestBody>[0],
  on: Parameters<TestBody>[1],
  { files, json = committed(), at = START_ + 120_000, exitCode = 0, calls = [{ command: LOOP }] }:
    { files: Entry[]; json?: string; at?: number; exitCode?: number; calls?: { command: string }[] },
) => {
  const git: (readonly string[])[] = []
  engine(on, SOURCE, json, { startedAt: START_, files, now: START_ + 300_000 })
  on('process.run', (_, e) => {
    git.push(e.argv)
    return { value: { exitCode, stdout: exitCode === 0 ? `${COMMIT} ${at / 1000}\n` : '', stderr: '' } as never }
  })
  for (const { command } of calls) {
    // @ts-ignore TS2589: the tool-call union is too deep for tsc here; runs fine
    await $.tool.call({ tool: 'Bash', command })
  }
  const ui = await $.ui.mount(PANE)
  await ui.press({ key: 'tab-dashboards' })
  return { ui, git }
}

const REBUILT = [file('standalone.html', START_ + 60_000)]
const MARKED = { type: 'Text', text: /^● Housing supply, monthly$/ } as const
const UNMARKED = { type: 'Text', text: /^Housing supply, monthly$/ } as const

test('a git that fails keeps the mark', async ($, on) => {
  const { ui, git } = await gitRun($, on, { files: REBUILT, exitCode: 128 })
  expect(git.length > 0).toBeTruthy()
  expect(await ui.find(MARKED)).toBeTruthy()
  await ui.unmount()
})

test('a publish run in a loop removes the mark', async ($, on) => {
  const { ui } = await gitRun($, on, { files: REBUILT })
  expect(await ui.find(UNMARKED)).toBeTruthy()
  await ui.unmount()
})

test('a publish from another session removes the mark, also of a folder used here', async ($, on) => {
  const { ui } = await gitRun($, on, { files: REBUILT, calls: [{ command: `ls ${BOARD}/` }] })
  expect(await ui.find(UNMARKED)).toBeTruthy()
  await ui.unmount()
})

test('a folder used again after its publish is marked again', async ($, on) => {
  const { ui } = await gitRun($, on, { files: REBUILT, calls: [{ command: LOOP }, { command: `ls ${BOARD}/` }] })
  expect(await ui.find(MARKED)).toBeTruthy()
  await ui.unmount()
})

test('a file changed after the publish commit keeps the mark', async ($, on) => {
  const { ui } = await gitRun($, on, { files: [file('index.html', START_ + 180_000)] })
  expect(await ui.find(MARKED)).toBeTruthy()
  await ui.unmount()
})

test('a local page newer than the web copy keeps the mark', async ($, on) => {
  const { ui } = await gitRun($, on, { files: REBUILT, json: committed({ page_version: 11 }) })
  expect(await ui.find(MARKED)).toBeTruthy()
  await ui.unmount()
})

test('a publish before the session started clears nothing', async ($, on) => {
  const { ui } = await gitRun($, on, { files: [], at: START_ - 60_000, calls: [{ command: `ls ${BOARD}/` }] })
  expect(await ui.find(MARKED)).toBeTruthy()
  await ui.unmount()
})
