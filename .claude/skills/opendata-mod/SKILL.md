---
name: opendata-mod
description: Show which open-data research topic (data/<topic>/) the session is on, and list that topic's datasets, fields and provenance in the Datasets side pane. Use when asked to load, open, switch to or show a research topic or its datasets, or to explain the "Researching:" status line or the /datasets pane.
---

# Datasets

This folder is a skill and a Claude Code mod named `opendata-mod`. Claude Code loads both
automatically from the project's `.claude/skills/opendata-mod/`. The mod shows the current
research topic and its datasets. It only reads files: it never fetches, downloads or writes
data. That is the `opendata-research` skill's job.

## Loading or switching a topic

The topic is the first `data/<topic>/` path a tool call names in `file_path`, `path`,
`command` or `notebook_path`. The trailing slash is required: `data/ferry-fares/`
matches, `data/ferry-fares` does not. To load or switch topic, name a path under it:

```sh
ls data/<topic>/
```

An absolute path works too (`<workspace>/data/<topic>/`), whatever the checkout folder is
called: the workspace is the session's folder or the nearest folder above it with a `data/`.

The footer then reads `Researching: <topic>` on its right, beside the mode labels, and the **Datasets** pane opens.

After loading a topic, give a short summary of what the pane shows. Read each
`data/<topic>/*/source.json` and report its title, source, number of snapshots, latest
snapshot and latest period. Skip `dashboard-*` folders there, and list the dashboards
(from each `dashboard-*/dashboard.json`: title, page version, saved date) separately.

## The pane

- `/datasets` opens it. It also opens by itself when the topic changes.
- Two tabs, under the topic header: **Datasets** (the default, hotkey `1`) and **Dashboards**
  (hotkey `2`). The pane goes back to Datasets when the topic changes.
- **Datasets**: each dataset folder under the topic, except `dashboard-*`, read from its
  `source.json`. The pane shows the dataset's title, source, latest period, upstream update,
  latest snapshot, publisher, units, licence (name on the summary line; one line with name, checked date and credit,
  requirements and restrictions when open), notes, fields, measures, and a button that opens the
  dataset's source page (`landing_page`) in the browser. Press `c` to collapse all and
  `e` to expand all.
- **Dashboards**: each `dashboard-*` folder, read from its `dashboard.json` and `index.html`. Three filters across
  the top choose which are listed, each a tick box with its count: **Local only** (`l`), **Public** (on the web,
  `p`) and **Retired** (`r`); local and public are ticked at first, retired not. Each dashboard shows its
  title, folder, page version, saved date, on the web (with its page version, and a note when the
  local page is newer), local only or published to claude.ai (or its `artifact_status`),
  the section ids (`#overview`, ...), the dataset folders its data is derived from (a `?` marks
  one with no folder under the topic), a button that opens `standalone.html` in the default
  browser (`xdg-open`, or `open` on macOS), and buttons that open the web copy and the claude.ai artifact in the browser. A missing
  `standalone.html` is flagged.
- **Retired** dashboards (`retired` in their `dashboard.json`, kept as records, see the `save-dashboard` skill) are
  listed only with the Retired filter ticked, dimmed, with a line saying when and why. The topic header counts
  them apart (`+1 retired`).
- Folders a tool call named this session are marked ● and listed first (datasets open).
- **Updated this session**: a dashboard with any file in its folder (page, data CSVs, `dashboard.json`,
  `standalone.html`) modified since the session started is marked `✎ updated`, with a line giving the time and the
  files, newest first, and listed before the others. It goes by the files' modification times, so a dashboard
  rebuilt by a script counts even when no tool call named its folder. The topic header and the Dashboards tab
  count them (`(2 updated)`, `Dashboards (8, 2 ✎)`). Publishing does not count: `publish_dashboard.py` keeps
  `dashboard.json`'s modification time.
- `source.json`, `dashboard.json` and `index.html` are read again after every tool call under
  the topic.

## Depends on

The pane reads the `source.json` keys that `opendata-research` and its `describe_fields.py`
write: `snapshots[]` (`file`, `fetched_at`, `upstream_updated`, `latest_period`, `rows`),
`fields[]` (`name`, `role`, `categories`, `min`/`max`, `blanks`, `distinct`, `first`/`last`)
and `measures[]` (`statistic`, `unit`, `min`/`max`). If you change one side, change the
other to match.

The Dashboards tab reads what the `save-dashboard` skill writes: `dashboard.json` (`title`,
`page_version`, `saved_at`, `artifact_url`, `artifact_status`, `retired`, `published` (`url`, `published_at`,
`page_version`, from the `publish-dashboard` skill), `datasets.*.derived_from` as a
string or list of `../<folder>/<file>` paths), the `id`s of `<header>` and `<section>` elements
in `index.html`, and `standalone.html`. Keep the two in step as well.
