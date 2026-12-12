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
   A reference outside the dashboard folder is refused. Today's standalone pages inline everything, so this is
   normally just standalone.html; dashboard.json is copied alongside as the page's provenance record.
4. Fetches origin/public and checks it out into a temporary git worktree (the user's checkout never changes
   branch). Copies the files to dashboards/<topic>/<dashboard>/, replacing an earlier copy there, with a
   "published" block written into the copied dashboard.json (plus the topic title and the page's sections, for
   the index pages). The published standalone.html gets a breadcrumb bar at the top
   (<site> › <topic> › <dashboard>) linking back to the topic page and the home page; the local file is unchanged.
   Then it regenerates the site's index pages from every dashboard.json on the branch, in the same format and
   styles as the opendata-research skill's summary.html (build_summary.py supplies the CSS):
     dashboards/<topic>/index.html  every published dashboard of each topic as a card: title, summary, page
                                    version, date published, section links and sharing, with a breadcrumb
                                    back to the home page
     index.html                     the home page: each topic as a card (linked to its topic page) listing its
                                    dashboards with their summaries
5. Commits ("Publish <topic>/<dashboard> v<N>") and pushes to origin public, moves the local public branch to the
   new commit, and removes the temporary worktree. Nothing to commit (same files as last time) is reported, not an
   error.
6. Records the publication in the local dashboard.json under "published":
     {"url": ..., "site": "GitHub Pages", "repo": "<owner>/<repo>", "branch": "public",
      "path": "dashboards/<topic>/<dashboard>/", "published_at": "YYYY-MM-DD", "page_version": N, "commit": "<sha>"}
   and prints the URL. GitHub Pages usually serves the new page within a minute or two.

--dry-run does steps 1-4, prints the files, target path, URL and the diff against the public branch, then removes
the worktree: no commit, no push, no change to dashboard.json.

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
SITE_TITLE = "opendata research"  # the home page heading and the first breadcrumb
CRUMBS_CLASS = "pub-crumbs"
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


def with_breadcrumbs(page: str, site: str, topic: str, title: str) -> str:
    """The published copy of standalone.html: a breadcrumb bar first inside #dash-root (or <body>)."""
    e = html.escape
    sep = '<span aria-hidden="true">›</span>'
    nav = (f'<style>.{CRUMBS_CLASS}{{display:flex;flex-wrap:wrap;gap:4px 8px;align-items:baseline;margin:0 0 16px;'
           f'font:0.8125rem/1.4 var(--font-anthropic-sans,system-ui,sans-serif);color:var(--color-fg-muted,#6b6a66)}}'
           f'.{CRUMBS_CLASS} a{{color:inherit;text-decoration:underline;text-underline-offset:2px}}'
           f'.{CRUMBS_CLASS} a:hover{{color:var(--color-fg,inherit)}}'
           f'.{CRUMBS_CLASS} [aria-current]{{color:var(--color-fg,inherit)}}</style>\n'
           f'<nav class="{CRUMBS_CLASS}" aria-label="Breadcrumb"><a href="../../../">{e(site)}</a> {sep} '
           f'<a href="../">{e(topic)}</a> {sep} <span aria-current="page">{e(title)}</span></nav>\n')
    for anchor in ('<div id="dash-root">', "<body>"):
        if anchor in page:
            return page.replace(anchor, anchor + "\n" + nav, 1)
    die("standalone.html has neither <div id=\"dash-root\"> nor <body>: cannot add the breadcrumb bar")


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

INDEX_STYLE = summary.STYLE + """
  .crumbs { display:flex; flex-wrap:wrap; gap:4px 8px; color:var(--muted); font-size:13px; margin:0 0 18px; }
  .crumbs a { color:inherit; }
  ul.boards { margin:12px 0 0; padding:0; list-style:none; display:grid; gap:12px; }
  ul.boards p { margin:2px 0 0; color:var(--muted); font-size:14px; }
"""


def render_page(title: str, body: list[str]) -> str:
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
<main>""", *body, """<p class="muted">Generated by <code>publish_dashboard.py</code> (publish-dashboard skill) from each published
dashboard's <code>dashboard.json</code>. Each dashboard lists its data sources in its own Sources card.</p>
</main>
</body>
</html>
"""])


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


def topic_index(topic: str, boards: list[dict]) -> str:
    """dashboards/<topic>/index.html: one card per published dashboard, as summary.html lays out a topic."""
    title = title_of(topic, boards)
    out = [f'<nav class="crumbs" aria-label="Breadcrumb"><a href="../../">{esc(SITE_TITLE)}</a>'
           f' <span aria-hidden="true">›</span> <span aria-current="page">{esc(title)}</span></nav>',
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
        if m.get("summary"):
            out.append(f'<p>{esc(m["summary"])}</p>')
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
    out = [f"<h1>{esc(SITE_TITLE)}</h1>",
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
        (wt / SITE_DIR / topic / "index.html").write_text(topic_index(topic, boards), encoding="utf-8")
        written.append(f"{SITE_DIR}/{topic}/index.html")
    (wt / "index.html").write_text(home_index(topics, repo_name), encoding="utf-8")
    written.append("index.html")
    return written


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
        if not ref:
            continue
        target = (board / ref).resolve()
        if board.resolve() not in target.parents:
            die(f"standalone.html references {ref!r}, outside the dashboard folder: it would not work once published")
        if not target.is_file():
            die(f"standalone.html references {ref!r}, which does not exist in {board}")
        if target not in files:
            files.append(target)
    return files


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dashboard", help="data/<topic>/dashboard-<name>")
    ap.add_argument("--dry-run", action="store_true", help="show what would be published; no commit, no push")
    ap.add_argument("--show", action="store_true", help="with --dry-run: print the index pages and the breadcrumb bar")
    ap.add_argument("--licence-override", action="store_true",
                    help="publish a personal-use-only page (only with the rights holder's permission)")
    ap.add_argument("--base-url", help="site address instead of https://<owner>.github.io/<repo>/")
    args = ap.parse_args()

    board = Path(args.dashboard).resolve()
    meta_path = board / "dashboard.json"
    if not board.name.startswith("dashboard-") or not meta_path.exists():
        die(f"{board} is not a dashboard folder (dashboard-*/ with a dashboard.json)")
    if not (board / "standalone.html").exists():
        die(f"no standalone.html in {board}: build it first with build_standalone.py")
    topic = board.parent.name
    meta = json.loads(meta_path.read_text(encoding="utf-8"))

    check_fresh(board, meta)
    sharing = check_licence(meta, args.licence_override)
    files = needed_files(board)

    repo = Path(git("rev-parse", "--show-toplevel", cwd=board))
    remote_url = git("remote", "get-url", REMOTE, cwd=repo)
    if args.base_url:
        repo_name, base = remote_url, args.base_url
    else:
        repo_name, base = pages_base(remote_url)
    base = base.rstrip("/") + "/"
    rel = f"{SITE_DIR}/{topic}/{board.name}/"
    url = f"{base}{rel}standalone.html"
    today = datetime.date.today().isoformat()
    version = meta.get("page_version")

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
        dest = wt / rel
        t_title = topic_title(board.parent)
        # The published copy of each file: standalone.html with the breadcrumb bar, the rest as they are.
        copies = {}
        for f in files:
            name = f.relative_to(board)
            copies[name] = (with_breadcrumbs(f.read_text(encoding="utf-8"), SITE_TITLE, t_title, meta.get("title") or board.name)
                            .encode("utf-8") if str(name) == "standalone.html" else f.read_bytes())
        # Republishing an unchanged page keeps the earlier published_at, so it makes no new commit.
        prev = {}
        if (dest / "dashboard.json").exists():
            old = json.loads((dest / "dashboard.json").read_text(encoding="utf-8"))
            same = all((dest / n).exists() and (dest / n).read_bytes() == data for n, data in copies.items())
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
        indexes = write_indexes(wt, repo_name)
        git("add", "--all", rel, *indexes, cwd=wt)
        changed = git("diff", "--cached", "--stat", cwd=wt)

        print(f"dashboard:  {topic}/{board.name} (page version {version}, licence: {sharing})")
        print(f"files:      {', '.join(str(f.relative_to(board)) for f in files)} (with breadcrumbs) + dashboard.json")
        print(f"indexes:    {', '.join(indexes)}")
        topic_url = f"{base}{SITE_DIR}/{topic}/"
        print(f"topic page: {topic_url}")
        print(f"target:     {BRANCH}:{rel}")
        print(f"address:    {url}")
        print(changed or "no changes: the public branch already has this exact copy")
        if args.dry_run:
            if args.show:
                for p in [*indexes]:
                    print(f"\n----- {p} -----\n" + (wt / p).read_text(encoding="utf-8"))
                page = (dest / "standalone.html").read_text(encoding="utf-8")
                i = page.find(f'<nav class="{CRUMBS_CLASS}"')
                print("----- breadcrumb bar -----\n" + page[i:page.find("</nav>", i) + 6])
            print("dry run: nothing committed or pushed, dashboard.json unchanged")
            return

        if changed:
            git("commit", "--quiet", "-m", f"Publish {topic}/{board.name} v{version}", cwd=wt)
        sha = git("rev-parse", "HEAD", cwd=wt)
        if sha != remote_sha:
            git("push", "--quiet", REMOTE, f"HEAD:refs/heads/{BRANCH}", cwd=wt)
            print(f"pushed {sha[:12]} to {REMOTE}/{BRANCH}")
        # Keep the local public branch in step (it is not checked out anywhere we touch).
        git("update-ref", f"refs/heads/{BRANCH}", sha, cwd=repo)
    finally:
        git("worktree", "remove", "--force", str(wt), cwd=repo)
        shutil.rmtree(tmp, ignore_errors=True)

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
