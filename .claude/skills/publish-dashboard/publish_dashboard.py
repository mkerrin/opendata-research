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
   "published" block written into the copied dashboard.json.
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
import filecmp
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
        # Republishing an unchanged page keeps the earlier published_at, so it makes no new commit.
        prev = {}
        if (dest / "dashboard.json").exists():
            old = json.loads((dest / "dashboard.json").read_text(encoding="utf-8"))
            same = all((dest / f.relative_to(board)).exists() and filecmp.cmp(f, dest / f.relative_to(board), shallow=False)
                       for f in files)
            if same and {k: v for k, v in old.items() if k != "published"} == {k: v for k, v in meta.items() if k != "published"}:
                prev = old.get("published") or {}
        if dest.exists():
            shutil.rmtree(dest)
        dest.mkdir(parents=True)
        for f in files:
            target = dest / f.relative_to(board)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, target)
        record = {"url": url, "site": "GitHub Pages", "repo": repo_name, "branch": BRANCH, "path": rel,
                  "published_at": prev.get("published_at") or today, "page_version": version}
        public_meta = dict(meta, published=record)
        (dest / "dashboard.json").write_text(json.dumps(public_meta, indent=2, ensure_ascii=False) + "\n",
                                             encoding="utf-8")
        git("add", "--all", rel, cwd=wt)
        changed = git("diff", "--cached", "--stat", cwd=wt)

        print(f"dashboard:  {topic}/{board.name} (page version {version}, licence: {sharing})")
        print(f"files:      {', '.join(str(f.relative_to(board)) for f in files)} + dashboard.json")
        print(f"target:     {BRANCH}:{rel}")
        print(f"address:    {url}")
        print(changed or "no changes: the public branch already has this exact copy")
        if args.dry_run:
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
