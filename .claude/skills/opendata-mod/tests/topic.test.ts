import { expect, test } from 'claude-code/testing'
import type { TestBody } from 'claude-code/testing'

// A made-up checkout: the mod must not care where the workspace lives or what
// its folder is called.
const ROOT = '/work/open-data-clone'

const engine = (on: Parameters<TestBody>[1], status: (string | undefined)[], cwd = ROOT) => {
  on('ui.status', (_, e) => {
    status.push(e.text)
    return { value: undefined }
  })
  // Stands for the engine's footer labels: the modes joined, as it draws them.
  on('ui.render', ($, e) => {
    const { Text } = $.ui.resolve(e)
    return h(Text, null, (e.props as { modes: readonly string[] }).modes.join(' & '))
  })
  on('tool.call', () => ({ result: {} }))
  on('ui.open', () => ({ value: { isPlaced: true } }))
  on('session.cwd', () => ({ value: cwd }))
  on('fs.exists', (_, e) => ({ value: e.path === `${ROOT}/data` }))
  on('fs.list', () => ({ value: [] }))
}

// The footer's right-hand mode labels as drawn, with the engine's own "focus" before the mod's.
const modes = async ($: Parameters<TestBody>[0]) => {
  const ui = await $.ui.mount({ plugin: 'opendata-mod', component: 'SessionMode', props: { modes: ['focus'] }, surface: 'terminal' })
  const text = (await ui.find({ type: 'Text' }))?.text
  await ui.unmount()
  return text
}

test('a path under data/<topic>/ names the topic, shown at the right of the footer', async ($, on) => {
  const status: (string | undefined)[] = []
  engine(on, status)

  expect(await modes($)).toBe('focus')
  await $.tool.call({ tool: 'Read', file_path: `${ROOT}/data/carbon-emissions/notes.org` })
  expect(await modes($)).toBe('focus & Researching: carbon-emissions')
  await $.tool.call({ tool: 'Bash', command: 'python3 -I x.py data/housing-supply/cso-NDQ06/2026-10-18.csv' })
  await $.tool.call({ tool: 'Bash', command: 'python3 -I x.py data/housing-supply/cso-HSM14/2026-10-18.csv' })
  expect(await modes($)).toBe('focus & Researching: housing-supply')

  // Nothing goes on the left-hand status entry ("opendata-mod: ...") any more.
  expect(status.filter((t) => t !== undefined)).toEqual([])
})

test('the root is found from a session folder below it', async ($, on) => {
  engine(on, [], `${ROOT}/cso-ie-mcp/src`)

  await $.tool.call({ tool: 'Read', file_path: `${ROOT}/data/rental-housing/notes.org` })

  expect(await modes($)).toBe('focus & Researching: rental-housing')
})

test('flat data/ files and nested data/ folders are ignored', async ($, on) => {
  engine(on, [])

  await $.tool.call({ tool: 'Read', file_path: `${ROOT}/data/plot_sei03.py` })
  await $.tool.call({ tool: 'Read', file_path: `${ROOT}/data-gov-ie-mcp/data/old/x.csv` })
  await $.tool.call({ tool: 'Read', file_path: '/elsewhere/project/data/other/x.csv' })

  expect(await modes($)).toBe('focus')
})
