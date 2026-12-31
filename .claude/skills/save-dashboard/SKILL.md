---
name: save-dashboard
description: Build or save a chart, report or dashboard made from open data as a local self-contained HTML file in the data directory, with its data, a record of where it came from, and an offline standalone.html that opens in any browser. Use when asked to chart, report on or make a dashboard of data under data/, or to save, keep, export, back up or make an offline/standalone copy of a dashboard, chart or claude.ai artifact. Builds locally first and asks before publishing anything to claude.ai.
---

# Save a dashboard to the data directory

Online artifacts can be deleted or lose access, so every dashboard or chart
built from this workspace's data lives on disk, next to the data it came
from. Keep it rebuildable: a saved dashboard is its page code, its data,
and a record linking both back to the raw snapshot (see the
`opendata-research` skill for snapshots and `notes.org`).

**Reports are local first.** A new report, chart or dashboard is built on
disk as a self-contained `standalone.html` (below). **Never publish to
claude.ai without asking**: no Artifact publish, type create, asset upload
or ArtifactData write until the user says yes to publishing (see the guard
below). An online copy is optional. The local folder is always kept.

## Layout

```
data/<topic>/
  notes.org                        # research log: link the dashboard here
  <source>-<id>/YYYY-MM-DD.csv     # raw snapshots (opendata-research)
  dashboard-<name>/                # one folder per dashboard, kebab-case name
    index.html                     # the page (the same text that is, or would be, published)
    <dataset>.csv|tsv|json         # each dataset the page reads, cut from the raw snapshot
    make_<name>_data.py            # the script that cuts them (kept with the page, to publish later)
    dashboard.json                 # title, link if published, datasets, provenance
    standalone.html                # built: offline copy, opens in any browser
```

Examples (a made-up topic): `data/ferry-fares/dashboard-fares/`,
`data/ferry-fares/dashboard-routes/`.

## Building a report locally (the default)

1. **Data**: a script in the dashboard's own folder
   (`data/<topic>/dashboard-<name>/make_<name>_data.py`) cuts the latest raw snapshot into the
   dataset file(s) beside it and prints which
   snapshot it used. Keep files small: drop columns and rows the page
   doesn't use, and drop suppressed (blank) values. Every such script has:
   - **A docstring at the top** saying how to run it
     (`python3 -I data/<topic>/dashboard-<name>/make_<name>_data.py`), its sources and their
     licences, the units and any conversion (e.g. 1 ktoe = 11.63 GWh), and
     each output file with its columns, including how any derived column is
     worked out.
   - **Checks that stop it writing bad data**: `assert`s that the data adds
     up (groups sum to their total, parts to the whole, within the source's
     rounding), that nothing expected is missing, and, where a second table
     publishes the same totals, that they agree. A check that fails stops the
     script before it writes anything.
   - **A short printed summary** of what it read (the snapshot), what it
     checked (e.g. the largest gap found) and what it wrote (files and rows),
     with a figure or two from the latest period to compare with the page.
   - **A `built_by` entry** naming it in each dataset it writes, in
     `dashboard.json` (step 3).
   - **Paths from the topic folder**: `HERE = Path(__file__).resolve().parent.parent`
     is `data/<topic>/`, so it reads `HERE / "<source>-<id>"` and writes
     `HERE / "dashboard-<name>"`. Only the standard library.
   It lives with the page so it can be published with it later, to show how the
   data was derived (the energy dashboards' scripts moved there on 2026-12-26;
   other topics' scripts are still in `data/<topic>/` until next changed). A
   script feeding several dashboards goes in the main one's folder, and the
   others' `built_by` point there (`../dashboard-<main>/make_<name>_data.py`).
   Helper scripts that are not a dashboard's data (downloads, refreshes,
   extracts several dashboards read) stay in `data/<topic>/`.
   Example: `data/energy/make_energy_flow_data.py`.
2. **Page**: write `index.html` as a Dashboard page body (no `<html>`/`<head>`):
   `<style>`, markup with `data-source` marks, and `<script>` using
   `dash.data(id)`, `dash.calc`, `dash.onData`, `dash.colors`,
   `dash.params`/`setParams` and the `d3` global. Written this way, the same
   file can be published later without changes. Prefix your classes and
   don't style bare tags. **Default every filter in code**
   (`dash.params().x ?? 'default'`). Offline the params start empty, because
   `dash/params` exists only online. Load the `dataviz` skill before
   choosing chart forms and colours.
   **Money values in billions: always 2 decimal places** (`€33.86bn`, not
   `€33.9bn`), wherever the page shows them: tiles, tooltips,
   chart labels and tables. Format them with one helper (e.g.
   `const bn2 = (v) => '€' + v.toFixed(2) + 'bn'`), not a `toFixed` per call.
   Round only when formatting: a `dash.calc` returns full precision. Rounding
   to 1 decimal in a calc made the spending headline read `€33.90bn` for
   €33.86bn (fixed 2026-12-20). Percentages, € million values and axis ticks
   keep their own formats. Apply it to an older page when that page is next
   changed.
   **Units on every y-axis**: every chart with a numeric y-axis shows its unit
   on the axis (`GWh`, `million litres`, `% of energy`, `€ billion`,
   `Index, 2015 = 100`), even when the heading or the tick labels give it too.
   - Put it above the top tick, left-aligned with the tick labels, in the same
     caption size and muted colour, and leave room in the top margin (about
     26px) so it doesn't touch the top tick or the legend.
   - Draw it in the page's shared y-axis helper, with the unit as an argument,
     so no chart can miss it. It follows the chart's selectors (energy or
     volume, TWh or % of total), in the same render as the ticks.
   - It applies to small multiples and to charts opened in a larger window.
     Horizontal bars have categories on the y-axis: give the unit on their
     value axis or bar labels instead.
   - Check it for every selector setting. Example: `yAxis` in
     `data/energy/dashboard-transport-fuel-monthly/index.html`. Asked for
     2026-12-28; apply it to an older page when that page is next changed.
   **Header** (`<header id="overview">`): keep it to a few lines that say
   what is on the page.
   - The `<h1>`, then **one plain sentence on what the page shows, in the
     order of its sections**, written to the same rules as the `summary` in
     `dashboard.json`: no figures that go stale, no source names. Update it
     with the `summary` when sections are added, removed or reordered.
   - **No headline figures.** Don't fill the header with live numbers from
     the data (a lede such as "Ireland used 144.6 TWh in 2025, −2.4% on the
     year before…"): figures go in the highlight tiles of the section they
     are about (step 5). The user had them removed from every energy
     dashboard (2026-12-25). A short static note on what the data leaves
     out (e.g. "Electricity is not included…") is fine.
   - Links to other dashboards go last, as short labelled lists, one
     `<p class="note">` per group (e.g. `<b>Related dashboards:</b>` and
     `<b>Department dashboards:</b>`), the links separated by ` · `, each
     named in a few words. Let the lists run the full width of the page
     (`max-width: 100%` on the header's `.note`, with the `<b>` label in the
     text colour at medium weight); the description above keeps
     its narrower reading width. Never a sentence that describes every linked
     dashboard: the spending dashboard's header had grown into 300 words of
     links that said nothing about the page itself (fixed 2026-12-13).
   **Card descriptions**: short, with one point per line. Under each card's
   heading, say only what a reader needs to read the chart or table.
   - Two or more points go in a list, a sentence or two per item:
     `<ul class="…-note …-points"><li>…</li></ul>`. A single point stays one
     short sentence in a `<p class="…-note">`. Never one long paragraph.
   - Start an item with the thing it explains, in bold, named as the reader
     sees it: a mark (`<b>Dashed line</b>: where an even pace would be.`), a
     column, or a selector option (`<b>% of total</b>: each sector's share.`).
     What the chart shows, with its unit, comes first; what a click does comes
     near the end.
   - Leave out what the legend, axis or selector already makes plain. Reasons,
     caveats and methods go in the Notes (step 3), not here.
   - A sentence that script changes with a selector gets its own
     `<li id="…">`, left empty when there is nothing to say
     (`.…-points li:empty { display: none; }`).
   - Style: `padding-left: 1.2em` on the list and muted markers. Keep the
     `…-note` class, so its size, colour and spacing still apply.
   - When shortening an older one, keep its links, and check that no fact a
     reader needs is lost from the page.
   Example: the cards in
   `data/carbon-emissions/dashboard-sectors-against-plan/index.html`. Asked for
   2026-12-31; apply it to an older page when that page is next changed.
3. **Sources section at the bottom**: every report ends with a "Sources"
   card (`<section id="sources">`), after the last chart, and every chart
   section points to it. Take its facts from each dataset's `source.json`,
   not from memory. Write it all as static markup, not `data-source` marks,
   so it shows even when data fails to load.
   - **Sources table**: one row per source, with six columns: **ID**,
     **Dataset**, **Used in**, **Coverage and provenance**, **Last updated**
     and **Licence**. The ID is the `id` in the dataset folder's `source.json`,
     exactly as written there (`CPM24`, `nrg_pc_204`,
     `voted-public-expenditure`), so a row can be traced to its folder. Only a
     source with no dataset folder under the topic (a catalogue, a boundary file
     fetched by hand) gets a short kebab-case label instead (`catalogue`,
     `CRU-PSO`). Give each row the anchor `id="src-<ID>"`, and make its ID cell
     a link to that anchor (`<a href="#src-<ID>">`), so a row can be linked to
     directly. The link text may be a shorter, readable name; the anchor may not.
     `build_standalone.py` refuses a row whose Dataset links name a folder's
     `landing_page`, `landing_pages` or `download_url` but whose anchor is not
     `src-<that folder's id>`.
     Style `tr:target` so the linked row is highlighted. In the other
     columns give:
     - **Dataset**: the publisher, and the table or file name linked to its
       landing page (e.g. Central Statistics Office, *Consumer Price Index
       detailed sub-indices* → https://data.cso.ie/table/CPM24).
     - **Used in**: links back to every part of the page that uses this
       source, one per line (`<br>` between them), in page order. Give one link per chart section whose "Sources:" line
       (below) names its ID, `<a href="#<section id>">`, with the section's
       default `<h2>` text as the link text (headings that script rewrites
       with the selectors still get their static default). Give the cell a
       class (e.g. `ev-src-used`) and build it from the Sources lines, so the
       two always agree: every ID in a section's Sources line has that
       section in its row, and nothing else. On narrow screens show the links
       inline after a muted "Used in: " label, hiding the `<br>`s.
     - **Coverage and provenance**: the measure and units, the time span, the
       geography and breakdowns the page uses, any derivation done here
       (e.g. "worked out as I_TAX minus X_TAX", linking the ID it was taken
       from), and "Downloaded <date>": the date of the snapshot the page's
       data was cut from (the one `derived_from` names, which the data script
       normally takes as the latest).
     - **Last updated**: the date the publisher last updated that snapshot,
       from its `snapshots[].upstream_updated` in `source.json`, as an ISO
       date. Don't repeat it in the coverage text. When one row covers
       several files (e.g. a series of decision papers), give the latest
       date first and the others under it in muted text.
     - **Licence**: from `source.json` `licence`: the licence name linked to
       its text (e.g. CC BY 4.0, Eurostat reuse policy), then in muted text
       the copyright holder and what reuse requires (credit whom, state
       changes, disclaimers). Say when a restriction doesn't apply to the
       data shown (e.g. Eurostat's commercial-reuse limit when only EU-27
       rows are shown). If no licence is stated, write **None stated** and
       "personal use only" with a link to the publisher's terms.
   - **The data files are sources too**: after the rows of the original
     datasets, the Sources table has one row for each data file the page reads
     (each entry of `datasets` in `dashboard.json`), in the same six columns.
     Asked for 2026-12-30; apply it to an older page when that page is next changed.
     - The row's anchor is the plain data-id (`<tr id="emissions">`, not
       `src-emissions`), and the ID cell links to it. That keeps these rows out
       of the topic's `sources.html`, which lists only original datasets.
     - **Dataset**: what the file holds, then "the data file cut for this page:"
       and its download link,
       `<a class="…-dl" data-id="emissions" title="Download emissions.csv">download CSV</a>`,
       with no `href`: the snippet fills it in.
     - **Used in**: every section whose Sources line names it.
     - **Coverage and provenance**: the number of rows, the columns and their
       units, then "Cut from <IDs> by <script>", the IDs linked to their
       `#src-` rows and the script to the file in the dashboard folder
       (`<a href="make_<name>_data.py">`). Publishing copies the script along.
       Name a script outside the folder without a link: publishing refuses it.
     - **Last updated** and **Licence**: those of the source it was cut from
       (the latest date, and everyone to credit, when there are several).
     - Paste `vendor/data-downloads.js` after the section anchors in the page's
       `<script>` (set `P` to the page's class prefix). It makes the links save
       the copy inside the page, so they work offline.
     - `build_standalone.py` prints a warning for each data file with no row.
     Example: `data/carbon-emissions/dashboard-sectors-against-plan/index.html`.
   - **Notes and Licence** follow the table as a `<dl>`: **Notes** holds the
     caveats a reader needs (what the figures do and don't measure,
     suppressed values dropped, a missing national total, rebasing).
     **Licence** comes last and covers the page as a whole: the changes made
     here, any disclaimer a licence requires, and whether the page can be
     shared (see the `opendata-research` skill, §4). Each source's own
     terms are in the Licence column.
   - **Write both as short lists, never one long paragraph**:
     - **Notes**: group the points under small headings named after the page
       parts they explain, each heading a link to that section
       (`<p class="…-notes-h"><a href="#prices">ESB's prices</a></p>`), in
       page order, then a `<ul class="…-notes">`. A note that covers two
       sections links both in its heading.
       When every note covers the whole page, or there are only one or two
       notes, use one list with no headings, linking sections inside the text.
       A page with no caveats has no Notes entry.
     - Each point is one caveat in one to three sentences, starting with a
       few bold words that say it (`<li><b>Overstay fees are not
       included</b> in the costs shown: …</li>`), so a reader can skim the
       bold text alone. Put the figures and definitions after the lead-in.
     - **Licence**: first a `<p>` with the shareability verdict in bold (e.g.
       **Personal use only.**), which source causes it and which views use
       it. Then a list of each source's terms and credit, one per item,
       and a list of the changes made here, one kind of change per item.
     - Style: headings in the normal text colour at medium weight, list
       markers muted, a little space between items, `max-width` about 80ch.
       Keep the `<dl>` stacking to one column on narrow screens.
     - Example: the `#sources` `<dl>` and its notes styles in
       any current dashboard's `index.html` (`ls data/*/dashboard-*/index.html`).
   - **A "Sources:" line in every chart section**: directly under the
     section's description (`.ep-note`, or whatever the page calls it), add a
     static `<p>` that names every data file the section draws on, with its
     download link, and the original dataset(s) each was cut from, including
     the ones only some selector settings use:
     `Sources: prices (download CSV), cut from CPM24; rents (download CSV), cut
     from RIA02, HSM14`. Each name links to its row (`#prices`, `#src-CPM24`).
     - The data files come first because the charts read only them: a list of
       bare IDs suggests the page uses the original directly.
     - Name only the originals that matter to that section, when a file is cut
       from several. Files cut from the same source share one phrase:
       `a (download CSV) and b (download CSV), cut from EAA17`.
     - An original used with no data file in between (a figure typed into the
       page) is named on its own, last.
     - Asked for 2026-12-30; reword an older page when that page is next changed.
     Keep it a separate element
     from the description: descriptions are often filled in by script with
     `textContent`, which would wipe a line placed inside them. Check that
     every `#src-` link has a matching row, and that the row's Used in
     cell links back to the section.
   - **Column widths**: the Coverage and provenance column holds the most
     text, so give it a percentage width (about `width: 34%` on its `td`)
     and set it back to `auto` in the narrow-screen layout. `min-width` on a
     table cell is ignored by browsers, so it can't stop a column being
     squeezed. Check the widths in the browser after adding a column: a
     cached copy can hide the change, so load `standalone.html?v=<n>`.
   - On a phone-width screen, stack each table row into a block (hide the
     table header, `display: block` on `tr` and `td`), and label the Last
     updated and Licence cells with a `::before` ("Last updated: ",
     "Licence: "), since the header is hidden.
   Example: the `#sources` section and the `…-src-line` paragraphs in
   any current dashboard's `index.html` (`ls data/*/dashboard-*/index.html`).
4. **Section anchors**: every section can be linked to directly. Give each
   top-level part of the page an `id` in kebab-case that names what it shows
   (`overview` on the header, `retail-wholesale`, `components`, `sources`),
   and put a `#` link to that `id` beside its heading (`h1`/`h2`).
   - **Start every new page from the bundled snippets**, so no page ships
     without them: paste `vendor/section-anchors.js` at the start of the
     page's `<script>` (set `P` to the page's class prefix) and
     `vendor/section-anchors.css` into its `<style>` (rename the `gs` prefix
     and the card class). A page generated from a template gets them from
     the template.
   - **`build_standalone.py` enforces this**: it refuses to build, and says
     what to paste, when a `<header>` or `<section>` has no `id`, when the
     script has no `querySelectorAll('header[id], section[id]')` loop, or
     when the style has no `…-anchor` or `:target` rule. Don't work around
     the error; fix the page. (On 2026-12-12, 20 of 23 dashboards in
     irish-public-spending had been built without the loop, because nothing
     checked it.)
   - Add the links in the page script, once at start-up, not in the
     markup: loop over `root.querySelectorAll('header[id], section[id]')`
     (any depth, so cards inside a side-by-side grid wrapper are included;
     a card with no `id` gets none, so give every card one), take each
     one's first `h1, h2`, wrap it in a flex `<div class="…-h">` and append
     `<a class="…-anchor" href="#<id>" title="Link to this section"
     aria-label="Link to section <id>">#</a>`. Skip a heading whose parent is
     already the wrapper. Sections added later then get a link without extra
     work.
   - Put the link **beside** the heading, never inside it: headings are
     often rewritten with `textContent` on each render, which would wipe it.
     Keep the heading's own `id` on the heading.
   - Show the link always, muted (`opacity` about .55), stronger on hover and
     `:focus-visible` with a visible focus outline. Give the sections
     `scroll-margin-top`, and style `.card:target` (e.g. a stronger border)
     so the section linked to stands out.
   - A section with no heading gets no link of its own; the link on the
     heading just above it covers it.
   Example: `vendor/section-anchors.js` and `vendor/section-anchors.css`;
   in use, the `…-anchor` loop at the top of the script in
   any current dashboard's `index.html` (`ls data/*/dashboard-*/index.html`).
5. **Highlight tiles in their section cards**: don't put the headline
   figures in a row of tiles at the top. Each tile goes at the **top right of
   the section card whose chart it is about**, so it draws the eye to that
   chart (e.g. retail, wholesale and spot changes in the wholesale/retail
   card; Ireland's household price and EU rank in the household price card).
   The header carries no figures (step 2).
   - Markup: wrap the card's heading row (heading and selectors),
     description and "Sources:" line in
     `<div class="…-card-top"><div class="…-card-main">…</div>` followed by
     `<div class="…-card-tiles" id="…-tiles-<section>" aria-label="Highlights"></div></div>`,
     then the legend and chart as before.
   - Style: `…-card-top` is a grid,
     `minmax(0, 1fr) fit-content(min(40rem, 45%))`, so the tiles never take
     more than 45% of the card and wrap onto more rows instead; `…-card-tiles`
     wraps its tiles right-aligned (`flex-wrap`) and hides when `:empty`. A
     tile (`flex: 1 1 11rem`, max about 14rem) is lighter than the card: page
     background, thin border, value at heading size. Make the card a
     container (`.…-card:has(> .…-card-top) { container-type: inline-size }`)
     and stack the tiles under the notes with `@container (max-width: 46rem)`,
     so a narrow card (side-by-side grids) stacks even on a wide screen; below
     about 900px wide everything stacks, with no sideways scroll.
   - Content: a label with its period, the value and unit, then one line of
     context as bold value + words pairs (EU rank, EU-27 value, change on a
     year, distance from a peak). Build every tile with one function.
   - One to three tiles a card, or one per line of the chart when the tiles
     are that chart's latest values (e.g. one per bedroom size). A tile follows its card's selectors (e.g. the
     business tile follows Business size) and is drawn in the same render as
     the chart. A figure with no chart of its own gets no tile (and, with no
     lede in the header, is left out or put in that section's description).
   Example: `tileEl` and the `…-card-tiles` boxes in
   any current dashboard's `index.html` (`ls data/*/dashboard-*/index.html`).
6. **`dashboard.json`**: see the format below, with `"artifact_url": null`
   while it is local only.
7. **Build** `standalone.html`, **check it renders** (including that every
   section heading has its `#` link, every tile sits in its card and every
   numeric y-axis shows its unit), and
   **log it**: steps 4–6 under "Saving a claude.ai Dashboard artifact" below.
8. **Ask about publishing** (guard below), but only after the local copy is
   built and checked.

## Guard: ask before publishing to claude.ai

Publishing sends the data and page to claude.ai, where anyone it is shared
with can open and download them. It is the user's call, every time.

- **After** the local report is built and checked, ask with `AskUserQuestion`,
  for example:
  *"The report is saved at `data/<topic>/dashboard-<name>/standalone.html`.
  Publish it to claude.ai as an artifact as well?"* with the options
  **"Keep it local (Recommended)"** and **"Publish to claude.ai"**.
- Until the user picks "Publish" in this conversation, make **none** of
  these calls: Artifact `publish` (including `type_url` creates and
  `asset: true` uploads) and ArtifactData writes. A read-only Artifact
  `quickstart` or `read`, or reading an existing artifact to save it, is fine.
- "Chart this", "make a dashboard", "show me", "save it" or "share it" are
  **not** a yes to publishing. Build locally and ask. A yes for one report
  does not carry over to the next report or to a later republish (including
  one after a data refresh). Ask again.
- If the user says yes: publish from the local folder (Dashboard type:
  attach the dataset files, write `index.html` as `files/index.html`), then
  set `artifact_url` in `dashboard.json`, rebuild `standalone.html` so its
  footer links the online copy, and add the link to `notes.org`.
- If the user declines, or doesn't answer in a background job, leave the
  report local. Say where it is, and that it can be published on request.
- To put the page on the public web instead (GitHub Pages, from the
  repository's `public` branch), use the `publish-dashboard` skill. It has the
  same guard and writes a `published` block into `dashboard.json`; keep that
  block when editing the file.

## Saving a claude.ai Dashboard artifact

For a dashboard that is already online (published earlier, or by someone
else). Saving reads the artifact and writes only local files, so it needs
no publishing approval.

1. **Page**: read the artifact's `files/index.html` document (Artifact
   `read_db`, `collection: files`, with `out_dir` in the scratchpad), then
   write its `text` to `index.html` unchanged. If the page has no Sources
   section in the form step 3 of "Building a report locally" describes (a
   table at the bottom, with IDs, anchors and a "Sources:" line in each
   chart section), add or convert it in the local `index.html` after
   saving. Likewise add the section anchors (step 4 there, from the
   `vendor/` snippets) if the page lacks them; the build refuses a page
   without them, and move a separate row of tiles into their cards (step 5 there).
   Bump `page_version` after any of these changes, and say so. The online copy only changes if the user
   agrees to republish.
2. **Data**: read `datasets` the same way. For each dataset, save the file it
   points to next to `index.html`. Use the local file you uploaded if you
   still have it, and check that it is the same file. A trimmed or reshaped
   file is fine here: it's derived data, and the raw snapshot stays in
   `<source>-<id>/`.
3. **`dashboard.json`**:
   ```json
   {
     "title": "Irish Government Spending to 2026Q1",
     "summary": "What the dashboard shows, in one plain paragraph (no figures, no source names).",
     "artifact_url": "https://claude.ai/artifact/<id>",
     "artifact_type": "Dashboard (https://claude.ai/artifact/GZLZthZ2sQjn7T16skfdeF)",
     "page_version": 3,
     "saved_at": "YYYY-MM-DD",
     "attribution": "Source: CSO table GFQ04, ..., € million (https://data.cso.ie/table/GFQ04).",
     "datasets": {
       "gfq04_spending": {
         "title": "...", "description": "...",
         "source": { "...": "the artifact's dataset source, as stored" },
         "local_file": "gfq04_spending.csv",
         "derived_from": "../cso-GFQ04/2026-10-18.csv",
         "built_by": "../make_dashboard_data.py"
       }
     }
   }
   ```
   - **A dataset's id is its file's name without the extension**:
     `emissions_by_sector.csv` is `emissions_by_sector`, in the key under
     `datasets`, in `dash.data(...)`, `dash.calc` inputs and `data-source`
     marks, and so in the `data-id` of the built page. Rename the id, not the
     file, when they differ. `build_standalone.py` prints a warning for each
     one that doesn't match. Asked for 2026-12-30; apply it to an older page
     when that page is next changed.
   - The keys under `datasets` must be the ids the page passes to
     `dash.data(...)` and `dash.calc` inputs.
   - `derived_from` points at the raw snapshot the data was cut from (a list
     when there are several).
   - `built_by` names the script that writes the file, relative to the
     dashboard folder (`make_<name>_data.py` when it is in the folder, as it
     should be; `../make_<name>_data.py` for an older one still in the topic
     folder); required for every dataset
     cut by a script. Data typed in by hand says so instead (e.g. "written by
     hand from the searches logged in ../notes.org"). The housing-supply
     dashboards named their scripts only in descriptions until 2026-12-26.
   - `attribution` is the footer line of the standalone page: name the publisher, table and units.
   - `summary` is shown on the topic's `summary.html` (opendata-research skill, §4.1). For a dashboard
     saved from claude.ai, write it after looking at the page, then rebuild that summary.
   - `published` is written only by the `publish-dashboard` skill (address, date, page version and commit of the
     copy on GitHub Pages). Leave it out of a new dashboard and keep it when editing.
   - For a local-only report, `artifact_url` is `null` and `artifact_type`
     and `source` can be left out. The builder needs only `title`,
     `attribution` and each dataset's `local_file`.
4. **Build the offline copy**:
   ```sh
   python3 -I .claude/skills/save-dashboard/build_standalone.py data/<topic>/dashboard-<name>
   ```
   It first checks the section anchors (step 4 of "Building a report
   locally") and stops with what to fix if any are missing. It inlines d3
   (bundled in `vendor/`, so no network is needed), every
   dataset, light and dark theme tokens, and a stand-in for the dashboard's
   `dash` runtime. Supported features: `dash.data`, `dash.calc`, `dash.onData`,
   `dash.colors` and `dash.params`/`setParams`. Live queries, loaders and refresh
   do nothing offline.
5. **Check it renders**: serve the folder (`python3 -I -m http.server <port>
   --bind 127.0.0.1` in the background) and open `standalone.html` with the
   Playwright browser. Playwright blocks `file://`. Take one screenshot under
   `.playwright-mcp/`, look at it, then delete it and stop the server.
6. **Log it** in `data/<topic>/notes.org`, under the question's `*** Outputs`:
   `[[file:dashboard-<name>/standalone.html]]`, and the artifact link if it is published.

## Charts made locally (not dashboards)

Use the same folder shape with whatever exists. A matplotlib or d3 chart
script and its PNG/HTML output go in `dashboard-<name>/` (or straight in
`data/<topic>/` for a single plot). The script reads the latest raw snapshot
and prints which file it used, so re-running it after a refresh picks up the
new data. Record it in `notes.org` the same way.

## Keeping it current

- **When the data is refreshed** (new snapshot), regenerate the trimmed
  dataset file from the new snapshot, update `derived_from`, update the
  Sources table's coverage, "Downloaded" date and Last updated column (and
  the "Sources:" lines if a section gains or drops a source), and rebuild
  `standalone.html`. If the artifact is still online, ask before
  republishing it (guard above). The earlier yes doesn't cover this.
- **When the page is edited online**, save `index.html` again, bump
  `page_version`, and rebuild.
- **If the artifact is deleted or no longer accessible**, keep the folder.
  Add `"artifact_status": "deleted YYYY-MM-DD"` to `dashboard.json` and
  note it in `notes.org`. The page can be republished from `index.html` and
  its data files, but only after asking.
- Never edit `standalone.html` by hand. Change `index.html` or the data and rebuild.

## Retiring a dashboard

When a dashboard is replaced (e.g. its charts moved into another one), keep its folder as a record; don't delete it.
- Point every link to it, in other pages and in generators such as `make_dept_dashboards.py`, at its replacement, and
  rebuild those pages.
- Move the home of any data file other scripts read from it to the replacement, and change those scripts to read from
  there. The retired folder stops being written.
- Add `"retired": "YYYY-MM-DD: <why, and where it went>"` to its `dashboard.json`, and leave the rest of the file and
  folder as they were. `build_summary.py` then leaves it out of the topic's `summary.html`; rebuild that.
- Rebuild its `standalone.html` (`build_standalone.py`): with `retired` set, the build puts a warning at the top of the
  page, "Retired <date>. This dashboard is no longer kept up to date ..." followed by the reason, with any
  `dashboard-<name>` it names linked to that dashboard. So write the reason for a reader: why, and where its charts
  went. Don't edit `index.html` for this; the warning comes from `dashboard.json` alone. A page that already has its
  own notice (an element whose class ends in `-retired`, such as `gs-retired`) keeps that one instead, without a second
  warning. Check it once in the browser.
- If it is published on the web, ask whether to republish it (the web copy then shows the warning too) or unpublish
  it (`publish-dashboard` skill).
- Log it in `notes.org`.
