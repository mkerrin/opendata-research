---
name: publish-dashboard
description: Publish one saved dashboard (data/<topic>/dashboard-<name>/) to the web on GitHub Pages, by copying its standalone.html, dashboard.json and any files the page needs to dashboards/<topic>/<name>/ on this repository's public branch, and record the published address in its dashboard.json and the topic's summary.html. Use when asked to publish, put online, put on the web, share publicly, update or republish a dashboard on GitHub Pages or the public branch, or to say which dashboards are published. Checks the licence and asks before every publish.
---

# Publish a dashboard to GitHub Pages

A dashboard is built and kept locally (`save-dashboard` and `opendata-research` skills). This skill puts one
dashboard on the public web: GitHub Pages serves this repository's `public` branch at
`https://<owner>.github.io/<repo>/` (today https://mkerrin.github.io/opendata-research/), so a dashboard copied to
`dashboards/<topic>/<dashboard>/` there is live at

```
https://<owner>.github.io/<repo>/dashboards/<topic>/dashboard-<name>/standalone.html
```

The topic is part of the path so that two topics can each have a dashboard of the same name.

## What gets published

- `standalone.html`: the self-contained offline page (d3, data and the `dash` stand-in inlined), built by
  `save-dashboard`'s `build_standalone.py`. The published copy gets a **breadcrumb bar** at the top,
  `<site> › <topic> › <dashboard>`, linking to the home page (`../../../`) and the topic page (`../`), with an
  **About** link at its right-hand end (`../../../about.html`), styled with the page's own colour tokens so it
  follows light and dark mode. The local `standalone.html` is not changed.
- Any local file `standalone.html` references (`src`, `href`, `url(...)`), copied with the same relative path.
  Today's standalone pages inline everything, so this is normally just the data script the Sources table links.
  A reference outside the dashboard folder is refused: it would break once published.
- **The data files**: every dataset's `local_file` in `dashboard.json`, beside the page (asked for 2026-12-30), so each has
  its own address, e.g. `.../dashboard-emissions-by-sector/emissions_by_sector.csv`. In the published copy the page's
  "download CSV" links (`<a class="…-dl" data-id="…">`, `save-dashboard` step 3) point at these files; the local page
  still makes them from the data inside it. They hold the same data the page already carries, so the licence check
  below covers them. A file kept outside the dashboard folder is skipped with a message.
- **Links to other dashboards**, of the same topic (`../dashboard-<name>/standalone.html`) or of another
  (`../../<topic>/dashboard-<name>/standalone.html`), in the markup, built by the page's script or in its data, are
  pages, not files, so they are allowed: the site keeps the `<topic>/<dashboard>/` layout, so both resolve there as
  they do locally. The published copy gets a small script after the breadcrumb bar (`<script id="pub-links">`)
  listing the linked dashboards that are on the branch (as `<topic>/<dashboard>`); it turns a link to any other
  dashboard into plain text as the page renders, so nothing on the web points at a missing page.
  Every publish rewrites that list in every published page, so publishing a dashboard later brings the links to it
  back everywhere without republishing the pages that link to it. The script prints which linked dashboards are
  not on the web yet (`links to:`). Pages with no such links get no script.
- `dashboard.json`: the page's provenance record (title, attribution, licence, datasets and the raw snapshots they
  came from), with a `published` block added.

The site's index pages are regenerated on every publish, from every `dashboard.json` on the branch. They are
`index.html` pages in the same format and styles as a topic's `summary.html` (the script borrows
`opendata-research/build_summary.py`'s CSS and helpers, so the two stay in step), and they are what the breadcrumbs
link to:

- `dashboards/<topic>/index.html`, the **topic page**: a breadcrumb back to the home page, `<topic title>: dashboards`
  (the topic's `notes.org` `#+TITLE`), a contents list, then a card for each published dashboard of the topic,
  latest published first: title, page version, date published, an "Open dashboard" link, its `summary` with
  a snapshot of its first chart beside it (taken from the published page by `opendata-research/chart_previews.py`,
  which needs Chrome; only changed pages are retaken), its
  numbered section links and a sharing line from its licence.
- `index.html`, the **home page**: the site title (`SITE_TITLE` in the script, also the first breadcrumb), a short
  introduction linking the repository, a contents list of topics, then a card per topic linking its topic page and
  listing its dashboards with their summaries. The whole page is generated: edit the script, not the page.
- `about.html`, the **About page**, rendered from `about.org` at the repository root (the author's text: edit
  `about.org`, not the page). The first `*` heading and its text become the page heading and introduction, each
  later `*` heading a card; paragraphs, `- ` lists, `[[url][text]]` links and bare domains such as `data.gov.ie`
  are understood. Without `about.org` the published `about.html` is left as it is.

Every page's breadcrumb row ends, on the right, with an **About** link to `about.html`, in the breadcrumb style
(the home page's row holds only that link). On every publish the script also rewrites the breadcrumb bar of each
dashboard already on the branch, so a change to the bar reaches every published page; only the bar changes.

The topic title and section list (`id`, heading, read from `index.html` as `build_summary.py` does) are stored in
the published copy's `published` block (`topic_title`, `sections`), so a topic page can be rebuilt from the branch
alone.

Not published: `index.html`, raw snapshots, `notes.org`, and scripts, except the data script beside the page when its Sources table links it.

## Guard: licence first, then ask, every time

Publishing makes the page and all the data inlined in it public, to anyone, indexed by search engines. Treat it like
the claude.ai guard in the `save-dashboard` skill:

1. **Check the licence.** Read the dashboard's `dashboard.json` `licence` and each source's `source.json`
   `licence` (re-check one older than a year, `opendata-research` §2.2).
   - A page that says **"personal use only"** is refused by the script. Don't offer `--licence-override` unless the
     user says they have the rights holder's written permission; offer instead to swap the restricted source for an
     open one (e.g. ESB's price page → TII's tariffs feed, SEAI's website workbook → SEI01).
   - Eurostat: data on countries outside the EU, EFTA and candidate countries (UK, Kosovo, US...) is
     non-commercial only. A public page is fine for that, but say so if the page shows them.
2. **Check it is current.** The script refuses a `standalone.html` older than `index.html`, `dashboard.json` or a
   data file; rebuild it first (`build_standalone.py`) and look at it once in the browser (`save-dashboard` step 5).
3. **Dry run**, and show the user what would be published:
   ```sh
   python3 -I .claude/skills/publish-dashboard/publish_dashboard.py data/<topic>/dashboard-<name> --dry-run
   ```
4. **Ask** with `AskUserQuestion`, naming the dashboard, the address and the licence, e.g.
   *"Publish 'Ferry fares in Ireland' (page v3, all sources openly licensed) to
   https://mkerrin.github.io/opendata-research/dashboards/ferry-fares/dashboard-fares/standalone.html?
   Anyone will be able to see it."* with **"Keep it local (Recommended)"** and **"Publish on the web"**.
   - "Make a dashboard", "share it", "save it" are not a yes. A yes covers this dashboard, this time: ask again
     for another dashboard and for a republish after the page or its data changed.
   - In a background job with no answer, don't publish: say it is ready and how to publish it.

## Publish

```sh
python3 -I .claude/skills/publish-dashboard/publish_dashboard.py data/<topic>/dashboard-<name>
```

Run it from the main checkout (the folder that holds `data/`). It:

- fetches `origin/public` and checks it out in a temporary git worktree, so the user's checkout never switches
  branch and uncommitted work is untouched; builds on the local `public` branch if that is ahead (unpushed
  commits), and stops if the two have diverged;
- replaces `dashboards/<topic>/<dashboard>/` with the new copy (breadcrumbs added), regenerates the topic pages and
  the home page's dashboards section, commits `Publish <topic>/<dashboard> v<N>`, pushes
  to `origin public`, moves the local `public` branch to match and removes the temporary worktree;
- makes no commit when the public branch already has this exact copy (republishing an unchanged page keeps its
  earlier `published_at`);
- writes the record into the local `dashboard.json` (keeping its modification time, so the page does not look
  stale next time):
  ```json
  "published": {
    "url": "https://mkerrin.github.io/opendata-research/dashboards/<topic>/dashboard-<name>/standalone.html",
    "site": "GitHub Pages", "repo": "mkerrin/opendata-research", "branch": "public",
    "path": "dashboards/<topic>/dashboard-<name>/", "published_at": "YYYY-MM-DD",
    "page_version": 15, "commit": "<sha of the public-branch commit>"
  }
  ```
  The published copy of `dashboard.json` carries the same block without `commit`.

Options: `--dry-run` (add `--show` to print the generated index pages, `about.html` and the breadcrumb bar);
`--base-url <url>` for a custom domain; `--licence-override` (see the guard).

To update only the site pages (after editing `about.org`, or a change to the index pages or the breadcrumb bar),
with no dashboard published, give `--site` instead of a dashboard folder. It regenerates the index pages and
`about.html`, refreshes every dashboard's breadcrumb bar and commits `Update site pages`. It pushes to the public
web like a publish, so dry-run it first and ask the same way:

```sh
python3 -I .claude/skills/publish-dashboard/publish_dashboard.py --site --dry-run --show
```

## After publishing

1. **Check it is live**: GitHub Pages takes a minute or two. Open the address in the Playwright browser, check the
   page renders, the console is clean and the breadcrumb links reach the topic page
   (`<site>/dashboards/<topic>/`) and the home page, then close it. A 404 straight after the push is usually just the
   build; check `gh api repos/<owner>/<repo>/pages/builds/latest --jq .status`.
2. **Rebuild the topic summary** so it shows the address:
   ```sh
   python3 -I .claude/skills/opendata-research/build_summary.py data/<topic>
   ```
   Each card says "On the web: published on <date> (page version N) at <address>", or "not published", and flags
   a local page version newer than the published one ("publish again to update it"). The pane's Dashboards tab
   (`opendata-mod`) shows "on the web (vN)" and the link.
3. **Log it** in `data/<topic>/notes.org`: under `* Revisions`, `** [YYYY-MM-DD] <dashboard> published on the web`
   with the address and page version, and the link under the question's `*** Outputs`.

## Republishing and unpublishing

- **After a change** (new data, page edits): rebuild `standalone.html`, ask again, then run the script again. The
  summary and the pane flag a published copy older than the local page.
- **Unpublishing** has no script: with the user's yes, remove `dashboards/<topic>/<dashboard>/` on the `public`
  branch in a temporary worktree (`git worktree add --detach <tmp> origin/public`, `git rm -r`; remove the whole
  `dashboards/<topic>/` folder if it was the topic's last dashboard; commit, `git push origin HEAD:public`,
  `git worktree remove <tmp>`), then delete the `published` block from `dashboard.json` (or set
  `"published": {"status": "removed YYYY-MM-DD", ...}`), rebuild the summary and log it. The `index.html` pages
  still list the removed dashboard until the next publish regenerates them, so edit its card and its home-page entry
  out by hand in the same commit. The old copy stays in the branch history.
