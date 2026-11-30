import { expect, test } from 'claude-code/testing'
import type { TestBody } from 'claude-code/testing'

// A made-up checkout: the mod must not care where the workspace lives or what
// its folder is called.
const ROOT = '/work/open-data-clone'

const engine = (on: Parameters<TestBody>[1], shown: (string | undefined)[], cwd = ROOT) => {
  on('ui.status', (_, e) => {
    shown.push(e.text)
    return { value: undefined }
  })
  on('tool.call', () => ({ result: {} }))
  on('ui.open', () => ({ value: { isPlaced: true } }))
  on('session.cwd', () => ({ value: cwd }))
  on('fs.exists', (_, e) => ({ value: e.path === `${ROOT}/data` }))
  on('fs.list', () => ({ value: [] }))
}

test('a path under data/<topic>/ names the topic', async ($, on) => {
  const shown: (string | undefined)[] = []
  engine(on, shown)

  await $.tool.call({ tool: 'Read', file_path: `${ROOT}/data/carbon-emissions/notes.org` })
  await $.tool.call({ tool: 'Bash', command: 'python3 -I x.py data/housing-supply/cso-NDQ06/2026-10-18.csv' })
  await $.tool.call({ tool: 'Bash', command: 'python3 -I x.py data/housing-supply/cso-HSM14/2026-10-18.csv' })

  expect(shown).toEqual(['Researching: carbon-emissions', 'Researching: housing-supply'])
})

test('the root is found from a session folder below it', async ($, on) => {
  const shown: (string | undefined)[] = []
  engine(on, shown, `${ROOT}/cso-ie-mcp/src`)

  await $.tool.call({ tool: 'Read', file_path: `${ROOT}/data/rental-housing/notes.org` })

  expect(shown).toEqual(['Researching: rental-housing'])
})

test('flat data/ files and nested data/ folders are ignored', async ($, on) => {
  const shown: (string | undefined)[] = []
  engine(on, shown)

  await $.tool.call({ tool: 'Read', file_path: `${ROOT}/data/plot_sei03.py` })
  await $.tool.call({ tool: 'Read', file_path: `${ROOT}/data-gov-ie-mcp/data/old/x.csv` })
  await $.tool.call({ tool: 'Read', file_path: '/elsewhere/project/data/other/x.csv' })

  expect(shown).toEqual([])
})
