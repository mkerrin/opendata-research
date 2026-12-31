"""Publish one dashboard to GitHub Pages: copy it to dashboards/<topic>/<dashboard>/ on the repo's public branch.

Usage (from the repository root, the folder that holds data/):

    python3 -I .claude/skills/publish-dashboard/publish_dashboard.py data/<topic>/dashboard-<name> [--dry-run]

What it does, in order (it stops at the first problem and changes nothing):

1. Checks the dashboard folder: dashboard.json and standalone.html exist, and standalone.html is newer than
   index.html, dashboard.json and every dataset's local_file (otherwise: rebuild it with build_standalone.py).
2. Checks the licence: a dashboard.json "licence" that says "personal use only" is refused (publishing makes the
   page and its inlined data public). --licence-override skips this; use it only when the user has said they have
   the rights holder's permission.
3. Finds the files the page needs: standalone.html itself, plus any local file it references (src/href/url(...)).
   A reference outside the dashboard folder is refused, except a link to another dashboard of the same topic
   (../dashboard-<name>/standalone.html): that is a page, published beside this one or not at all. Today's
   standalone pages inline everything, so this is normally standalone.html and the data script its Sources table
   links; dashboard.json is copied alongside as the page's provenance record. The page's data files (each dataset's
   local_file) are added, and in the published copy its "download CSV" links point at them.
4. Fetches origin/public and checks it out into a temporary git worktree (the user's checkout never changes
   branch). Copies the files to dashboards/<topic>/<dashboard>/, replacing an earlier copy there, with a
   "published" block written into the copied dashboard.json (plus the topic title and the page's sections, for
   the index pages). The published standalone.html gets a breadcrumb bar at the top
   (<site> › <topic> › <dashboard>) linking back to the topic page and the home page; the local file is unchanged.
   Then it regenerates the site's index pages from every dashboard.json on the branch, in the same format and
   styles as the opendata-research skill's summary.html (build_summary.py supplies the CSS):
     dashboards/<topic>/index.html  every published dashboard of each topic as a card: title, summary, page
                                    version, date published, section links and sharing, with a breadcrumb
                                    back to the home page. Beside each summary is a snapshot of the dashboard's
                                    first chart, taken from the published page by the opendata-research skill's
                                    chart_previews.py (needs Chrome or Chromium; only changed pages are retaken)
     index.html                     the home page: each topic as a card (linked to its topic page) listing its
                                    dashboards with their summaries
     about.html                     the About page, rendered from about.org at the repository root
   Every page's breadcrumb row ends with an About link on the right, and the breadcrumb bar of every dashboard
   already on the branch is rewritten, so all published pages carry the current bar.
   A published page that links to other dashboards (of its topic, or of another as ../../<topic>/dashboard-x/) also
   gets a small script after the bar, listing the linked dashboards on the branch: at load, and whenever the page's own script adds links, it turns a link
   to a dashboard not in that list into plain text, so nothing on the web points at a missing page. The list is
   rewritten in every page on every publish, so publishing a dashboard later brings the links to it back
   everywhere without republishing the pages that link to it.
5. Commits ("Publish <topic>/<dashboard> v<N>") and pushes to origin public, moves the local public branch to the
   new commit, and removes the temporary worktree. Nothing to commit (same files as last time) is reported, not an
   error.
6. Records the publication in the local dashboard.json under "published":
     {"url": ..., "site": "GitHub Pages", "repo": "<owner>/<repo>", "branch": "public",
      "path": "dashboards/<topic>/<dashboard>/", "published_at": "YYYY-MM-DD", "page_version": N, "commit": "<sha>"}
   and prints the URL. GitHub Pages usually serves the new page within a minute or two.

--dry-run does steps 1-4, prints the files, target path, URL and the diff against the public branch, then removes
the worktree: no commit, no push, no change to dashboard.json.

--site (instead of a dashboard folder) regenerates only the site pages: the index pages, about.html and every
dashboard's breadcrumb bar, committed as "Update site pages". It pushes like a publish: dry-run it first.

The site address comes from the origin remote (github.com:<owner>/<repo> -> https://<owner>.github.io/<repo>/);
--base-url overrides it (e.g. for a custom domain).
"""

import argparse
import datetime
import html
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BRANCH = "public"
REMOTE = "origin"
SITE_DIR = "dashboards"
SITE_TITLE = "Ireland in numbers"  # the home page heading and the first breadcrumb
CRUMBS_CLASS = "pub-crumbs"
ABOUT_CLASS = "pub-about"     # the About link, at the right-hand end of every page's breadcrumb row
ABOUT_PAGE = "about.html"     # at the site root, rendered from about.org at the repository root
ABOUT_SOURCE = "about.org"
# A link from one dashboard to another, of the same topic (../dashboard-x/) or another (../../<topic>/dashboard-x/):
# a page, not a file this one needs. The site keeps the <topic>/<dashboard>/ layout, so both work once published.
SIBLING_REF = re.compile(r"\.\./(?:\.\./([a-z0-9-]+)/)?(dashboard-[a-z0-9-]+)/standalone\.html")


def linked_boards(page: str, topic: str) -> set[str]:
    """The dashboards a page links to, as '<topic>/<dashboard>'."""
    return {f"{t or topic}/{d}" for t, d in SIBLING_REF.findall(page)}
LINKS_ID = "pub-links"
LOCAL_REF = re.compile(r"""\b(?:src|href|poster)\s*=\s*["']([^"'#][^"']*)["']|url\(\s*["']?([^"')]+)["']?\s*\)""")
EXTERNAL = re.compile(r"^(?:[a-z][a-z0-9+.-]*:|//|#)", re.I)


def die(msg: str) -> None:
    sys.exit(f"publish_dashboard: {msg}")


def git(*args: str, cwd: Path, capture: bool = True) -> str:
    r = subprocess.run(["git", *args], cwd=cwd, text=True, capture_output=capture)
    if r.returncode != 0:
        die(f"git {' '.join(args)} failed:\n{(r.stderr or r.stdout or '').strip()}")
    return (r.stdout or "").strip()


def pages_base(remote_url: str) -> tuple[str, str]:
    """('owner/repo', 'https://owner.github.io/repo/') from a GitHub remote URL (ssh, ssh alias or https)."""
    m = re.search(r"github\.com[^:/]*[:/]+([^/]+)/([^/]+?)(?:\.git)?/?$", remote_url)
    if not m:
        die(f"cannot work out the GitHub Pages address from remote {remote_url!r}: pass --base-url")
    owner, repo = m.group(1), m.group(2)
    return f"{owner}/{repo}", f"https://{owner.lower()}.github.io/{repo}/"


def check_fresh(board: Path, meta: dict) -> None:
    page = board / "standalone.html"
    built = page.stat().st_mtime
    inputs = [board / "index.html", board / "dashboard.json"]
    inputs += [board / ds["local_file"] for ds in (meta.get("datasets") or {}).values() if ds.get("local_file")]
    stale = [p.name for p in inputs if p.exists() and p.stat().st_mtime > built + 1]
    if stale:
        die(f"standalone.html is older than {', '.join(stale)}: rebuild it first with\n"
            f"  python3 -I .claude/skills/save-dashboard/build_standalone.py {board}")


def check_licence(meta: dict, override: bool) -> str:
    licence = meta.get("licence") or ""
    if re.search(r"personal use only", licence, re.I):
        if not override:
            die("dashboard.json says this page is personal use only: not every source is openly licensed, and\n"
                "publishing would make the page and its data public. Swap the restricted source for an open one, or\n"
                "re-run with --licence-override only if the user has the rights holder's permission.")
        return "personal use only (published with --licence-override)"
    if not licence:
        print("warning: dashboard.json has no licence paragraph; check every source's terms before publishing")
        return "not stated"
    return "shareable" if re.search(r"shareable", licence, re.I) else "see licence"


def topic_title(topic_dir: Path) -> str:
    notes = topic_dir / "notes.org"
    if notes.exists():
        m = re.search(r"^#\+TITLE:\s*(.+)$", notes.read_text(encoding="utf-8"), re.M)
        if m:
            return m.group(1).strip()
    return topic_dir.name.replace("-", " ").capitalize()


def read_sections(board: Path) -> list[dict]:
    """[{id, heading}] of the page's <section>s from index.html, without the Sources card (as build_summary.py)."""
    page = board / "index.html"
    if not page.exists():
        return []
    out = []
    for m in re.finditer(r"<section\b[^>]*\bid=\"([^\"]+)\"[^>]*>(.*?)</section>", page.read_text(encoding="utf-8"), re.S):
        if m.group(1) == "sources":
            continue
        h = re.search(r"<h[12][^>]*>(.*?)</h[12]>", m.group(2), re.S)
        heading = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h.group(1)))).strip() if h else m.group(1)
        out.append({"id": m.group(1), "heading": heading.rstrip("#").strip()})
    return out


def crumbs_bar(site: str, topic: str, title: str) -> str:
    """The breadcrumb bar of a published standalone.html: <site> › <topic> › <dashboard>, with About on the right."""
    e = html.escape
    sep = '<span aria-hidden="true">›</span>'
    return (f'<style>.{CRUMBS_CLASS}{{display:flex;flex-wrap:wrap;gap:4px 8px;align-items:baseline;margin:0 0 16px;'
            f'font:0.8125rem/1.4 var(--font-anthropic-sans,system-ui,sans-serif);color:var(--color-fg-muted,#6b6a66)}}'
            f'.{CRUMBS_CLASS} a{{color:inherit;text-decoration:underline;text-underline-offset:2px}}'
            f'.{CRUMBS_CLASS} a:hover{{color:var(--color-fg,inherit)}}'
            f'.{CRUMBS_CLASS} [aria-current]{{color:var(--color-fg,inherit)}}'
            f'.{CRUMBS_CLASS} .{ABOUT_CLASS}{{margin-left:auto}}</style>\n'
            f'<nav class="{CRUMBS_CLASS}" aria-label="Breadcrumb"><a href="../../../">{e(site)}</a> {sep} '
            f'<a href="../">{e(topic)}</a> {sep} <span aria-current="page">{e(title)}</span>'
            f'<a class="{ABOUT_CLASS}" href="../../../{ABOUT_PAGE}">About</a></nav>\n')


# A bar written by crumbs_bar (or by earlier versions of this script, which had no About link).
CRUMBS_BLOCK = re.compile(r'<style>\.' + CRUMBS_CLASS + r'\{.*?</style>\n<nav class="' + CRUMBS_CLASS + r'".*?</nav>\n', re.S)


def with_breadcrumbs(page: str, site: str, topic: str, title: str) -> str:
    """The published copy of standalone.html: a breadcrumb bar first inside #dash-root (or <body>).
    A page that already has one (a published copy) has it replaced, so the bar can be refreshed in place."""
    nav = crumbs_bar(site, topic, title)
    if CRUMBS_BLOCK.search(page):
        return CRUMBS_BLOCK.sub(lambda _: nav, page, count=1)
    for anchor in ('<div id="dash-root">', "<body>"):
        if anchor in page:
            return page.replace(anchor, anchor + "\n" + nav, 1)
    die("standalone.html has neither <div id=\"dash-root\"> nor <body>: cannot add the breadcrumb bar")


def links_block(published: set[str], topic: str) -> str:
    """The script, after the breadcrumb bar, that unlinks links to dashboards not on the web. published holds
    '<topic>/<dashboard>' for every dashboard on the branch that the page links to."""
    names = json.dumps(sorted(published))
    return (f'<script id="{LINKS_ID}">/* publish-dashboard: linked dashboards on the web; links to others '
            f'become plain text */(() => {{ const on = new Set({names}), topic = {json.dumps(topic)}; '
            r"const re = /^\.\.\/(?:\.\.\/([a-z0-9-]+)\/)?(dashboard-[a-z0-9-]+)\/standalone\.html/; "
            "const fix = (root) => { if (!root.querySelectorAll) return; "
            "const all = root.matches && root.matches('a[href]') ? [root] : [...root.querySelectorAll('a[href]')]; "
            "for (const a of all) { const m = re.exec(a.getAttribute('href') || ''); "
            "if (m && !on.has((m[1] || topic) + '/' + m[2])) a.replaceWith(document.createTextNode(a.textContent)); } }; "
            "new MutationObserver((ms) => { for (const m of ms) for (const n of m.addedNodes) fix(n); })"
            ".observe(document.documentElement, { childList: true, subtree: true }); "
            "document.addEventListener('DOMContentLoaded', () => fix(document)); })();</script>\n")


LINKS_BLOCK = re.compile(r'<script id="' + LINKS_ID + r'">.*?</script>\n', re.S)


def with_sibling_links(page: str, on_web: set[str], topic: str) -> str:
    """The published page with its links block (re)written, if it links to other dashboards; else as it is.
    on_web holds '<topic>/<dashboard>' for every dashboard on the branch."""
    linked = linked_boards(LINKS_BLOCK.sub("", page), topic)
    if not linked:
        return page
    block = links_block(linked & on_web, topic)
    if LINKS_BLOCK.search(page):
        return LINKS_BLOCK.sub(lambda _: block, page, count=1)
    m = CRUMBS_BLOCK.search(page)
    if not m:
        die("published page has no breadcrumb bar to put the links script after")
    return page[:m.end()] + block + page[m.end():]


def refresh_crumbs(wt: Path) -> list[str]:
    """Rewrite the breadcrumb bar of every published standalone.html on the branch (e.g. after the bar changes),
    from its published dashboard.json, and its list of the topic's dashboards on the web (with_sibling_links).
    Returns the pages that changed."""
    on_web = {f"{m.parent.parent.name}/{m.parent.name}" for m in (wt / SITE_DIR).glob("*/*/dashboard.json")}
    changed = []
    for meta_path in sorted((wt / SITE_DIR).glob("*/*/dashboard.json")):
        page_path = meta_path.parent / "standalone.html"
        if not page_path.exists():
            continue
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except ValueError:
            continue
        topic = meta_path.parent.parent.name
        old = page_path.read_text(encoding="utf-8")
        new = with_breadcrumbs(old, SITE_TITLE, title_of(topic, [meta]), meta.get("title") or meta_path.parent.name)
        new = with_sibling_links(new, on_web, topic)
        if new != old:
            page_path.write_text(new, encoding="utf-8")
            changed.append(str(page_path.relative_to(wt)))
    return changed


def _summary_module():
    """build_summary.py (opendata-research skill): its STYLE and helpers, so the site's index pages look like summary.html."""
    path = Path(__file__).resolve().parent.parent / "opendata-research" / "build_summary.py"
    spec = importlib.util.spec_from_file_location("build_summary", path)
    if not spec or not spec.loader or not path.exists():
        die(f"cannot load {path}: the index pages borrow its styles")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


summary = _summary_module()
esc = summary.esc
charts = summary.load_sibling("chart_previews")

INDEX_STYLE = summary.STYLE + """
  .crumbs { display:flex; flex-wrap:wrap; gap:4px 8px; color:var(--muted); font-size:13px; margin:0 0 18px; }
  .crumbs a { color:inherit; }
  .crumbs [aria-current] { color:var(--ink); }
  .crumbs .pub-about { margin-left:auto; }
  ul.boards { margin:12px 0 0; padding:0; list-style:none; display:grid; gap:12px; }
  ul.boards p { margin:2px 0 0; color:var(--muted); font-size:14px; }
  .card > ul { max-width:75ch; margin:8px 0 0; padding-left:20px; display:grid; gap:6px; }
  .card > p + p { margin-top:10px; }
"""

INDEX_FOOTER = ("Generated by <code>publish_dashboard.py</code> (publish-dashboard skill) from each published\n"
                "dashboard's <code>dashboard.json</code>. Each dashboard lists its data sources in its own Sources card.")


def crumbs(root: str, trail: list[str], current: str = "") -> str:
    """The breadcrumb row of an index page: links in `trail` (already HTML), the current page, About on the right.
    `root` is the relative path to the site root ("", "../../")."""
    sep = ' <span aria-hidden="true">›</span> '
    parts = list(trail) + ([f'<span aria-current="page">{esc(current)}</span>'] if current else [])
    about_current = ' aria-current="page"' if current == "About" and not trail[1:] else ""
    return (f'<nav class="crumbs" aria-label="Breadcrumb">{sep.join(parts)}'
            f'<a class="{ABOUT_CLASS}" href="{root}{ABOUT_PAGE}"{about_current}>About</a></nav>')


def render_page(title: str, body: list[str], footer: str = INDEX_FOOTER) -> str:
    """A whole index page in the summary.html format."""
    return "\n".join([f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<style>{INDEX_STYLE}</style>
</head>
<body>
<main>""", *body, f"""<p class="muted">{footer}</p>
</main>
</body>
</html>
"""])


# about.org -> about.html: the small part of org syntax about.org uses. "* Heading" starts a section (the first
# one is the page heading, its text the introduction; the rest are cards), blank lines split paragraphs, "- " starts
# a list item (indented lines continue it), "#+KEYWORD" lines are skipped. Links: [[url][text]], [[url]], bare
# https:// URLs and bare domains (data.gov.ie, github.com/owner/repo).
ORG_LINK = re.compile(r"\[\[([^\]]+)\](?:\[([^\]]+)\])?\]")
BARE_LINK = re.compile(r"(?<![\w/.@-])((?:https?://)?(?:[a-z0-9-]+\.)+(?:ie|eu|com|org|io|net)(?:/[\w./~%-]*[\w/~%-])?)(?![\w@-])", re.I)


def org_inline(s: str) -> str:
    out, last = [], 0
    for m in ORG_LINK.finditer(s):
        out.append(_bare_links(s[last:m.start()]))
        url, label = m.group(1), m.group(2) or m.group(1)
        out.append(f'<a href="{esc(url)}">{esc(label)}</a>')
        last = m.end()
    out.append(_bare_links(s[last:]))
    return "".join(out)


def _bare_links(s: str) -> str:
    out, last = [], 0
    for m in BARE_LINK.finditer(s):
        out.append(esc(s[last:m.start()]))
        text = m.group(1)
        url = text if re.match(r"https?://", text, re.I) else "https://" + text
        out.append(f'<a href="{esc(url)}">{esc(text)}</a>')
        last = m.end()
    out.append(esc(s[last:]))
    return "".join(out)


def org_sections(text: str) -> list[tuple[str, list[str]]]:
    """[(heading, [html block, ...])] for each top-level heading of an org file."""
    sections: list[tuple[str, list[str]]] = []
    para: list[str] = []
    items: list[str] = []

    def blocks() -> list[str]:
        if not sections:
            sections.append(("", []))
        return sections[-1][1]

    def flush_para() -> None:
        if para:
            blocks().append(f"<p>{org_inline(' '.join(para))}</p>")
            para.clear()

    def flush_list() -> None:
        if items:
            blocks().append("<ul>\n" + "\n".join(f"  <li>{org_inline(i)}</li>" for i in items) + "\n</ul>")
            items.clear()

    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("#+") or line.startswith("# "):
            continue
        if m := re.match(r"^(\*+)\s+(.*)$", raw):
            flush_para(); flush_list()
            if len(m.group(1)) == 1:
                sections.append((m.group(2).strip(), []))
            else:
                blocks().append(f"<h3>{org_inline(m.group(2).strip())}</h3>")
        elif not line:
            flush_para()  # a blank line ends a paragraph; list items separated by blank lines stay one list
        elif m := re.match(r"^\s*[-+]\s+(.*)$", raw):
            flush_para()
            items.append(m.group(1).strip())
        elif items and not para and raw[:1].isspace():
            items[-1] += " " + line
        else:
            flush_list()
            para.append(line)
    flush_para(); flush_list()
    return [s for s in sections if s[0] or s[1]]


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-") or "section"


def about_page(text: str) -> str:
    """about.html at the site root, from about.org: the first heading and its text as the page heading and
    introduction, every later heading as a card (no contents list, unlike the index pages)."""
    sections = org_sections(text)
    if not sections:
        die(f"{ABOUT_SOURCE} has no content")
    (title, intro), rest = sections[0], sections[1:]
    title = title or "About"
    out = [crumbs("", [f'<a href="./">{esc(SITE_TITLE)}</a>'], "About"),
           f"<h1>{esc(title)}</h1>"]
    out += [b.replace("<p>", '<p class="lede">', 1) if b.startswith("<p>") else b for b in intro]
    # No contents list: the page is short enough to read straight through.
    for heading, body in rest:
        out.append(f'<section class="card" id="{slug(heading)}">')
        out.append(f"<h2>{esc(heading)}</h2>")
        out += body
        out.append("</section>")
    return render_page(f"{title}: {SITE_TITLE}", out,
                       footer=f"Generated by <code>publish_dashboard.py</code> (publish-dashboard skill) from "
                              f"<code>{ABOUT_SOURCE}</code>.")


def published_boards(wt: Path) -> dict[str, list[dict]]:
    """{topic: [dashboard.json + folder]} for every dashboard on the branch, latest published first."""
    topics: dict[str, list[dict]] = {}
    for f in sorted((wt / SITE_DIR).glob("*/*/dashboard.json")):
        try:
            meta = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            continue
        meta["_folder"] = f.parent.name
        topics.setdefault(f.parent.parent.name, []).append(meta)
    for boards in topics.values():
        boards.sort(key=lambda m: (m.get("title") or "").lower())
        boards.sort(key=lambda m: published_at(m), reverse=True)
    return topics


def published_at(m: dict) -> str:
    return (m.get("published") or {}).get("published_at") or ""


def title_of(topic: str, boards: list[dict]) -> str:
    for m in boards:
        t = (m.get("published") or {}).get("topic_title")
        if t:
            return t
    return topic.replace("-", " ").capitalize()


def plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def without_bars(page: bytes) -> bytes:
    """A published page without its breadcrumb bar and links script, which change without the charts changing."""
    return LINKS_BLOCK.sub("", CRUMBS_BLOCK.sub("", page.decode("utf-8"))).encode("utf-8")


def topic_index(topic: str, boards: list[dict], previews: dict) -> str:
    """dashboards/<topic>/index.html: one card per published dashboard, as summary.html lays out a topic, with each
    one's first chart (previews, from chart_previews.py) beside its summary."""
    title = title_of(topic, boards)
    out = [crumbs("../../", [f'<a href="../../">{esc(SITE_TITLE)}</a>'], title),
           f"<h1>{esc(title)}: dashboards</h1>",
           f'<p class="lede">The {plural(len(boards), "published dashboard")} from the <code>{esc(topic)}</code> research topic:\n'
           "what each shows and its sections, latest published first. Each is a single page that opens in the browser,\n"
           "with its data built in; its Sources card says where the data came from and under what licence.</p>",
           '<ul class="toc">']
    for m in boards:
        out.append(f'  <li><a href="#{esc(m["_folder"])}">{esc(m.get("title"))}</a> '
                   f'<span class="muted">· published {esc(published_at(m))}</span></li>')
    out.append("</ul>")
    for m in boards:
        d, pub = m["_folder"], m.get("published") or {}
        link = f"{d}/standalone.html"
        out.append(f'<section class="card" id="{esc(d)}">')
        out.append(f'<h2>{esc(m.get("title"))}</h2>')
        out.append('<div class="meta">'
                   f'<span>page version {esc(pub.get("page_version", m.get("page_version")))}</span>'
                   f'<span>published {esc(published_at(m))}</span>'
                   f'<span><a class="open" href="{esc(link)}">Open dashboard</a></span></div>')
        text = f'<p>{esc(m["summary"])}</p>' if m.get("summary") else ""
        if d in previews:
            out += ['<div class="intro">', text or "<p></p>", charts.figure(previews[d], esc), "</div>"]
        elif text:
            out.append(text)
        sections = pub.get("sections") or []
        if sections:
            out.append('<h3>Sections</h3><ol class="sections">')
            for s in sections:
                out.append(f'  <li><a href="{esc(link)}#{esc(s["id"])}">{esc(s["heading"])}</a></li>')
            out.append("</ol>")
        out.append(f'<p class="sharing"><strong>Sharing:</strong> {esc(summary.sharing(m.get("licence") or ""))}</p>')
        out.append("</section>")
    return render_page(f"{title}: dashboards", out)


def home_index(topics: dict[str, list[dict]], repo_name: str) -> str:
    """index.html at the site root: one card per topic, listing its dashboards with their summaries."""
    order = sorted(topics.items(), key=lambda kv: title_of(*kv).lower())
    n = sum(len(b) for b in topics.values())
    repo = f'<a href="https://github.com/{esc(repo_name)}">github.com/{esc(repo_name)}</a>' if re.fullmatch(r"[\w.-]+/[\w.-]+", repo_name) else "this repository"
    out = [crumbs("", []),
           f"<h1>{esc(SITE_TITLE)}</h1>",
           f'<p class="lede">{plural(n, "dashboard")} in {plural(len(topics), "topic")}, made from open data sources,\n'
           f"mostly about Ireland. All were made with <a href=\"https://claude.com/claude-code\">Claude Code</a>, guided by\n"
           f"{repo} (the repository behind this site), to find interesting datasets, combine them and chart them.</p>",
           '<ul class="toc">']
    for topic, boards in order:
        out.append(f'  <li><a href="#{esc(topic)}">{esc(title_of(topic, boards))}</a> '
                   f'<span class="muted">· {plural(len(boards), "dashboard")}</span></li>')
    out.append("</ul>")
    for topic, boards in order:
        href = f"{SITE_DIR}/{topic}/"
        out.append(f'<section class="card" id="{esc(topic)}">')
        out.append(f'<h2><a href="{esc(href)}">{esc(title_of(topic, boards))}</a></h2>')
        out.append('<div class="meta">'
                   f'<span>{plural(len(boards), "dashboard")}</span>'
                   f'<span>latest published {esc(published_at(boards[0]))}</span>'
                   f'<span><a class="open" href="{esc(href)}">Topic page</a></span></div>')
        out.append('<ul class="boards">')
        for m in boards:
            out.append(f'  <li><a class="open" href="{esc(href + m["_folder"])}/standalone.html">{esc(m.get("title"))}</a>'
                       + (f'<p>{esc(m["summary"])}</p>' if m.get("summary") else "") + "</li>")
        out.append("</ul>")
        out.append("</section>")
    return render_page(SITE_TITLE, out)


def write_indexes(wt: Path, repo_name: str) -> list[str]:
    """Regenerate dashboards/<topic>/index.html for every topic and the home page index.html."""
    topics = published_boards(wt)
    written = []
    for topic, boards in topics.items():
        folder = wt / SITE_DIR / topic
        previews = charts.previews(folder, [m["_folder"] for m in boards], folder / "index.html", without_bars)
        (folder / "index.html").write_text(topic_index(topic, boards, previews), encoding="utf-8")
        written.append(f"{SITE_DIR}/{topic}/index.html")
    (wt / "index.html").write_text(home_index(topics, repo_name), encoding="utf-8")
    written.append("index.html")
    return written


def write_about(wt: Path, repo: Path) -> list[str]:
    """about.html at the site root from <repo>/about.org. Without about.org the branch's copy (if any) is kept."""
    source = repo / ABOUT_SOURCE
    if not source.exists():
        if (wt / ABOUT_PAGE).exists():
            print(f"warning: no {ABOUT_SOURCE} in {repo}: keeping the published {ABOUT_PAGE} as it is")
        else:
            print(f"warning: no {ABOUT_SOURCE} in {repo} and no {ABOUT_PAGE} on the branch: the About links will 404")
        return []
    (wt / ABOUT_PAGE).write_text(about_page(source.read_text(encoding="utf-8")), encoding="utf-8")
    return [ABOUT_PAGE]


def write_site(wt: Path, repo_name: str, repo: Path) -> tuple[list[str], list[str]]:
    """Every generated page: the index pages, about.html, and the breadcrumb bar of each published dashboard.
    Returns (site pages, dashboard pages whose bar changed)."""
    return write_indexes(wt, repo_name) + write_about(wt, repo), refresh_crumbs(wt)


def needed_files(board: Path) -> list[Path]:
    """standalone.html plus every local file it references, all inside the dashboard folder."""
    page = board / "standalone.html"
    files = [page]
    text = page.read_text(encoding="utf-8")
    for m in LOCAL_REF.finditer(text):
        ref = (m.group(1) or m.group(2) or "").strip()
        if not ref or EXTERNAL.match(ref):
            continue
        ref = ref.split("#")[0].split("?")[0]
        if not ref or SIBLING_REF.fullmatch(ref):
            continue  # empty, or another dashboard's page (handled by with_sibling_links)
        target = (board / ref).resolve()
        if board.resolve() not in target.parents:
            die(f"standalone.html references {ref!r}, outside the dashboard folder: it would not work once published")
        if not target.is_file():
            die(f"standalone.html references {ref!r}, which does not exist in {board}")
        if target not in files:
            files.append(target)
    return files


def data_files(board: Path, meta: dict) -> dict[str, Path]:
    """The page's data files by dataset id (dashboard.json datasets), for the ones kept in the dashboard folder."""
    found = {}
    for ds_id, ds in (meta.get("datasets") or {}).items():
        name = ds.get("local_file")
        if not name:
            continue
        path = (board / name).resolve()
        if path.is_file() and path.is_relative_to(board):
            found[ds_id] = path
        else:
            print(f"data file:  {name} is outside the dashboard folder or missing, so it is not published "
                  "(the page still has its copy inside)")
    return found


DATA_LINK = re.compile(r'<a class="([\w-]+-dl)" data-id="([^"]+)"((?:(?! href=)[^>])*)>')


def with_data_links(page: str, names: dict[str, str]) -> str:
    """Point the page's download links (<a class="...-dl" data-id="...">, save-dashboard skill step 3) at the data files
    published beside it. The page's own script fills in only links with no href, so it leaves these alone."""
    def link(m):
        name = names.get(html.unescape(m.group(2)))
        if not name:
            return m.group(0)
        return f'<a class="{m.group(1)}" data-id="{m.group(2)}" href="{html.escape(name)}" download{m.group(3)}>'
    return DATA_LINK.sub(link, page)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dashboard", nargs="?", help="data/<topic>/dashboard-<name> (leave out with --site)")
    ap.add_argument("--site", action="store_true",
                    help="regenerate only the site pages (index pages, about.html, every dashboard's breadcrumb bar)")
    ap.add_argument("--dry-run", action="store_true", help="show what would be published; no commit, no push")
    ap.add_argument("--show", action="store_true",
                    help="with --dry-run: print the index pages, about.html and the breadcrumb bar")
    ap.add_argument("--licence-override", action="store_true",
                    help="publish a personal-use-only page (only with the rights holder's permission)")
    ap.add_argument("--base-url", help="site address instead of https://<owner>.github.io/<repo>/")
    args = ap.parse_args()
    if args.site == bool(args.dashboard):
        ap.error("give a dashboard folder, or --site with no dashboard")

    board = meta_path = meta = None
    if args.dashboard:
        board = Path(args.dashboard).resolve()
        meta_path = board / "dashboard.json"
        if not board.name.startswith("dashboard-") or not meta_path.exists():
            die(f"{board} is not a dashboard folder (dashboard-*/ with a dashboard.json)")
        if not (board / "standalone.html").exists():
            die(f"no standalone.html in {board}: build it first with build_standalone.py")
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        check_fresh(board, meta)
        sharing = check_licence(meta, args.licence_override)
        data = data_files(board, meta)
        files = list(dict.fromkeys([*needed_files(board), *data.values()]))
        data_names = {ds_id: path.relative_to(board).as_posix() for ds_id, path in data.items()}

    repo = Path(git("rev-parse", "--show-toplevel", cwd=board or Path.cwd()))
    remote_url = git("remote", "get-url", REMOTE, cwd=repo)
    if args.base_url:
        repo_name, base = remote_url, args.base_url
    else:
        repo_name, base = pages_base(remote_url)
    base = base.rstrip("/") + "/"
    today = datetime.date.today().isoformat()

    # Base the commit on the local public branch if it already contains origin/public, else on origin/public.
    git("fetch", "--quiet", REMOTE, BRANCH, cwd=repo)
    remote_sha = git("rev-parse", f"{REMOTE}/{BRANCH}", cwd=repo)
    local_sha = subprocess.run(["git", "rev-parse", "--verify", "--quiet", f"refs/heads/{BRANCH}"], cwd=repo,
                               text=True, capture_output=True).stdout.strip()
    start = remote_sha
    if local_sha and local_sha != remote_sha:
        if subprocess.run(["git", "merge-base", "--is-ancestor", remote_sha, local_sha], cwd=repo).returncode == 0:
            start = local_sha  # local public is ahead (unpushed commits): build on it and push them too
        elif subprocess.run(["git", "merge-base", "--is-ancestor", local_sha, remote_sha], cwd=repo).returncode != 0:
            die(f"local {BRANCH} and {REMOTE}/{BRANCH} have diverged: sort that out first")

    tmp = Path(tempfile.mkdtemp(prefix="publish-dashboard-"))
    wt = tmp / BRANCH
    git("worktree", "add", "--quiet", "--detach", str(wt), start, cwd=repo)
    try:
        if board:
            topic = board.parent.name
            version = meta.get("page_version")
            rel = f"{SITE_DIR}/{topic}/{board.name}/"
            url = f"{base}{rel}standalone.html"
            dest = wt / rel
            t_title = topic_title(board.parent)
            # The published copy of each file: standalone.html with the breadcrumb bar, the rest as they are.
            copies = {}
            for f in files:
                name = f.relative_to(board)
                copies[name] = (with_breadcrumbs(with_data_links(f.read_text(encoding="utf-8"), data_names), SITE_TITLE, t_title,
                                                 meta.get("title") or board.name)
                                .encode("utf-8") if str(name) == "standalone.html" else f.read_bytes())
            # Republishing an unchanged page keeps the earlier published_at, so it makes no new commit.
            prev = {}
            if (dest / "dashboard.json").exists():
                old = json.loads((dest / "dashboard.json").read_text(encoding="utf-8"))
                def on_branch(n):
                    data = (dest / n).read_bytes()
                    return LINKS_BLOCK.sub("", data.decode("utf-8")).encode("utf-8") if str(n) == "standalone.html" else data
                same = all((dest / n).exists() and on_branch(n) == data for n, data in copies.items())
                if same and {k: v for k, v in old.items() if k != "published"} == {k: v for k, v in meta.items() if k != "published"}:
                    prev = old.get("published") or {}
            if dest.exists():
                shutil.rmtree(dest)
            dest.mkdir(parents=True)
            for name, data in copies.items():
                (dest / name).parent.mkdir(parents=True, exist_ok=True)
                (dest / name).write_bytes(data)
            record = {"url": url, "site": "GitHub Pages", "repo": repo_name, "branch": BRANCH, "path": rel,
                      "published_at": prev.get("published_at") or today, "page_version": version}
            public_meta = dict(meta, published=dict(record, topic_title=t_title, sections=read_sections(board)))
            (dest / "dashboard.json").write_text(json.dumps(public_meta, indent=2, ensure_ascii=False) + "\n",
                                                 encoding="utf-8")
        pages, bars = write_site(wt, repo_name, repo)
        git("add", "--all", *([rel] if board else []), *pages, *bars, cwd=wt)
        changed = git("diff", "--cached", "--stat", cwd=wt)

        if board:
            print(f"dashboard:  {topic}/{board.name} (page version {version}, licence: {sharing})")
            print(f"files:      {', '.join(str(f.relative_to(board)) for f in files)} (with breadcrumbs) + dashboard.json")
            print(f"topic page: {base}{SITE_DIR}/{topic}/")
            print(f"target:     {BRANCH}:{rel}")
            print(f"address:    {url}")
            linked = sorted(linked_boards(copies[Path("standalone.html")].decode("utf-8"), topic) - {f"{topic}/{board.name}"})
            if linked:
                here = {f"{m.parent.parent.name}/{m.parent.name}" for m in (wt / SITE_DIR).glob("*/*/dashboard.json")}
                off = [d for d in linked if d not in here]
                print(f"links to:   {len(linked)} other dashboards; {len(linked) - len(off)} on the web"
                      + (f", {len(off)} not (shown as plain text until published): {', '.join(off)}" if off else ""))
        print(f"site pages: {', '.join(pages)}")
        if bars:
            print(f"breadcrumb bars refreshed: {', '.join(bars)}")
        print(f"about page: {base}{ABOUT_PAGE}")
        print(changed or "no changes: the public branch already has these exact pages")
        if args.dry_run:
            if args.show:
                for p in pages:
                    print(f"\n----- {p} -----\n" + (wt / p).read_text(encoding="utf-8"))
                shown = (dest / "standalone.html") if board else next(iter(sorted((wt / SITE_DIR).glob("*/*/standalone.html"))), None)
                if shown:
                    page = shown.read_text(encoding="utf-8")
                    i = page.find(f'<nav class="{CRUMBS_CLASS}"')
                    print(f"----- breadcrumb bar ({shown.relative_to(wt)}) -----\n" + page[i:page.find("</nav>", i) + 6])
            print("dry run: nothing committed or pushed" + (", dashboard.json unchanged" if board else ""))
            return

        if changed:
            msg = f"Publish {topic}/{board.name} v{version}" if board else "Update site pages"
            git("commit", "--quiet", "-m", msg, cwd=wt)
        sha = git("rev-parse", "HEAD", cwd=wt)
        if sha != remote_sha:
            git("push", "--quiet", REMOTE, f"HEAD:refs/heads/{BRANCH}", cwd=wt)
            print(f"pushed {sha[:12]} to {REMOTE}/{BRANCH}")
        # Keep the local public branch in step (it is not checked out anywhere we touch).
        git("update-ref", f"refs/heads/{BRANCH}", sha, cwd=repo)
    finally:
        git("worktree", "remove", "--force", str(wt), cwd=repo)
        shutil.rmtree(tmp, ignore_errors=True)

    if not board:
        return
    # The record does not change the page, so keep dashboard.json's modification time: otherwise the freshness
    # check would call standalone.html stale on the next publish.
    stat = meta_path.stat()
    meta["published"] = dict(record, commit=sha)
    meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.utime(meta_path, (stat.st_atime, stat.st_mtime))
    print(f"recorded in {meta_path.relative_to(repo)}: published.url = {url}")
    print("GitHub Pages usually serves the new copy within a minute or two.")


if __name__ == "__main__":
    main()
