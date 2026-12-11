# opendata-research workspace

A [Claude Code](https://claude.com/claude-code) powered workspace for
exploring, analysing and visualising online open data.

The workspace provides Claude with guidance and tools to discover
datasets, download data, combine sources, run analyses and create
visualisations in a consistent way.

Reproducibility is a central goal. The research process tracks where
datasets come from, their licences and when they were
downloaded. Original data files are preserved as dated snapshots
rather than overwritten. Claude also generates scripts to replay the
analysis, making it easier to check, share and update the results
later.

For now I am concentrating on open datasets from Ireland and Europe. I
will try to publish selected dashboards at
https://mkerrin.github.io/opendata-research/ when the results are
noteworthy and the dataset licence permits publication.

## What can you do?

Just use Claude Code as normal. Ask questions in plain language and Claude will help find the relevant data and carry out the research.

- "Find CSO data on new house completions by county"
- "How current is the rent index data, and when was it last updated?"
- "Download the vacancy data and chart it as a dashboard"
- "Compare Irish electricity prices with the EU average"
- "Publish the electricity prices dashboard"

The skills can also be run by name:

| Command              | What it does                                                    |
|----------------------|-----------------------------------------------------------------|
| `/opendata-research` | Find and download datasets, record their fields, and keep notes |
| `/save-dashboard`    | Build a chart or dashboard as a self-contained HTML file that opens offline       |
| `/publish-dashboard` | Publish a dashboard to the web, on this repo's GitHub Pages site                  |
| `/opendata-mod`      | Switch research topic. `/datasets` opens a side pane listing the topic's datasets |

### MCP and data access

I use MCP servers to give Claude structured access to some data
APIs. These provide convenient ways to discover and retrieve datasets
from the CSO, data.gov.ie and Eurostat.

You don't have to use MCP, though. Claude can also use its normal web
search capabilities to discover data sources and find datasets. I've
found that it can often find quite a lot of useful material this way.

| Source               | MCP server    | Repository                                                            |
|----------------------|---------------|-----------------------------------------------------------------------|
| CSO Ireland (PxStat) | `cso-ireland` | [mkerrin/cso-ie-mcp](https://github.com/mkerrin/cso-ie-mcp)           |
| data.gov.ie (CKAN)   | `data-gov-ie` | [mkerrin/data-gov-ie-mcp](https://github.com/mkerrin/data-gov-ie-mcp) |
| Eurostat (SDMX)      | `eurostat`    | [mkerrin/eurostat-mcp](https://github.com/mkerrin/eurostat-mcp)       |

### Coming back to your research

Research is saved locally in `data/<topic>/` and persists between Claude Code sessions.

To pick up where you left off, start Claude Code in the
opendata-research folder and ask it to load a topic by name:

- "Load energy data"
- "Switch to the housing-supply research"

Claude loads the topic and summarises its datasets, including where they came from, how many snapshots are available and the latest data period.

The status line shows `Researching: <topic>`.

To refresh the data, just ask:

- "Refresh the energy datasets"
- "Is there newer data for cso-MSM01?"
- "Refresh data"

Claude downloads each dataset again. If nothing has changed, it keeps
no duplicate and says so.  If something has, it saves the download as
a new dated snapshot, reports new periods, revised values and removed
rows, re-runs the topic's scripts, notes whether the findings changed,
and logs the refresh in `notes.org`. Dashboards built from the changed
data are regenerated too.

### The Datasets pane

Run `/datasets` to open the **Datasets** side pane. It also opens by itself when you load or switch research topic. It has two tabs:

- **Datasets** (`1`, the default) lists each dataset in the topic with its title, source,
  latest period, when the source last updated it, your latest snapshot, and its fields and
  measures, with a button that opens the source's own page. Press `c` to collapse all and
  `e` to expand all.
- **Dashboards** (`2`) lists the topic's dashboards with their page version, sections and
  source datasets, and a button that opens each one in your browser. A published dashboard
  also shows its web version and a button that opens the published copy.

Datasets and dashboards used in this session are marked ● and listed first. The pane updates
as soon as a new snapshot is saved.

Here's what the Datasets pane looks like:

![Claude Code with the Datasets pane open beside the chat, after a refresh of the electricity-prices topic](dataset-screenshot.png)

### Where results go

Each topic also has a notes.org file containing the research questions, findings and data-specific gotchas from earlier sessions.

Each research topic gets its own folder under `data/`:

```
data/<topic>/
  notes.org              research log: datasets, fields, questions, findings
  cso-<TABLE>/           one folder per dataset
    source.json          where it came from, snapshots, fields
    YYYY-MM-DD.csv       dated download, never edited
  dashboard-<name>/
    standalone.html      open this in any browser
```

Downloads are never overwritten: fetching a dataset again saves a new dated file, so you can
compare releases. Dashboards are saved locally. Claude asks before publishing anything to
claude.ai or the web.

Each topic also gets a `summary.html` listing its dashboards: what each one shows, its
sections, whether it can be shared, and whether it is published on the web, with a link if
it is.

### Publishing a dashboard

Ask Claude to publish a dashboard, or run `/publish-dashboard`, and it goes on this repo's
GitHub Pages site, https://mkerrin.github.io/opendata-research/:

- "Publish the electricity prices dashboard"
- "Show what publishing the spot prices dashboard would change"
- "Republish the Europe dashboard with the new data"

Claude first checks the dashboard's licence and refuses one that is for personal use only,
checks the page is up to date, and shows what would change. It publishes only when you say
yes, for that dashboard and that time.

Publishing copies the dashboard's `standalone.html` and `dashboard.json` to
`dashboards/<topic>/<dashboard>/` on the `public` branch and pushes it. It also updates the
site's index pages: the home page lists every published topic and dashboard, and each topic
has its own page with each dashboard's summary and links to its sections. The published page
gets breadcrumb links at the top back to its topic page and the home page.

The published address is saved in the dashboard's `dashboard.json`, so `summary.html` and the
Datasets pane show which dashboards are on the web, and flag a local dashboard that has
changed since it was published.

## Requirements

- [Claude Code](https://docs.claude.com/en/docs/claude-code)
- [uv](https://docs.astral.sh/uv/) (it installs Python 3.12 if you don't have it)
- git (uv uses it to fetch the servers from GitHub)

## Install

1. Clone this repo:

   ```sh
   git clone https://github.com/mkerrin/opendata-research.git
   cd opendata-research
   ```

2. Create `.mcp.json` in the `opendata-research` folder to register the servers. `uvx`
   fetches each server from GitHub and runs it, so there is nothing to clone, install or
   `uv sync`:

   ```json
   {
     "mcpServers": {
       "cso-ireland": {
         "type": "stdio",
         "command": "uvx",
         "args": ["--from", "git+https://github.com/mkerrin/cso-ie-mcp", "cso-ie-mcp"]
       },
       "data-gov-ie": {
         "type": "stdio",
         "command": "uvx",
         "args": ["--from", "git+https://github.com/mkerrin/data-gov-ie-mcp", "data-gov-ie-mcp"]
       },
       "eurostat": {
         "type": "stdio",
         "command": "uvx",
         "args": ["--from", "git+https://github.com/mkerrin/eurostat-mcp", "eurostat-mcp"]
       }
     }
   }
   ```

   The first start is slower while uv downloads each server; after that it runs from
   uv's cache.

3. Start Claude Code in the folder and approve the three servers when it asks:

   ```sh
   claude
   ```

   Run `/mcp` to check that `cso-ireland`, `data-gov-ie` and `eurostat` are connected. The
   skills in `.claude/skills/` load on their own.

## Notes

- To get the latest servers, fetch each one again with `--refresh`, e.g.
  `uvx --refresh --from git+https://github.com/mkerrin/cso-ie-mcp python -c ''`, then run
  `/mcp` and reconnect them or restart Claude Code. A running server keeps the old code.
- To work on a server's code, clone its repo and point `.mcp.json` at the clone with
  `"command": "uv", "args": ["run", "--directory", "${CLAUDE_PROJECT_DIR:-.}/<clone>", "<command>"]`.
  Claude Code sets `CLAUDE_PROJECT_DIR` to the folder it was started in, so a clone inside
  `opendata-research` needs no absolute path.
- Eurostat datasets can be very large. Ask for specific countries and years.
- `CLAUDE.md` has the technical details of how the workspace and servers fit together.
