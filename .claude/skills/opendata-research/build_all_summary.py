"""Write data/summary.html: one page listing every dashboard in every topic, with a link to open each.

Usage:  python3 -I .claude/skills/opendata-research/build_all_summary.py data

build_summary.py also runs this after writing a topic's summary.html, so the page is normally kept up to date by that.

For each data/<topic>/dashboard-*/dashboard.json it reads title, summary (one paragraph per line), page_version,
saved_at, published (url of the copy on the web) and retired. Topics, and the dashboards in each, are listed most
recently saved first; each topic links to its own summary.html and sources.html when they exist. Retired dashboards
are in a section of their own at the end, with when and why. The topic title is the #+TITLE of its notes.org.
Styling and helpers come from build_summary.py, so the page looks like a topic's summary.html.
"""

import importlib.util
import json
import sys
from pathlib import Path

_spec = importlib.util.spec_from_file_location("build_summary", Path(__file__).resolve().with_name("build_summary.py"))
bs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bs)
esc = bs.esc

STYLE = bs.STYLE + """
  ul.boards { list-style:none; margin:12px 0 0; padding:0; }
  ul.boards > li { border-top:1px solid var(--line); padding:12px 0; }
  ul.boards > li:last-child { padding-bottom:0; }
  ul.boards .meta { margin:2px 0 6px; }
  .desc { margin:0 0 4px; max-width:75ch; font-size:0.875rem; }
"""


def saved_key(board: tuple[Path, dict]) -> tuple:
    return board[1].get("saved_at") or "", board[1].get("page_version") or 0


def web_url(meta: dict) -> str | None:
    return (meta.get("published") or {}).get("url")


def count(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def row(data: Path, folder: Path, meta: dict) -> str:
    """One dashboard: title linked to its standalone.html, saved date, version, web link and description."""
    rel = folder.relative_to(data).as_posix()
    title = esc(meta.get("title") or folder.name)
    if (folder / "standalone.html").exists():
        title = f'<a class="open" href="{esc(rel)}/standalone.html">{title}</a>'
    else:
        title = f'<span class="open">{title}</span> <span class="muted">· no standalone.html: build it first</span>'
    url = web_url(meta)
    web = f'<a href="{esc(url)}">On the web</a>' if url else "Local only"
    retired = (f'<p class="desc muted">{esc(folder.parent.name)} · retired {esc(meta["retired"])}</p>'
               if meta.get("retired") else "")
    desc = "".join(f'<p class="desc">{esc(line.strip())}</p>'
                   for line in (meta.get("summary") or "").splitlines() if line.strip())
    return (f'<li>{title}<div class="meta"><span>saved {esc(meta.get("saved_at"))}</span>'
            f'<span>page version {esc(meta.get("page_version"))}</span><span>{web}</span></div>{retired}{desc}</li>')


def build(data: Path) -> Path:
    data = data.resolve()
    topics, retired = [], []
    for topic in sorted(p for p in data.iterdir() if p.is_dir()):
        live = []
        for f in sorted(topic.glob("dashboard-*/dashboard.json")):
            meta = json.loads(f.read_text(encoding="utf-8"))
            (retired if meta.get("retired") else live).append((f.parent, meta))
        if live:
            topics.append((topic, bs.topic_title(topic), sorted(live, key=saved_key, reverse=True)))
    if not topics and not retired:
        sys.exit(f"no <topic>/dashboard-*/dashboard.json under {data}: nothing written")
    topics.sort(key=lambda t: saved_key(t[2][0]), reverse=True)
    retired.sort(key=saved_key, reverse=True)

    total = sum(len(boards) for _, _, boards in topics)
    on_web = sum(1 for _, _, boards in topics for _, meta in boards if web_url(meta))
    lede = (f"{count(total, 'dashboard')} in {count(len(topics), 'research topic')}, most recently saved first. "
            f"{on_web} {'is' if on_web == 1 else 'are'} published on the web.")
    if retired:
        lede += f" {count(len(retired), 'retired dashboard')} {'is' if len(retired) == 1 else 'are'} listed at the end."
    out = [f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>All dashboards</title>
<style>{STYLE}</style>
</head>
<body>
<main>
<h1>All dashboards</h1>
<p class="lede">{lede}</p>
<ul class="toc">"""]
    for topic, title, boards in topics:
        out.append(f'  <li><a href="#{esc(topic.name)}">{esc(title)}</a> <span class="muted">· {len(boards)}</span></li>')
    if retired:
        out.append(f'  <li><a href="#retired">Retired</a> <span class="muted">· {len(retired)}</span></li>')
    out.append("</ul>")

    for topic, title, boards in topics:
        links = "".join(f'<span><a href="{esc(topic.name)}/{page}">{label}</a></span>'
                        for page, label in (("summary.html", "Topic summary"), ("sources.html", "Data sources"))
                        if (topic / page).exists())
        out.append(f'<section class="card" id="{esc(topic.name)}">\n<h2>{esc(title)}</h2>\n'
                   f'<div class="meta">{links}</div>\n<ul class="boards">')
        out += [row(data, *b) for b in boards]
        out.append("</ul>\n</section>")
    if retired:
        out.append('<section class="card" id="retired">\n<h2>Retired</h2>\n'
                   '<p class="muted">Kept as records and no longer updated.</p>\n<ul class="boards">')
        out += [row(data, *b) for b in retired]
        out.append("</ul>\n</section>")
    out.append("""<p class="muted">Generated by <code>build_all_summary.py</code> (opendata-research skill) from each
dashboard's <code>dashboard.json</code>.</p>
</main>
</body>
</html>
""")
    out_path = data / "summary.html"
    out_path.write_text("\n".join(out), encoding="utf-8")
    print(f"wrote {out_path}: {total} dashboards in {len(topics)} topics, {len(retired)} retired")
    return out_path


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: build_all_summary.py data")
    build(Path(sys.argv[1]))
