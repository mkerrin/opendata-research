"""Write data/<topic>/summary.html: one short page listing every dashboard in a topic and what it shows.

Usage:  python3 -I .claude/skills/opendata-research/build_summary.py data/<topic>

For each data/<topic>/dashboard-*/ folder it reads:
  dashboard.json   title, summary (a hand-written paragraph: what the dashboard shows), page_version, saved_at,
                   published (written by the publish-dashboard skill: url, published_at, page_version of the
                   copy on the web), artifact_url / artifact_status (claude.ai), and licence (only to say
                   whether the page can be shared)
  index.html       the id and <h1>/<h2> heading of each <header> and <section> (the Sources card and the page
                   header are left out)
and the topic's notes.org #+TITLE for the page heading, and any #+SUMMARY_NOTE: lines in notes.org, each shown as a
paragraph under the opening one (org links [[url][text]] and bare https:// addresses become links), e.g. to say which
publisher's collection the topic covers.

First chart: to the right of its description (below it on a narrow screen) each dashboard shows a snapshot of its first chart, taken from standalone.html by
chart_previews.py (needs Chrome or Chromium) and embedded in this page; only dashboards that changed are retaken.

Data sources: each dashboard gets one short Sources list under its sections, each source's ID and title from its
Sources table (via build_sources.py's board_sources, so the IDs and anchors match), linked to its row on sources.html
when that page exists, otherwise to the dashboard's own Sources row. The full source tables, coverage and licences
stay off this page (the user found them too much to read, 2026-12-09): they are on sources.html and each dashboard. Dashboards are listed most recently saved first. A dashboard with no "summary" in its
dashboard.json is listed with a note asking for one, and the script prints which ones those are. A dashboard whose
dashboard.json has "retired" (when and why, e.g. "2026-12-18: moved into dashboard-revenue") is left out: its folder is
kept as a record, but it is no longer a dashboard of the topic.

It then rebuilds data/summary.html, the list of every topic's dashboards (build_all_summary.py).
"""

import html
import importlib.util
import json
import re
import sys
from pathlib import Path


def load_sibling(name: str):
    """A script beside this one, loaded by path (build_sources.py imports this module, so load it only when needed)."""
    spec = importlib.util.spec_from_file_location(name, Path(__file__).resolve().with_name(f"{name}.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def text(fragment: str) -> str:
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", fragment))).strip()


def read_sections(page: str) -> list[dict]:
    """Section ids and headings from a dashboard's index.html."""
    sections = []
    for m in re.finditer(r"<(header|section)\b[^>]*\bid=\"([^\"]+)\"[^>]*>(.*?)</\1>", page, re.S):
        sid, body = m.group(2), m.group(3)
        h = re.search(r"<h[12][^>]*>(.*?)</h[12]>", body, re.S)
        heading = text(h.group(1)) if h else sid
        sections.append({"id": sid, "tag": m.group(1), "heading": heading.rstrip("#").strip()})
    return sections


def sharing(licence: str) -> str:
    """One line on whether the page can be shared, from dashboard.json's licence paragraph."""
    if re.search(r"personal use only", licence, re.I):
        return "Personal use only: not every source is openly licensed."
    if re.search(r"shareable", licence, re.I):
        return "Shareable, with credit to its sources."
    return "Not stated: see the dashboard's Sources card."


def web_status(m: dict) -> str:
    """HTML for one line: published on the web (with its address) or not, from dashboard.json's "published"."""
    pub = m.get("published") or {}
    url = pub.get("url")
    if not url:
        return "<strong>On the web:</strong> not published."
    when = f' on {esc(pub["published_at"])}' if pub.get("published_at") else ""
    line = (f'<strong>On the web:</strong> published{when} (page version {esc(pub.get("page_version"))}) at '
            f'<a class="url" href="{esc(url)}">{esc(url)}</a>')
    local, online = m.get("page_version"), pub.get("page_version")
    if isinstance(local, int) and isinstance(online, int) and local > online:
        line += f' <span class="stale">· local page version {local} is newer: publish again to update it</span>'
    return line


def topic_title(topic: Path) -> str:
    notes = topic / "notes.org"
    if notes.exists():
        m = re.search(r"^#\+TITLE:\s*(.+)$", notes.read_text(encoding="utf-8"), re.M)
        if m:
            return m.group(1).strip()
    return topic.name.replace("-", " ").capitalize()


def summary_notes(topic: Path) -> list[str]:
    """HTML for each #+SUMMARY_NOTE: line in notes.org: escaped text, with org links and bare URLs made into links."""
    notes = topic / "notes.org"
    if not notes.exists():
        return []
    out = []
    for line in re.findall(r"^#\+SUMMARY_NOTE:\s*(.+)$", notes.read_text(encoding="utf-8"), re.M):
        parts, pos = [], 0
        for m in re.finditer(r"\[\[(https?://[^\]]+)\](?:\[([^\]]+)\])?\]|(https?://[^\s<>\]]+)", line):
            parts.append(esc(line[pos:m.start()]))
            url = m.group(1) or m.group(3)
            parts.append(f'<a href="{esc(url)}">{esc(m.group(2) or url)}</a>')
            pos = m.end()
        parts.append(esc(line[pos:]))
        out.append("".join(parts).strip())
    return out


def esc(s) -> str:
    return html.escape(str(s or ""), quote=True)


STYLE = """
  /* The dashboards' look (save-dashboard build_standalone.py TOKENS and the gs- card styles): keep the values in step.
     --ink, --muted, --line, --card, --bg and --accent are kept as names because publish_dashboard.py's index pages use them. */
  :root {
    color-scheme: light;
    --font-sans: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
    --font-serif: Georgia, "Times New Roman", serif;
    --bg: #f9f9f7; --card: #fcfcfb; --ink: #0b0b0b; --muted: #6b6a66; --line: #e1e0d9; --warn: #8a5a00;
    --accent: var(--ink); --radius: 8px;
  }
  @media (prefers-color-scheme: dark) {
    :root { color-scheme: dark; --bg: #0d0d0d; --card: #1a1a19; --ink: #f0efec; --muted: #a3a29a; --line: #2c2c2a; --warn: #fab219; }
  }
  * { box-sizing:border-box; }
  html, body { margin:0; background:var(--bg); color:var(--ink); font-family:var(--font-sans); font-size:15px; line-height:1.5; }
  main { max-width:1100px; margin:0 auto; padding:24px max(16px, env(safe-area-inset-left, 0px)) 32px; display:grid; gap:20px; }
  main > * { margin:0; }
  h1 { font-family:var(--font-serif); font-weight:400; font-size:1.875rem; margin:0; text-wrap:balance; }
  h2 { font-size:1.0625rem; font-weight:600; margin:0; }
  h3 { font-size:0.75rem; font-weight:600; color:var(--muted); text-transform:uppercase; letter-spacing:.04em; margin:16px 0 6px; }
  a { color:inherit; text-decoration:underline; text-underline-offset:2px; }
  a:hover { text-decoration-thickness:2px; }
  .lede { color:var(--muted); max-width:70ch; }
  main > h1 + .lede { margin-top:-16px; }
  .muted { color:var(--muted); }
  main > p.muted { font-size:0.75rem; }
  .toc { padding:0; list-style:none; display:grid; gap:4px; }
  .card { background:var(--card); border:1px solid var(--line); border-radius:var(--radius); padding:20px; min-width:0; }
  .card:target { border-color:var(--muted); }
  .card > p { max-width:75ch; }
  .meta { display:flex; flex-wrap:wrap; gap:4px 16px; color:var(--muted); font-size:0.75rem; margin:4px 0 12px; }
  .open { font-weight:600; color:var(--ink); }
  code { font:0.8125rem ui-monospace,SFMono-Regular,Menlo,monospace; }
  .intro { display:grid; grid-template-columns:minmax(0,1fr) minmax(0,420px); gap:12px 28px; align-items:start; }
  .intro > p { margin:0; max-width:75ch; }
  .preview { margin:4px 0 0; max-width:520px; }
  .preview a { display:block; }
  .preview img { display:block; width:100%; height:auto; border:1px solid var(--line); border-radius:var(--radius); }
  .preview figcaption { font-size:0.75rem; color:var(--muted); margin-top:6px; }
  ol.sections { margin:0; padding-left:20px; columns:2; column-gap:28px; font-size:0.875rem; }
  ol.sections li { break-inside:avoid; margin:0 0 4px; }
  ul.srcs { margin:0; padding-left:20px; font-size:0.875rem; }
  ul.srcs li { margin:0 0 4px; }
  ul.srcs .id { font:0.8125rem ui-monospace,SFMono-Regular,Menlo,monospace; }
  .sharing { font-size:0.75rem; color:var(--muted); margin:14px 0 0; }
  .sharing strong { color:var(--ink); font-weight:600; }
  .web { font-size:0.75rem; color:var(--muted); margin:10px 0 0; }
  .web .url { word-break:break-all; }
  .stale { color:var(--warn); }
  @media (max-width:700px) { ol.sections { columns:1; } .intro { grid-template-columns:minmax(0,1fr); } }
"""


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("usage: build_summary.py data/<topic>")
    topic = Path(sys.argv[1]).resolve()
    out_path = topic / "summary.html"

    bsrc = load_sibling("build_sources")
    charts = load_sibling("chart_previews")
    folders = bsrc.load_folders(topic)
    boards = []
    for d in sorted(topic.glob("dashboard-*/")):
        if not (d / "dashboard.json").exists():
            print(f"  skipped {d.name}: no dashboard.json")
            continue
        meta = json.loads((d / "dashboard.json").read_text(encoding="utf-8"))
        if meta.get("retired"):
            print(f"  skipped {d.name}: retired ({meta['retired']})")
            continue
        page = d / "index.html"
        sections = read_sections(page.read_text(encoding="utf-8")) if page.exists() else []
        sections = [s for s in sections if s["id"] != "sources" and s["tag"] != "header"]
        boards.append({"dir": d.name, "meta": meta, "sections": sections,
                       "sources": bsrc.board_sources(topic, d, folders),
                       "standalone": (d / "standalone.html").exists()})
    boards.sort(key=lambda b: (b["meta"].get("saved_at") or "", b["meta"].get("page_version") or 0), reverse=True)

    previews = charts.previews(topic, [b["dir"] for b in boards], out_path)

    title = topic_title(topic)
    on_web = sum(1 for b in boards if (b["meta"].get("published") or {}).get("url"))
    on_claude = sum(1 for b in boards if b["meta"].get("artifact_url"))
    status_line = ("None is published on the web." if not on_web
                   else f"{on_web} {'is' if on_web == 1 else 'are'} published on the web: see each card for its address.")
    if on_claude:
        status_line += f" {on_claude} {'is' if on_claude == 1 else 'are'} also published to claude.ai."
    # Link the sources page (build_sources.py) when it exists; each card lists only its sources' IDs and titles.
    has_sources = (topic / "sources.html").exists()
    if has_sources:
        status_line += ' Their data sources are listed together on <a href="sources.html">the data sources page</a>.'
    out = [f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}: dashboards</title>
<style>{STYLE}</style>
</head>
<body>
<main>
<h1>{esc(title)}: dashboards</h1>
<p class="lede">The {len(boards)} dashboard{"" if len(boards) == 1 else "s"} in this research topic: what each shows, its
first chart, sections and data sources, most recently saved first. Each opens offline from its <code>standalone.html</code>. {status_line}</p>
""" + "".join(f'<p class="lede">{n}</p>\n' for n in summary_notes(topic)) + """<ul class="toc">"""]
    for b in boards:
        out.append(f'  <li><a href="#{esc(b["dir"])}">{esc(b["meta"].get("title"))}</a> '
                   f'<span class="muted">· saved {esc(b["meta"].get("saved_at"))}</span></li>')
    out.append("</ul>")

    for b in boards:
        m, d = b["meta"], b["dir"]
        url = m.get("artifact_url")
        pub_url = (m.get("published") or {}).get("url")
        status = ("published on the web" if pub_url else "not published") + (
            f' · <a href="{esc(url)}">claude.ai artifact</a>' if url
            else f' · claude.ai: {esc(m["artifact_status"])}' if m.get("artifact_status") else "")
        out.append(f'<section class="card" id="{esc(d)}">')
        out.append(f'<h2>{esc(m.get("title"))}</h2>')
        out.append('<div class="meta">'
                   f'<span><code>{esc(d)}/</code></span>'
                   f'<span>page version {esc(m.get("page_version"))}</span>'
                   f'<span>saved {esc(m.get("saved_at"))}</span><span>{status}</span>'
                   + (f'<span><a class="open" href="{esc(d)}/standalone.html">Open dashboard</a></span>'
                      if b["standalone"] else "<span>no standalone.html: build it first</span>")
                   + "</div>")
        if d in previews:  # the description with the first chart on its right
            out.append('<div class="intro">')
        out.append(f'<p>{esc(m["summary"])}</p>' if m.get("summary") else
                   '<p class="muted">No description yet: add a "summary" to its dashboard.json.</p>')
        if d in previews:
            out.append(charts.figure(previews[d], esc))
            out.append("</div>")
        if b["sections"]:
            out.append('<h3>Sections</h3><ol class="sections">')
            for s in b["sections"]:
                out.append(f'  <li><a href="{esc(d)}/standalone.html#{esc(s["id"])}">{esc(s["heading"])}</a></li>')
            out.append("</ol>")
        if b["sources"]:
            out.append('<h3>Sources</h3><ul class="srcs">')
            for s in b["sources"]:
                href = f'sources.html#{s["anchor"]}' if has_sources else f'{d}/standalone.html#{s["row"]}'
                out.append(f'  <li><a class="id" href="{esc(href)}">{esc(s["label"])}</a> · {esc(s["title"])}</li>')
            out.append("</ul>")
        out.append(f'<p class="web">{web_status(m)}</p>')
        out.append(f'<p class="sharing"><strong>Sharing:</strong> {esc(sharing(m.get("licence") or ""))}</p>')
        out.append("</section>")

    sources_note = (' All of them, one row per dataset, are on <a href="sources.html">the data sources page</a>.'
                    if has_sources else "")
    out.append(f"""<p class="muted">Generated by <code>build_summary.py</code> (opendata-research skill) from each
dashboard's <code>dashboard.json</code> and <code>index.html</code>, with each first chart photographed from its
<code>standalone.html</code>. Each dashboard's full source details (coverage,
licence) are in its own Sources card.{sources_note}</p>
</main>
</body>
</html>
""")
    out_path.write_text("\n".join(out), encoding="utf-8")
    print(f"wrote {out_path}: {len(boards)} dashboards")
    for b in boards:
        note = "" if b["meta"].get("summary") else "  (no summary in dashboard.json)"
        pub = (b["meta"].get("published") or {}).get("url")
        print(f"  {b['dir']}: {len(b['sections'])} sections, {len(b['sources'])} sources{note}" + (f"  published: {pub}" if pub else ""))
    load_sibling("build_all_summary").build(topic.parent)  # data/summary.html, every topic's dashboards


if __name__ == "__main__":
    main()
