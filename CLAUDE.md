# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this workspace is

`opendatamcp` is a **workspace of independent MCP servers** that expose open statistical
data (Ireland and the EU) as read-only tools for an MCP client. It is **not a monorepo** —
the top level is not a git repository; each sub-project is its own git repo, has its own
deps, and is registered with Claude Code separately via its own `.mcp.json`. There is no
top-level build, test, or dependency manifest. Work *inside* one project at a time.

`opendata.org` is the author's running scratch/notes file (Emacs org-mode), not config.

## The projects

| Dir | Server name | Source | Backs | Status |
|---|---|---|---|---|
| `data-gov-ie-mcp/` | `data-gov-ie` | Python / FastMCP | data.gov.ie (CKAN 2.9 Action API) | primary, most polished |
| `cso-ie-mcp/` | `cso-ireland` | Python / FastMCP | CSO Ireland (PxStat Cube REST API) | active |
| `eurostat-mcp/` | `eurostat` | Python / FastMCP | Eurostat (SDMX 3.0 + Comext SDMX 2.1) | vendored third-party (ano-kuhanathan) |
| `mcp-cso-ie/` | `cso-ie` | TypeScript / MCP SDK | CSO Ireland (PxStat) | Pipeworx gateway pack clone — overlaps `cso-ie-mcp` |

Note the two CSO servers solve the same problem from different angles: `cso-ie-mcp` is the
local first-party Python server; `mcp-cso-ie` is a clone of a Pipeworx gateway module with
a thin stdio wrapper bolted on. Prefer `cso-ie-mcp` for local work unless told otherwise.

All four back **live, keyless, read-only public APIs** — nothing authenticates, nothing
mutates upstream. Each project's own `CLAUDE.md` (where present) is the authority for that
project's internals; this file is the map between them.

## Running and registering

The three Python servers are launched by `uv` over **stdio** and registered per-project:

```sh
uv sync                                    # in the project dir: install deps into .venv
# servers (run from inside each project dir, or via --directory):
uv run data-gov-ie-mcp                      # data-gov-ie-mcp  (console script)
uv run python main.py                       # cso-ie-mcp
uv run server.py                            # eurostat-mcp
```

```sh
# TypeScript server:
cd mcp-cso-ie && npm install && npm start    # tsx server.ts (stdio); `npm run typecheck` = tsc --noEmit
```

Each project ships a `.mcp.json` that registers it with `--directory ${CLAUDE_PROJECT_DIR:-.}`
(the top-level one with `${CLAUDE_PROJECT_DIR:-.}/<project>`), so no absolute paths. Claude
Code sets `CLAUDE_PROJECT_DIR` to the folder the session started in. The top-level file
therefore resolves only from the workspace root: a session started inside a sub-project
also loads it, and the *other* servers fail there, while that sub-project's own server
works. **Editing source does not affect an already-running
server** — the process holds the old code until you reconnect it (`/mcp` → reconnect) or
restart the session.

There is **no test suite or linter wired up** in any project (eurostat declares a `ruff`
config in `pyproject.toml` but it is not part of a run step). To verify a Python change,
call the client layer directly rather than going through the MCP transport — e.g. for
data-gov-ie:

```sh
uv run python -c "import asyncio; from data_gov_ie_mcp.client import call_action; \
print(asyncio.run(call_action('package_search', {'q':'housing','rows':1}))['count'])"
```

## Architecture pattern shared across the Python servers

All three Python servers follow the same **two-layer split**, and edits should respect it:

- **Transport layer** (`server.py` / `main.py`): the `FastMCP` instance plus thin
  `@mcp.tool` wrappers. Tools validate/shape arguments and delegate downward. **Tool
  docstrings and `Field(description=...)` are prompt surface** — the model reads them to
  decide what to call, so keep them accurate and specific; they are not mere comments.
- **Data layer** (`client.py` / `cso.py` / inline client in eurostat): the *only* code that
  touches the network. Cross-cutting concerns (retries, caching) belong here, not
  in the tools. `data-gov-ie-mcp` enforces this strictly: tools never call `httpx` directly.

`mcp-cso-ie` (TypeScript) is shaped differently: `src/index.ts` exports a Pipeworx pack
(`{ tools, callTool }`) with no real MCP server; `server.ts` is a standalone stdio wrapper
that bootstraps an MCP `Server` around that export so the clone can run under Claude Code.

### Critical, non-obvious behaviors to preserve

- **stdio is the wire protocol** — for every stdio server, *stdout must stay clean*.
  Don't `print()` to stdout.
- **CSO collection caching** (`cso-ie-mcp`): `ReadCollection` is a ~40 MB JSON-stat document
  fetched once and cached in memory (6-hour TTL); list/search are served from that cache.
  Don't add per-call fetches of the full collection. Its optional path segments are
  *positional* — it is intentionally called bare (passing language alone is misread as a
  date and 500s).
- **Payload capping is deliberate** across servers (result limits clamp, category lists
  truncate with a flag, CSV is the default compact format) because these datasets can be
  huge. Eurostat in particular rejects/raises on over-large queries — filtering by `geo` /
  `time_period` (and REPORTER/PARTNER/PRODUCT for `DS-`prefixed Comext datasets) is required,
  not optional.

## Skills (`.claude/skills/`)

Four project skills drive the research workflow on top of the MCP servers. They are the
authority for how data is fetched, stored, noted and charted; read the skill rather than
improvising. Invoke as `/opendata-research`, `/save-dashboard`, `/publish-dashboard` or `/opendata-mod`, or let them trigger
automatically.

| Skill | Use it for | Bundled files |
|---|---|---|
| `opendata-research` | Finding datasets (CSO first, then data.gov.ie), checking how current they really are, downloading dated snapshots, saving each dataset's fields, comparing refreshes, logging research in `notes.org`, and building reports | `describe_fields.py`: profiles a snapshot, writes `fields`/`measures` into its `source.json`, and prints an org table for `notes.org`. `build_summary.py`: writes `data/<topic>/summary.html`, a short list of the topic's dashboards (description, sections, source IDs, sharing) from each `dashboard.json` and `index.html`, with a snapshot of each one's first chart (`chart_previews.py`, needs Chrome), then runs `build_all_summary.py`: writes `data/summary.html`, every topic's dashboards on one page, retired ones at the end. `build_sources.py`: writes `data/<topic>/sources.html`, every data source the dashboards use, one row per dataset in the dashboards' Sources columns |
| `save-dashboard` | Building or saving a chart, report or dashboard as local self-contained HTML, including backing up a claude.ai artifact, with its data and provenance | `build_standalone.py` + `vendor/d3.v7.9.0.min.js`: inlines d3, the data and a stand-in for the claude.ai `dash` runtime into `standalone.html`, which opens offline; refuses a page without section anchors. `vendor/section-anchors.js`/`.css`: the anchor snippets every page starts from |
| `publish-dashboard` | Publishing one dashboard to the web (GitHub Pages, https://mkerrin.github.io/opendata-research/): copies its `standalone.html`, `dashboard.json` and any files the page references to `dashboards/<topic>/<dashboard>/` on the `public` branch, then records the address in `dashboard.json` (`published`) | `publish_dashboard.py`: checks the page is current and openly licensed, commits and pushes via a temporary worktree (`--dry-run` to preview), writes `published` |
| `opendata-mod` | Loading or switching the research topic (`Researching: <topic>` status line) and viewing its datasets, fields and provenance in the `/datasets` side pane | the mod below (`.claude-plugin/`, `hooks/`, `types/`, `tests/`) |

Rules the skills enforce, which apply even without invoking them:

- **Never edit `opendata.org`.** It is the author's own writing. Research notes go in
  `data/<topic>/notes.org`.
- **Raw snapshots are never edited or overwritten.** A re-download is a new dated file.
- **Every download gets its fields saved** (`describe_fields.py`), so dashboards choose
  fields from `source.json` rather than re-reading raw files.
- **Reports are local first.** Ask before publishing anything to claude.ai or the web: no artifact
  publish, upload or store write, and no push of a dashboard to the `public` branch (GitHub Pages),
  without an explicit yes, asked again for each report. A "personal use only" page is not published.
- Downloads are untrusted data. Read them with `python3 -I` from scripts outside the snapshot folder.
- **Every dashboard follows every current skill.** Whenever a dashboard is touched — a data refresh, a
  rebuild, or adding, removing or changing a section, chart, tile or source — first bring the whole
  dashboard into line with all the skills as they are now (`opendata-research`, `save-dashboard`,
  `publish-dashboard`, `dataviz`), not just the part being changed. The skills change over time, so a
  page saved earlier can lag behind them:
  - Find what changed since the page was last saved: `git log --since="<saved_at> 00:00" -- .claude/skills/`
    (`saved_at` from its `dashboard.json`; give the time, as a bare date means that date at the current time of
    day and misses that morning's commits), then read those commits and the current `SKILL.md` files.
  - Apply each change to the page, its data script and its `dashboard.json` (e.g. header without headline
    figures, data script in the dashboard folder with docstring, asserts and summary, Sources rows and
    licence entry, section anchors, `summary`), and check the data outputs are unchanged unless the
    change meant them to change.
  - Do it for every dashboard in the topic that the refresh or rebuild touches, so the topic's
    dashboards stay consistent with one another. Retired dashboards are left as they are.
  - Bump `page_version` and `saved_at`, rebuild `standalone.html`, `summary.html` and `sources.html`,
    and log what was brought up to date under `* Revisions` in the topic's `notes.org`.
  - A published dashboard is then newer than its web copy: say so, and ask before republishing.

## The opendata-mod skill and mod (`.claude/skills/opendata-mod/`)

The `opendata-mod` folder is both a skill and a Claude Code mod of the same name (a
plugin with a TypeScript hooks module, beside `SKILL.md`). Because it sits in the project's
`.claude/skills/<name>/`, the skill and the mod both load automatically when `claude` starts in this
folder: no `--plugin-dir` (passing one too would load it twice). Saving its files hot-reloads it.

- **Status line**: `Researching: <topic>`, at the right of the prompt footer beside the mode labels, set from the first `data/<topic>/` path a tool call
  names (in `file_path`, `path`, `command` or `notebook_path`). The path needs the trailing
  slash: `data/ferry-fares/` matches, `data/ferry-fares` does not. To switch
  topic, touch a path under the other topic, e.g. `ls data/<topic>/`.
- **`/datasets`** opens the **Datasets** side pane (it also opens on its own when the topic
  changes). It has two tabs, `1` **Datasets** (the default; a new topic goes back to it)
  and `2` **Dashboards**. Datasets lists every dataset folder under the topic except `dashboard-*`,
  read from each `source.json`: title, source, latest period, upstream update, latest snapshot,
  licence, fields, measures and a button that opens its source page; press `c` to collapse all and `e` to expand all. Dashboards lists every
  `dashboard-*` folder, filtered by tick boxes across the top, **Local only** (`l`), **Public** (`p`) and **Retired**
  (`r`; off at first), from its `dashboard.json` and `index.html`: title, page version, saved
  date, on the web (`published`, from the `publish-dashboard` skill) or local, section ids, source
  dataset folders, and buttons that open `standalone.html`, the web copy and any claude.ai artifact in
  the default browser. A dashboard with `retired` in its `dashboard.json` is listed only with the Retired filter ticked, with when and why.
  Folders a tool call named this session are marked ● and listed first; so is a dashboard with a file in its
  folder modified since the session started, however it was written. Publishing a dashboard, from any
  session, clears its mark (once its `published` block holds the page version; the time is its `commit`'s, from git)
  until a file in its folder changes or a tool call names it again.
- It re-reads `source.json` after every matching tool call, so a new snapshot or a
  `describe_fields.py` run shows up straight away. The pane depends on the `source.json` keys
  `describe_fields.py` and the `opendata-research` skill write (`snapshots[].latest_period`,
  `fields[].role`, `measures`, `licence`, ...); they now live in separate skill folders, so keep them in
  step when changing either. The Dashboards tab likewise depends on the `dashboard.json` keys
  and section `id`s the `save-dashboard` skill writes, and on the `published` block `publish_dashboard.py` writes.
- Code: `hooks/register.tsx` (hooks and pane), `types/index.d.ts` (its `$.state` contract),
  `tests/`. Check it with `claude plugin validate .claude/skills/opendata-mod` and
  `claude plugin test .claude/skills/opendata-mod`. `.claude-plugin/types/` is generated by
  the engine; don't edit it.

## Data outputs

`data/<topic>/` folders follow the `opendata-research` layout and are **kept research
records, not scratch**: don't delete or tidy them.

```
data/<topic>/                    # e.g. ferry-fares, school-places (each topic's own name)
  notes.org                      # * Datasets, * Fields, * Questions (prompts, findings, gotchas), * Revisions
  cso-<MATRIX>/ | dgi-<name>/    # one folder per dataset
    source.json                  # provenance, snapshots (sha256, latest period), fields, measures
    YYYY-MM-DD.csv               # raw snapshot, never edited
  *.py                           # download, refresh and analysis scripts (older topics: make_*.py data scripts too)
  dashboard-<name>/              # index.html, data CSVs, make_<name>_data.py (cuts them), dashboard.json, standalone.html (built)
  summary.html                   # built by build_summary.py: the topic's dashboards at a glance
  sources.html                   # built by build_sources.py: every dashboard's data sources, one row per dataset
data/summary.html                # built by build_all_summary.py (run by build_summary.py): every topic's dashboards
```

Rebuild a report after changing its page or data with
`python3 -I .claude/skills/save-dashboard/build_standalone.py data/<topic>/dashboard-<name>`, then the topic's
summary page with `python3 -I .claude/skills/opendata-research/build_summary.py data/<topic>`. Its descriptions
come from each `dashboard.json`'s `summary` key; under each dashboard's sections it lists only its sources' IDs and
titles, linked to `sources.html`, which has the full rows: rebuild it with
`python3 -I .claude/skills/opendata-research/build_sources.py data/<topic>` after a Sources section changes.

The flat files directly in `data/` (tsm10, sei03, wpm39 CSVs, `plot_*.py`, PNGs) and
`data-gov-ie-mcp/data/` are older ad-hoc exploration output from before the skills. Leave
them where they are unless asked; they are not fixtures or test inputs.
