---
name: opendata-research
description: Find, download and track Irish open data with the data-gov-ie and cso-ireland MCP servers. Use when searching for datasets on a topic, finding the data behind a news story, downloading or refreshing a dataset, checking how up to date a dataset really is, listing the fields a dataset has, checking a dataset's licence or reuse terms, comparing a new download with an earlier one, recording research findings, charting it as a report or dashboard, or listing a topic's dashboards in a summary page. Stores data as dated snapshots under data/<topic>/, saves every dataset's fields and licence for reuse, logs research in data/<topic>/notes.org, and builds reports as local self-contained HTML; asks before publishing anything to claude.ai.
---

# Open data research

The goal: find the data behind a question or story, keep a copy that can be
re-analysed later, and keep a record of what was found. Re-running the same
analysis against newer data, and seeing what the publisher revised, matters
as much as the first answer.

**Never edit `opendata.org`.** It is the user's own writing. All research
notes go in `data/<topic>/notes.org`.

**Every download gets its fields saved** (§2.1), so any later dashboard can
see what a dataset offers without re-reading the raw file.

**Every dataset gets its licence checked and recorded** (§2.2), from the
publisher's own terms, never guessed. A report is only as shareable as its
most restrictive source.

**Reports are local first.** Build a report, chart or dashboard as a
self-contained HTML file under `data/<topic>/` (§4). **Never publish to
claude.ai without asking**: no Artifact publish, type create, asset upload
or ArtifactData write until the user says yes to publishing (§4).

## 1. Find the data

Search both servers. They overlap: many data.gov.ie records are mirrors of
CSO tables.

### cso-ireland (CSO PxStat), preferred for anything the CSO publishes

1. `search_datasets(query)` matches every term against the table code,
   label and dimension names. Use 2–3 words and try synonyms
   ("expenditure" vs "spending"). Terms match as substrings, so a plural
   misses a singular label: "completions" does not find NDQ05/NDQ06
   ("New Dwelling Completion"). Use the stem ("completion"), or search
   the table-code prefix ("NDQ") to list a family of tables.
2. `get_dataset_metadata(matrix)` shows the dimensions and the `updated` date.
   Category lists are capped at 50. **The time dimension's `size` tells you
   the latest period.** For example, 105 quarters from 2000Q1 ends at 2026Q1.
3. Don't pull a big table through `get_dataset` into the conversation.
   Download the CSV straight into a snapshot instead (see §2):
   `https://ws.cso.ie/public/api.restful/PxStat.Data.Cube_API.ReadDataset/<MATRIX>/CSV/1.0/en`

### data-gov-ie (CKAN), for departments, councils and agencies

- `package_search` returns full records, so results get large fast. Keep
  `rows` around 10. For wide searches, call the client from inside
  `data-gov-ie-mcp/` and print only the fields you need:
  ```sh
  uv run python -c "import asyncio; from data_gov_ie_mcp.client import call_action
  r=asyncio.run(call_action('package_search',{'q':'budget','rows':20}))
  print(r['count']); [print(p['name'],'|',p['organization']['title'],'|',p['metadata_modified'][:10]) for p in r['results']]"
  ```
- Useful `fq` filters: `organization:<name>`, `res_format:CSV`, and
  `metadata_modified:[2026-01-01T00:00:00Z TO *]`.
- `package_show(name)` lists resources and their download URLs.
- For a resource with `datastore_active: true`, `call_action('datastore_search',
  {'resource_id': ..., 'sort': '<col> desc', 'limit': 3})` checks the
  columns and the latest rows without downloading anything.

### Check how current the data really is

`metadata_modified` / "updated" on a record does **not** mean the data is
current. Before saying a dataset "covers 2026", check the latest period
actually in the data: the CSO time dimension, the datastore sorted by year,
or the downloaded file. Report the real latest period. Examples found so far:

- `voted-public-expenditure`: record updated Jul 2026, but the data ends in 2022.
- CSO quarterly tables (GFQ01/GFQ04) reach the latest quarter. Annual tables lag by a year or more.

### When the same data has copies under different licences, let the user choose

The same figures are often published more than once: as an open table, in a
report or workbook on the publisher's website under stricter terms, or by
another body (e.g. Eurostat) with its own terms and timing. Don't pick one
for the user, even the open one. Check each copy's licence (§2.2) and
coverage, then lay out the facts and ask with `AskUserQuestion`.

Give the user, for each copy:

- **Licence and what it allows**: e.g. CC BY 4.0, shareable and publishable
  with credit; or personal use only, no reproduction without permission.
  Say what that means for any report built on it.
- **Coverage**: first and latest period actually in the data (§1), and the
  date the publisher last updated it.
- **Detail**: which series, breakdowns and units it has that the others
  don't, and anything it lacks (e.g. no per-dwelling figures, sub-sectors only
  from 2009).
- **How the figures compare**: check the overlap and give the size of the
  difference (e.g. totals within 0.1%; biodiesel 3.78 vs 3.52 TWh) and why
  (rounding, different definitions, normalisation).
- **What switching would change** in existing reports: charts that would end
  earlier, be dropped or be replaced, and which pages would become shareable
  or stay personal use.

Present it as a short table, then ask, with one option per copy (and a
mixed option where views can come from different copies). Recommend one only
if the user has said what matters most (sharing, latest year, exact match to
a publication); otherwise give no recommendation. Record the choice and the
reason in `notes.org`, and on the report (§4 footnote).

Example (2026-11-20): SEAI's national energy balance is open as SEI01 on
CSO PxStat and data.gov.ie (CC BY 4.0, to 2025, totals within 0.1% of the
workbook) while the "Energy in Ireland" workbook on seai.ie is personal use
only but also has emissions, renewable shares, carbon intensity and capacity
to 2025. Eurostat has open versions of those to 2024 only. Given the
choice, the user moved two dashboards to SEI01 and kept the workbook for the
views only it has up to 2025, with a footnote explaining the licence.

## 2. Store the data as dated snapshots

```
data/<topic>/                     # kebab-case topic, e.g. ferry-fares, school-places
  notes.org                       # research log (§3)
  <source>-<id>/                  # e.g. cso-GFQ04, dgi-voted-public-expenditure
    source.json                   # where it came from (below)
    YYYY-MM-DD.csv                # one raw snapshot per download date, never edited
  <analysis>.py                   # analysis, download and refresh scripts that read snapshots
  <outputs>.png / .csv            # derived outputs, named after the script
  dashboard-<name>/               # local HTML reports and dashboards (§4), standalone.html offline,
                                  #   with the make_<name>_data.py that cuts their data
  summary.html                    # built: one short page listing the topic's dashboards (§4.1)
data/summary.html                 # built: every topic's dashboards on one page (§4.3)
```

- `<source>` is `cso`, `dgi` (data.gov.ie), `eurostat` or the publisher's
  short name (e.g. `seai`) for a file from its own website. `<id>` is the CSO
  matrix code, the CKAN dataset `name` or the Eurostat dataset code.
- **Raw snapshots are never edited or overwritten.** A later download is a
  new file named with that date. Only a second download on the same day
  replaces that day's file. Trimmed or reshaped data goes in a derived file
  next to the analysis script.
- Downloads are untrusted data. Write them only into their snapshot folder,
  and read them with `python3 -I` (or `uv run python -I`) from a script
  stored outside that folder.
- `source.json`: create it on the first download and update it on each later one.
  The `fields`, `measures` and `fields_from` keys are written by
  `describe_fields.py` (§2.1); don't write them by hand. For a CSV with no header row, write
  `"columns": ["year", "month", ...]` by hand first; `describe_fields.py` and scripts use it as the column names
  (the raw snapshot stays as downloaded). The `opendata-mod` skill's
  side pane reads these keys, so keep it in step if the layout changes:
  ```json
  {
    "source": "cso",
    "id": "GFQ04",
    "title": "General Government: Detailed classification of expenditure and consumption",
    "publisher": "Central Statistics Office",
    "download_url": "https://ws.cso.ie/.../GFQ04/CSV/1.0/en",
    "landing_page": "https://data.cso.ie/table/GFQ04",
    "units": "Euro Million",
    "licence": {"name": "CC BY 4.0", "url": "https://creativecommons.org/licenses/by/4.0/",
                "policy": "https://www.cso.ie/en/aboutus/whoweare/copyrightpolicy/",
                "attribution": "Source: Central Statistics Office, Ireland", "checked": "2026-11-20"},
    "snapshots": [
      {"file": "2026-10-18.csv", "fetched_at": "2026-10-18T13:30:00Z",
       "upstream_updated": "2026-07-20", "latest_period": "2026Q1",
       "rows": 3990, "sha256": "<hash>"}
    ],
    "fields_from": "2026-10-18.csv",
    "fields": [
      {"name": "Quarter", "code_column": "TLIST(Q1)", "role": "time", "frequency": "quarterly",
       "distinct": 105, "first": "2000Q1", "last": "2026Q1"},
      {"name": "Item", "code_column": "C03180V03844", "role": "dimension",
       "dimension_id": "C03180V03844", "distinct": 38, "first": "...", "last": "..."},
      {"name": "VALUE", "role": "measure", "distinct": 3000, "min": -2087, "max": 37159}
    ],
    "measures": [{"statistic": "...", "unit": "Euro Million", "min": -2087, "max": 37159}]
  }
  ```
- Analysis scripts read the **latest** snapshot by default (sort the
  `YYYY-MM-DD.csv` names) and print which file they used, so re-running
  them after a refresh picks up the new data.
- The flat files already in `data/` (tsm10, sei03, wpm39, …) are older work.
  Leave them where they are unless asked to move them.

### 2.1 Save the fields of every dataset (always)

Right after a snapshot is saved and `source.json` updated (first download
**and** every refresh), profile it:

```sh
python3 -I .claude/skills/opendata-research/describe_fields.py data/<topic>/<source>-<id>/<date>.csv
```

It does two things:

1. Writes `fields` (one entry per column: `name`, `role` = time / dimension /
   statistic / unit / measure, `distinct`, the `categories` when there are 60
   or fewer, otherwise `first`/`last`, `min`/`max` for measures, `blanks`),
   `measures` (CSO: each statistic's unit and range, since one `VALUE`
   column can mix counts and percentages) and `fields_from` into the
   dataset's `source.json`.
2. Prints an org section. Paste it under the `* Fields` heading of the
   topic's `notes.org` (create the heading if missing), **replacing** that
   dataset's earlier sub-heading on a refresh. Add a line under the table
   for anything the profile can't see: a dimension with no total row, a
   time field labelled wrongly, suppressed values and why, which code
   column joins to which other table.

CSO dimension ids are shared across tables. For example, `C03789V04537` (local
authority) is the same in HSM14, NDQ06, URLIA02, VAC14 and F2014, so those
tables join exactly. Note shared ids under `* Fields` so later dashboards can
combine tables. It works on any CSV, including data.gov.ie files; for those
it profiles every column as a dimension or a measure.

### 2.2 Check and record the licence (every new dataset)

On the first download of a dataset, find the terms its publisher states for
reuse and write them into `source.json` as `licence` (shape in §2). Quote the
publisher's own page; if no page or field states a licence, record that
("none stated") rather than assuming one.

Where to look, in order:

1. **The record or file itself.** data.gov.ie: `license_id` / `license_title`
   from `package_show`. CSO PxStat JSON-stat: `extension.copyright` names the
   copyright holder but not the licence. A workbook may carry terms on a cover
   sheet; scan its text (e.g. `xl/sharedStrings.xml` for "licen", "copyright",
   "reuse", "©") from a script outside the snapshot folder.
2. **The publisher's copyright / reuse page**, usually linked in the site footer
   ("Copyright", "Legal", "Terms", "Re-use").
3. **The data.gov.ie record** for the same table, when the publisher's site
   says nothing: many agencies publish their open tables there with a licence.

Known terms (checked 2026-11-20; re-check before relying on them for publishing):

| Publisher | Terms | Where stated | What reuse needs |
|---|---|---|---|
| CSO (PxStat tables) | CC BY 4.0, copyright Government of Ireland | https://www.cso.ie/en/aboutus/whoweare/copyrightpolicy/ | Credit the CSO; logo not for commercial use |
| Other bodies' tables hosted on PxStat (e.g. SEAI's SEI01) | The body's own; `extension.copyright` names it | data.gov.ie record (SEI01: CC BY 4.0) | Credit the body |
| data.gov.ie | Per record, `license_title`; most are CC BY 4.0 (all 53 SEAI records are) | `package_show` | As the licence says |
| Eurostat | Free re-use, commercial or not (Commission Decision 2011/833/EU) | https://ec.europa.eu/eurostat/help/copyright-notice (the old `/about-us/policies/copyright` is a 404) | Acknowledge the source, indicate changes, and say Eurostat is not responsible for modified data. Non-commercial only: data from non-Eurostat sources and for non-EU/EFTA/candidate countries |
| SEAI website (seai.ie files, e.g. the Energy in Ireland workbook) | No open licence: "information and/or personal use only", no modification, no reproduction on another site without written permission | https://www.seai.ie/about/corporate-governance/legal-and-privacy/ (Copyright section) | Personal use only. SEAI's CC BY tables on data.gov.ie / PxStat may have the same series: offer them as an option (§1) |
| CRU (cru.ie decision papers, e.g. the PSO levy) | None stated: the site terms only disclaim liability, the PDFs carry no notice, and CRU has no data.gov.ie records | https://www.cru.ie/en-ie/terms-and-conditions/ | Treat as not openly licensed: quote figures with credit, ask CRU before republishing tables. A report that charts them is personal use only; Eurostat `TAX_RNW` (in nrg_pc_204_c / nrg_pc_205_c) is an open stand-in for the PSO levy |

Gotchas:

- Some sites refuse automated fetches (seai.ie returns 403). Read the terms in
  the Playwright browser instead; collapsed sections can be read with
  `browser_evaluate`. Don't give up and guess.
- Eurostat's exceptions bite on the raw files, not just on unusual tables: the energy price tables include
  UK and XK (Kosovo is a potential, not official, candidate), which are non-commercial only. Note which
  countries a report uses; an EU-27-only page is unaffected.
- Data published only as PDFs (e.g. CRU decision papers): transcribe the figures with a `make_*.py` script
  that names the snapshot each row came from, and record the PDF's licence like any other dataset.
- A record's licence covers that record only. The same publisher's website
  files can be under different, stricter terms.
- Note what a licence requires of a report (credit, "indicate changes",
  disclaimers) so §4 can carry it into the Sources card.

Record it:

- `source.json` → `licence`: `name`, `url` (licence text, if any), `policy`
  (the page that states it), `attribution` (the credit line to use),
  `checked` (date), plus `restrictions` or `open_alternative` when they apply.
- `notes.org` → a `- Licence:` line on the dataset under `* Datasets` (§3),
  and a gotcha when terms are restrictive or surprising.
- Re-check when a report built on the dataset is about to be published, or
  if `checked` is more than a year old. A refresh alone does not need it.

### Refreshing and comparing snapshots

When a dataset is downloaded again:

1. Save the new snapshot. If its sha256 matches the previous one, say
   "unchanged since <date>", don't keep a duplicate, and stop. Otherwise
   re-run `describe_fields.py` on it (§2.1): new categories or a changed
   field list are worth reporting too.
2. Otherwise compare it with the previous snapshot on the key columns
   (period + dimensions) and report three things: **new periods** added,
   **revised values** (old → new, largest first), and rows **removed**.
3. Re-run the topic's analysis scripts and note whether the conclusions changed.
   Rebuild any dashboard whose data changed, then the topic summary (§4.1).
4. Record the comparison in `notes.org` under that dataset.

## 3. Track the research in `data/<topic>/notes.org`

One file per topic, in org-mode. Create it from this template the first time,
then add to it as the research goes on. Each question or news story gets its
own `**` heading with a TODO/DONE state.

```org
#+TITLE: <Topic>

* Datasets
** cso-GFQ04 — General Government detailed expenditure
- Source: CSO PxStat, https://data.cso.ie/table/GFQ04
- Coverage: 2000Q1–2026Q1, quarterly, € million
- Snapshots: [[file:cso-GFQ04/2026-10-18.csv][2026-10-18]]
- Licence: CC BY 4.0, credit the CSO (CSO copyright policy, checked 2026-10-18)
- Notes: items sum to total (±€2m rounding)

* Fields
Profiled with describe_fields.py; refreshed with each new snapshot.
Shared dimension ids: C03789V04537 = local authority (joins HSM14, NDQ06, VAC14, ...)

** cso-GFQ04 — General Government detailed expenditure (3,990 rows, snapshot 2026-10-18)
| Field | Role | Contents |
|-------+------+----------|
| =Quarter= | time | 2000Q1 … 2026Q1 (105, quarterly) |
| =Item= (=C03180V03844=) | dimension | 38 values: ... |
| =UNIT= | unit | Euro Million |
| =VALUE= | measure | numeric, -2,087–37,159 |
- Notes: the profile can't see, e.g. no total row, which items sum to the total

* Questions
** DONE <question or story headline>
:PROPERTIES:
:STORY:   <article URL, if any>
:ASKED:   [YYYY-MM-DD]
:END:
*** Prompts
> the user's prompts, verbatim, in order
*** Datasets used
- cso-GFQ04 (snapshot 2026-10-18)
*** Findings
- Each finding with its figure, period and dataset, e.g.
  2026Q1 spending €32.4bn, +5.0% on 2025Q1 (GFQ04)
*** Outputs
- [[file:plot_gfq04.py]], [[file:dashboard-<name>/standalone.html]], artifact link if published
*** Gotchas
- Where the data misled or differed from the headline, and why

* Revisions
** [YYYY-MM-DD] cso-GFQ04 refreshed
- New periods: ...  Revised: ...  Conclusions changed: yes/no
```

What to record:

- **Prompts**: the user's own prompts, verbatim, so the analysis can be repeated.
- **Findings**: always with the number, the period, and the dataset/snapshot
  it came from. If a figure differs from a news story, record both and
  explain why (different measure, revisions, mix-adjusted vs median, …).
- **Gotchas**: stale records, misleading titles, measures that look alike,
  API quirks. These are the most reusable part of the notes.
- Update the file as you go, not only at the end. At the end of a session,
  set the question to DONE or leave it TODO with what is still open.

## 4. Reports and dashboards: local, self-contained HTML

When asked to chart, report on or make a dashboard of the data, build it on
disk as one HTML file that opens offline in any browser. An online artifact
can be deleted or lose access (the county rents dashboard was gone the same
day it was made); the local file stays.

Use the `save-dashboard` folder shape so the same page can be published later
without rewriting it:

```
data/<topic>/dashboard-<name>/
  index.html        # the page, written against the dash API below
  <dataset>.csv     # each dataset the page reads, cut from the raw snapshot
  make_<name>_data.py  # the script that cuts them (built_by)
  dashboard.json    # title, attribution, datasets (local_file, derived_from, built_by)
  standalone.html   # built: d3 + data + runtime inlined, works offline
```

1. **Data**: start from the saved fields. Read `fields`/`measures` in each
   candidate dataset's `source.json` (or the `* Fields` section of
   `notes.org`) to pick the dimensions, categories, statistics and periods
   the page needs, and the shared dimension ids to join tables on. Don't
   re-profile the raw CSV by hand. If a dataset has no `fields` yet, run
   `describe_fields.py` first. Then a script in the dashboard folder
   (`dashboard-<name>/make_<name>_data.py`) cuts the latest raw snapshot into the dataset
   file(s) and prints which snapshot it used. Keep files small: drop columns and rows the page
   doesn't use, and drop suppressed (blank) values. The script has a docstring (how to run it,
   sources, units, output columns), `assert`s that the data adds up before it writes, and a
   printed summary; name it in each dataset's `built_by` (`save-dashboard` skill, step 1).
2. **Page**: write `index.html` as a Dashboard page body (no `<html>`/`<head>`):
   `<style>`, markup with `data-source` marks, and `<script>` using
   `dash.data(id)`, `dash.calc`, `dash.onData`, `dash.colors`,
   `dash.params`/`setParams` and the `d3` global. Prefix your classes and
   don't style bare tags. **Default every filter in code**
   (`dash.params().x ?? 'default'`). Offline the params start empty, because
   `dash/params` exists only online. Load the `dataviz` skill before
   choosing chart forms and colours.
   **Money in billions to 2 decimal places** (`€33.86bn`), rounded only when
   formatted, never in a calc (`save-dashboard` skill, step 2).
   **Header**: the title, one sentence on what the page shows in section
   order (no stale figures, no source names), no live headline figures
   (they go in section tiles), and links to other dashboards as short labelled lists, never a long
   sentence (`save-dashboard` skill, step 2).
   **Sources**: the page ends with a Sources card: a table with one row per
   source (ID, dataset, used in, coverage and provenance, last updated,
   licence), each row anchored as `#src-<ID>`, where `<ID>` is the `id` in the
   dataset's `source.json`, and its Used in cell linking
   back to each section that uses the source,
   and a "Sources: <data file> (download CSV), cut from <ID>; ..." line of links
   under every chart section's description (`save-dashboard` skill, step 3).
   **Licence**: each row's Licence column gives that source's terms from its
   `source.json` `licence`, linked to the page that states them. The Sources
   card then ends with a `Licence` entry for the page as a whole: the changes
   made (grouped, converted, scaled) where a licence asks for them, any
   required disclaimer, and whether the page can be shared. The page is only
   as open as its most restrictive source: if any source is not openly
   licensed, say "personal use only" in that entry and add a footnote listing which views use which
   source and any open alternative (with its date range). When a page
   switches source, keep a dated footnote saying what was replaced and why.
   Write the Notes and Licence entries as short grouped lists with bold
   lead-ins, under headings that link to the sections they explain, never as
   one long paragraph (`save-dashboard` skill, step 3).
3. **`dashboard.json`**: as in the `save-dashboard` skill, with
   `"artifact_url": null` while it is local only. `title`, `attribution` and
   each dataset's `local_file`, `derived_from` and `built_by` are required. Also write
   `licence` (one paragraph: each source's terms, and whether the page is
   shareable), end `attribution` with a short licence line so the
   standalone footer shows it, and add `source_change` (date, replaced,
   why) when a page changes source. Write `summary` too: one plain paragraph,
   right after `title`, saying what the dashboard shows, in the order of
   its sections, with no figures that go stale and no source names (the
   topic's `summary.html` shows it, §4.1). Update it when sections are
   added, removed or reordered.
4. **Build and check**:
   `python3 -I .claude/skills/save-dashboard/build_standalone.py data/<topic>/dashboard-<name>`,
   then look at it once as the `save-dashboard` skill describes (serve the
   folder, one Playwright screenshot, check the console, then delete the
   screenshot and stop the server).
5. **Log** `[[file:dashboard-<name>/standalone.html]]` under the question's
   `*** Outputs` in `notes.org`.
6. **Rebuild the topic summary** (§4.1), which also rebuilds the list of all dashboards (§4.3).

### 4.1 The topic summary: `data/<topic>/summary.html`

One short page listing every dashboard in the topic, so the user can see at a
glance what exists and open it. Build it with:

```sh
python3 -I .claude/skills/opendata-research/build_summary.py data/<topic>
```

For each `dashboard-*/` folder, most recently saved first, it shows the
title, folder, page version, saved date, local or published, an **Open
dashboard** link to `standalone.html`, the `summary` paragraph from
`dashboard.json`, a **snapshot of its first chart** (below), the list of sections (each heading linking into the page,
read from the `<section>` ids and `<h2>`s of `index.html`; the header and
the Sources card are left out), a **Sources** list (below) and one **Sharing** line taken from
`licence` ("Shareable, with credit to its sources" or "Personal use only").
An **On the web** line says whether the dashboard is published on GitHub Pages
(`dashboard.json` `published`, written by the `publish-dashboard` skill): the
date, page version and address, flagged when the local page is newer, or
"not published". The opening paragraph counts the published ones.
The page heading is the `#+TITLE` of `notes.org`. Each `#+SUMMARY_NOTE:` line at the top of `notes.org`
becomes a paragraph under the opening one (org links `[[url][text]]` and bare `https://` addresses become
links): use it to say what the topic covers, e.g. which publisher's collection.
A dashboard whose `dashboard.json` has `retired` (when and why) is left out;
its folder is kept as a record (see the `save-dashboard` skill, "Retiring a dashboard").

- **First chart: one snapshot per dashboard.** `chart_previews.py` opens `standalone.html` in the installed
  Chrome or Chromium (offline, headless) and photographs the first `[data-source]` chart in a `<section>`, as
  the page opens, with its legend, in light and dark colours. The images are embedded in `summary.html`, and
  link to the chart's section. Each sits small, to the right of the description. A rebuild only retakes dashboards whose `standalone.html` changed, so build
  that first. One that can't be taken is left out, and the script prints why: without a browser, set
  `CHROME` to its path. Asked for 2026-12-28.
- **Sources: one short list per dashboard, IDs and titles only.** Under the
  sections, each source in the dashboard's Sources table gets one line: its ID
  linked to its row on `sources.html` (§4.2; to the dashboard's own Sources row
  if that page doesn't exist), then the dataset's `source.json` title. Asked for
  2026-12-25. Keep it to that: the per-section sources, source tables, coverage
  and licence paragraphs stay off this page (the user found them too much to
  read, 2026-12-09); they are on `sources.html` and each dashboard's Sources card.
  The IDs and anchors come from `build_sources.py`'s `board_sources`, so the two
  pages always agree.
- The script prints any dashboard with no `summary` in its `dashboard.json`.
  Write one (as in step 3) after checking what the page shows, rather than
  leaving the "No description yet" note.
- Rebuild it whenever a dashboard is created, changes version, is renamed,
  published or removed, and after a refresh that rebuilt any dashboard.
  It is local like the dashboards; publishing it falls under the same guard.
- Log it once under `* Revisions` the first time it is made for a topic.

### 4.2 The topic's sources: `data/<topic>/sources.html`

One page listing every data source the topic's dashboards use, for the user
who wants the sources the summary leaves out. Build it with:

```sh
python3 -I .claude/skills/opendata-research/build_sources.py data/<topic>
```

It reads the Sources table of each `dashboard-*/index.html` (the
`<tr id="src-...">` rows) and merges the rows into one per dataset, in the
same columns: ID, Dataset, Used in, Coverage and provenance, Last updated,
Licence. A row joins the dataset folder whose `source.json` names one of the
row's Dataset links, and is anchored `#src-<id>` from that `source.json`, as on
the dashboards; a row with no folder (such as a catalogue search) keeps
its own ID. **Used in** lists each dashboard, linked to its own Sources row,
then the sections that use the data. **Coverage and provenance** gives the
dataset as downloaded (from `source.json`) and, in a fold, what each
dashboard cut from it. Datasets downloaded but used by no dashboard are
listed at the end.

- Rebuild it with the summary: whenever a dashboard's Sources section
  changes, a dashboard is added, renamed or removed, or a refresh adds a
  snapshot. It is local; publishing it falls under the same guard.

### 4.3 All dashboards: `data/summary.html`

One page listing every topic's dashboards: each one's title (linked to its
`standalone.html`), saved date, page version, web copy or "Local only", and
`summary` text, all from `dashboard.json`. Topics and the dashboards in them
are most recently saved first, and each topic links to its own summary and
sources pages. Retired dashboards are in a section at the end. Asked for 2027-01-01.

`build_summary.py` rebuilds it every time it runs, so it needs no step of its
own. To build it alone, e.g. after removing a topic:

```sh
python3 -I .claude/skills/opendata-research/build_all_summary.py data
```

It is local; publishing it falls under the same guard.

A one-off static chart can still be a matplotlib PNG from an analysis script
(§2 layout). Use the HTML report when the user wants something to explore,
share or keep.

### Guard: ask before publishing to claude.ai

Publishing sends the data and page to claude.ai, where anyone it is shared
with can open and download them. It is the user's call, every time.

- **Before asking**, read every dataset's `licence` in `source.json` (check it
  first if missing or over a year old, §2.2). If any source is not openly
  licensed (e.g. SEAI website files: personal use only), say so in the
  question, name the source and its open alternative if there is one, and
  keep "Keep it local" as the recommended option.
- **After** the local report is built and checked, ask with `AskUserQuestion`,
  for example:
  *"The report is saved at `data/<topic>/dashboard-<name>/standalone.html`.
  Publish it to claude.ai as an artifact as well?"* with the options
  **"Keep it local (Recommended)"** and **"Publish to claude.ai"**.
- Until the user picks "Publish" in this conversation, make **none** of
  these calls: Artifact `publish` (including `type_url` creates and
  `asset: true` uploads) and ArtifactData writes. A read-only Artifact
  `quickstart` or `read` is fine.
- "Chart this", "make a dashboard", "show me" or "share it" are **not** a
  yes to publishing. Build locally and ask. A yes for one report does not
  carry over to the next report or to a later republish. Ask again.
- If the user says yes: publish from the local folder (Dashboard type:
  attach the dataset files, write `index.html` as `files/index.html`), then
  set `artifact_url` in `dashboard.json`, rebuild `standalone.html` so its
  footer links the online copy, and add the link to `notes.org`.
- If the user declines, or doesn't answer in a background job, leave the
  report local. Say where it is, and that it can be published on request.
- Publishing on the web (GitHub Pages, the `public` branch) is the
  `publish-dashboard` skill, with the same guard: licence check, dry run,
  an explicit yes for each dashboard and each republish.

## Quick checklist

1. Search CSO and data.gov.ie, then confirm the real latest period. If copies differ in licence,
   coverage or detail, set out the facts and let the user choose (§1).
2. Download the raw file to `data/<topic>/<source>-<id>/<today>.csv` and update `source.json`.
   Then run `describe_fields.py` on it and paste its section under `* Fields` in `notes.org` (§2.1).
3. New dataset: check its licence and record it in `source.json` and `notes.org` (§2.2).
4. If an earlier snapshot exists, compare against it.
5. Analyse with a script that reads the latest snapshot.
6. Charts and reports: choose fields from `source.json` `fields`/`measures`, then build
   `data/<topic>/dashboard-<name>/standalone.html` locally (§4), with a Licence entry in its Sources card
   and a `summary` in `dashboard.json`. Then rebuild `data/<topic>/summary.html` (§4.1).
7. Ask before publishing anything to claude.ai, naming any source that isn't openly licensed.
   Publish only on an explicit yes (§4 guard).
8. Log prompts, datasets, findings, gotchas and outputs in `data/<topic>/notes.org`. Don't touch `opendata.org`.
