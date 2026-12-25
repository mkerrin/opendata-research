"""Build data/<topic>/sources.html: every data source the topic's dashboards use, one row per dataset, in the same
columns as each dashboard's Sources section (ID, Dataset, Used in, Coverage and provenance, Last updated, Licence).

    python3 -I .claude/skills/opendata-research/build_sources.py data/<topic>

Reads each dashboard-*/index.html Sources table (its <tr id="src-..."> rows, as save-dashboard writes them),
dashboard.json (title), and each dataset folder's source.json. A row belongs to the dataset folder whose
source.json names one of the row's Dataset links (landing page, download or per-year file); a row that matches no
folder is kept under its own ID. Datasets downloaded but used by no dashboard are listed at the end.
A dashboard whose dashboard.json has "retired" is left out, as on summary.html.
Styling comes from build_summary.py, so the page looks like summary.html. Rebuild after changing a Sources section.
"""
import importlib.util
import json
import re
import sys
from collections import Counter
from pathlib import Path

_spec = importlib.util.spec_from_file_location("build_summary", Path(__file__).resolve().with_name("build_summary.py"))
bs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bs)
esc = bs.esc

TABLE_CSS = """
  table.src { width:100%; border-collapse:collapse; font-size:0.8125rem; line-height:1.5; }
  table.src th { text-align:left; font-weight:600; color:var(--muted); padding:6px 8px; border-bottom:1px solid var(--line); }
  table.src td { text-align:left; vertical-align:top; padding:8px; border-bottom:1px solid var(--line); }
  table.src td:first-child { white-space:nowrap; font-family:ui-monospace,SFMono-Regular,Menlo,monospace; }
  table.src td:nth-child(2) { min-width:12rem; }
  table.src td:nth-child(3) { min-width:14rem; }
  table.src td:nth-child(4) { width:34%; }
  table.src td.date { white-space:nowrap; font-variant-numeric:tabular-nums; }
  table.src td.lic { min-width:10rem; }
  table.src tr:target td { background:var(--line); }
  table.src tr { scroll-margin-top:16px; }
  .used { margin:0; padding:0; list-style:none; display:grid; gap:4px; }
  .folder { display:block; color:var(--muted); font-size:0.75rem; margin-top:2px; }
  details { margin-top:6px; } summary { cursor:pointer; color:var(--muted); }
  details ul { margin:4px 0 0; padding-left:18px; } details li { margin-bottom:4px; }
  .tablewrap { overflow-x:auto; }
  .gs-src-sub { display:block; color:var(--muted); }  /* the dashboards' second line in a Sources cell */
  @media (max-width:900px) {
    table.src thead { display:none; } table.src tr { display:block; border-bottom:1px solid var(--line); padding:8px 0; }
    table.src td { display:block; border:0; padding:2px 0; width:auto !important; }
  }
"""


def read_rows(page: str) -> list[dict]:
    """The Sources table rows of one dashboard page."""
    m = re.search(r'<section[^>]*id="sources".*?<tbody>(.*?)</tbody>', page, re.S)
    if not m:
        return []
    out = []
    for rid, row in re.findall(r'<tr id="(src-[^"]*)">(.*?)</tr>', m.group(1), re.S):
        c = [x.strip() for x in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
        if len(c) < 6:
            continue
        out.append(dict(id=rid, label=bs.text(c[0]), dataset=c[1], used=c[2], coverage=c[3], date=bs.text(c[4]),
                        licence=c[5], hrefs=re.findall(r'href="([^"#][^"]*)"', c[1])))
    return out


def load_folders(topic: Path) -> dict[str, tuple[dict, str]]:
    """Each dataset folder's source.json, parsed and raw (the raw text is searched for a row's links)."""
    folders = {}
    for p in sorted(topic.glob("*/source.json")):
        if not p.parent.name.startswith("dashboard-"):
            raw = p.read_text(encoding="utf-8")
            folders[p.parent.name] = (json.loads(raw), raw)
    return folders


def match_key(folders: dict, r: dict) -> str:
    """The dataset folder a Sources row belongs to (its source.json names one of the row's Dataset links), or
    "other:<label>" for a row that matches no folder."""
    key = next((f for f, (_, raw) in folders.items() if any(f'"{h}"' in raw for h in r["hrefs"])), None)
    return key or "other:" + re.sub(r"[^a-z0-9]+", "-", r["label"].lower()).strip("-")


def anchor_for(folders: dict, key: str) -> str:
    """The row id on sources.html: the same src-<source.json id> the dashboards use."""
    if key.startswith("other:"):
        return "src-" + key[6:]
    return "src-" + (folders[key][0].get("id") or key)


def board_sources(topic: Path, board: Path, folders: dict | None = None) -> list[dict]:
    """One dashboard's sources, in its Sources table order: label (ID), title, its row id on the dashboard and on
    sources.html. Used by build_summary.py for each dashboard's Sources list."""
    folders = load_folders(topic) if folders is None else folders
    page = board / "index.html"
    out = []
    for r in read_rows(page.read_text(encoding="utf-8")) if page.exists() else []:
        key = match_key(folders, r)
        sj = {} if key.startswith("other:") else folders[key][0]
        title = sj.get("title") or bs.text(r["dataset"])
        out.append(dict(label=r["label"], title=title, row=r["id"], anchor=anchor_for(folders, key)))
    return out


def common(rows: list[dict], k: str) -> str:
    return Counter(r[k] for r in rows).most_common(1)[0][0]


def main() -> None:
    topic = Path(sys.argv[1]).resolve()
    folders = load_folders(topic)

    groups: dict[str, list[dict]] = {}
    boards = []
    for d in sorted(topic.glob("dashboard-*/")):
        if not (d / "index.html").exists():
            continue
        meta = json.loads((d / "dashboard.json").read_text(encoding="utf-8")) if (d / "dashboard.json").exists() else {}
        if meta.get("retired"):
            print(f"  skipped {d.name}: retired ({meta['retired']})")
            continue
        title = meta.get("title") or d.name
        rows = read_rows((d / "index.html").read_text(encoding="utf-8"))
        boards.append((d.name, len(rows)))
        for r in rows:
            key = match_key(folders, r)
            groups.setdefault(key, []).append(dict(r, board=d.name, title=title))

    order = sorted(groups.items(), key=lambda kv: (-len({r["board"] for r in kv[1]}), common(kv[1], "label").lower()))
    trs = []
    for key, rows in order:
        folder = None if key.startswith("other:") else key
        sj = folders[folder][0] if folder else {}
        anchor = anchor_for(folders, key)
        # Used in: each dashboard, linked to its own Sources row, then the sections that use the data.
        used = []
        for r in sorted(rows, key=lambda r: r["title"].lower()):
            base = f'{r["board"]}/standalone.html'
            secs = re.sub(r'href="#', f'href="{base}#', r["used"]).replace("<br>", ", ")
            used.append(f'<li><a href="{base}#{r["id"]}"><b>{esc(r["title"])}</b></a>: {secs}</li>')
        # Coverage and provenance: the dataset as downloaded, then what each dashboard cut from it.
        cov = ""
        if sj:
            snaps = sj.get("snapshots", [])
            last = snaps[-1] if snaps else {}
            bits = [sj.get("title", "") + "."]
            if sj.get("units"):
                bits.append(f'Units: {sj["units"]}.')
            if last:
                bits.append(f'Latest period {last.get("latest_period", "?")}; downloaded {str(last.get("fetched_at", ""))[:10]}'
                            f' ({len(snaps)} snapshot{"" if len(snaps) == 1 else "s"}).')
            cov = f'<p style="margin:0">{esc(" ".join(bits))}<span class="folder">Folder <code>{esc(folder)}/</code></span></p>'
        texts: dict[str, list[str]] = {}
        for r in rows:
            texts.setdefault(r["coverage"], []).append(r["title"])
        if len(texts) == 1:
            per = next(iter(texts))
            cov += (f'<details><summary>As used on the dashboard{"" if len(rows) == 1 else "s"}</summary>'
                    f'<p style="margin:4px 0 0">{per}</p></details>') if sj else per
        else:
            items = "".join(f'<li><b>{esc(", ".join(sorted(set(t))))}</b>: {c}</li>' for c, t in texts.items())
            cov += f'<details><summary>As used on each dashboard ({len(rows)})</summary><ul>{items}</ul></details>'
        date = (sj.get("snapshots") or [{}])[-1].get("upstream_updated") or max(r["date"] for r in rows)
        trs.append(f'<tr id="{esc(anchor)}"><td><a href="#{esc(anchor)}">{esc(common(rows, "label"))}</a></td>'
                   f'<td>{common(rows, "dataset")}</td><td><ul class="used">{"".join(used)}</ul></td><td>{cov}</td>'
                   f'<td class="date">{esc(date)}</td><td class="lic">{common(rows, "licence")}</td></tr>')

    unused = [f for f in folders if f not in groups]
    unused_html = ""
    if unused:
        li = "".join(f'<li><a href="{esc(folders[f][0].get("landing_page", ""))}">{esc(folders[f][0].get("title", f))}</a>'
                     f' <span class="muted">· <code>{esc(f)}/</code></span></li>' for f in unused)
        unused_html = (f'<section class="card" id="unused"><h2>Downloaded but not used in a dashboard ({len(unused)})</h2>'
                       f'<ul>{li}</ul></section>')

    title = bs.topic_title(topic)
    nrows = sum(n for _, n in boards)
    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}: data sources</title>
<style>{bs.STYLE}{TABLE_CSS}</style>
</head>
<body>
<main>
<h1>{esc(title)}: data sources</h1>
<p class="lede">Every data source the {len(boards)} dashboards use: {len(groups)} sources, one row per dataset, in the same
columns as each dashboard's Sources section. <b>Used in</b> links to each dashboard's own Sources row and to the
sections that use the data; <b>Coverage and provenance</b> gives the dataset as downloaded and, opened, what each
dashboard cut from it.</p>
<section class="card" id="sources">
<div class="tablewrap">
<table class="src">
<thead><tr><th scope="col">ID</th><th scope="col">Dataset</th><th scope="col">Used in</th><th scope="col">Coverage and provenance</th><th scope="col">Last updated</th><th scope="col">Licence</th></tr></thead>
<tbody>
{chr(10).join(trs)}
</tbody>
</table>
</div>
</section>
{unused_html}
<p class="muted">Built by <code>build_sources.py</code> from each dashboard's Sources section ({nrows} rows across
{len(boards)} dashboards) and each dataset's <code>source.json</code>. See also <a href="summary.html">the dashboards at a glance</a>.</p>
</main>
</body>
</html>
"""
    (topic / "sources.html").write_text(page, encoding="utf-8")
    print(f"wrote {topic / 'sources.html'}: {len(groups)} sources from {nrows} rows in {len(boards)} dashboards; {len(unused)} unused")


if __name__ == "__main__":
    main()
