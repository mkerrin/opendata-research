"""Snapshots of each dashboard's first chart, for a topic's summary.html (build_summary.py) and its page on the web
(publish_dashboard.py).

The chart is the first [data-source] element that is not a table or a single figure ([data-field]) inside a <section>
of the dashboard's standalone.html, taken as the page opens (its default choices), with the legend or scale drawn above
it and without the card's text, buttons and tiles. Each is taken twice, in the light and dark colours, as WebP.

It drives an installed Chrome or Chromium over its debugging pipe (standard library only), with the network cut off:
standalone.html needs none. Set CHROME to the browser's path if it isn't found. The images are embedded in summary.html,
not saved in the dashboard folders, so a snapshot never makes a dashboard look changed. Each carries a key (a hash of
standalone.html and SETTINGS), so a rebuild only retakes the charts of dashboards that changed.
"""

import base64
import hashlib
import json
import os
import re
import select
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

WIDTH = 1160       # CSS pixels the page is laid out at; more for a chart that would scroll sideways at this width
SCALE = 1.5        # image pixels per CSS pixel
QUALITY = 85
SETTINGS = f"v1 {WIDTH} {SCALE} {QUALITY}"  # part of the key: raise v1 when the way a snapshot is taken changes
BROWSERS = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser")

# Is the first chart drawn? Drawn means it has an svg, canvas or other content and has lost its loading class.
READY = """(() => {
  const c = document.querySelector('section [data-source]:not(table):not([data-field])');
  return !!c && c.childElementCount > 0 && !c.classList.contains('dash-skeleton');
})()"""

# How far the chart is wider than the room it has (0 when it fits), and its markup, to see when it stops changing.
OVERFLOW = """(() => {
  const c = document.querySelector('section [data-source]:not(table):not([data-field])');
  return Math.max(0, ...[c, ...c.querySelectorAll('div')].map(e => e.scrollWidth - e.clientWidth));
})()"""
MARKUP = "document.querySelector('section [data-source]:not(table):not([data-field])').outerHTML"

# Leave only the chart and its legend showing, and return the box to photograph.
ISOLATE = """(() => {
  const c = document.querySelector('section [data-source]:not(table):not([data-field])'), sec = c.closest('section');
  const keep = [c];
  for (let e = c.previousElementSibling; e && /legend|scale|chart-tools/.test(e.className); e = e.previousElementSibling)
    if (/chart-tools/.test(e.className)) e.style.display = 'none';  // a row of buttons between the legend and the chart
    else keep.unshift(e);
  const bg = getComputedStyle(sec).backgroundColor;
  document.documentElement.style.background = document.body.style.background = bg;
  for (const e of document.querySelectorAll('body *'))
    if (!keep.some(k => k === e || k.contains(e) || e.contains(k))) e.style.visibility = 'hidden';
  const boxes = keep.map(k => k.getBoundingClientRect()).filter(b => b.width && b.height);
  const x = Math.min(...boxes.map(b => b.left)), y = Math.min(...boxes.map(b => b.top));
  const h = sec.querySelector('h2');
  return {x: x + scrollX, y: y + scrollY, width: Math.max(...boxes.map(b => b.right)) - x,
          height: Math.max(...boxes.map(b => b.bottom)) - y, section: sec.id,
          heading: h ? h.textContent.replace(/\\s+/g, ' ').replace(/\\s*#$/, '').trim() : sec.id};
})()"""


class Browser:
    """Headless Chrome, spoken to over --remote-debugging-pipe (JSON messages ending in a zero byte)."""

    def __init__(self, exe: str):
        self.profile = tempfile.mkdtemp(prefix="chart-previews-")
        cmd_r, self.w = os.pipe()
        self.r, out_w = os.pipe()

        def fds():
            # Chrome reads commands on fd 3 and writes replies on fd 4; copy both clear of 3 and 4 first.
            a, b = os.dup(cmd_r), os.dup(out_w)
            while a in (3, 4):
                a = os.dup(a)
            while b in (3, 4):
                b = os.dup(b)
            os.dup2(a, 3)
            os.dup2(b, 4)

        self.proc = subprocess.Popen(
            [exe, "--headless=new", "--remote-debugging-pipe", f"--user-data-dir={self.profile}", "--no-first-run",
             "--no-default-browser-check", "--disable-gpu", "--hide-scrollbars", "--disable-background-networking",
             "--host-resolver-rules=MAP * ~NOTFOUND", "about:blank"],
            preexec_fn=fds, close_fds=False, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL)
        os.close(cmd_r)
        os.close(out_w)
        self.buf, self.n = b"", 0

    def call(self, method: str, params: dict | None = None, session: str | None = None, timeout: float = 30) -> dict:
        self.n += 1
        msg = {"id": self.n, "method": method, "params": params or {}}
        if session:
            msg["sessionId"] = session
        os.write(self.w, json.dumps(msg).encode() + b"\0")
        end = time.monotonic() + timeout
        while True:
            while b"\0" in self.buf:
                raw, self.buf = self.buf.split(b"\0", 1)
                reply = json.loads(raw)
                if reply.get("id") == self.n:
                    if "error" in reply:
                        raise RuntimeError(f"{method}: {reply['error'].get('message')}")
                    return reply["result"]
            if not select.select([self.r], [], [], max(0, end - time.monotonic()))[0]:
                raise RuntimeError(f"{method}: no reply in {timeout:.0f} s")
            chunk = os.read(self.r, 1 << 16)
            if not chunk:
                raise RuntimeError("the browser closed")
            self.buf += chunk

    def evaluate(self, js: str, session: str):
        res = self.call("Runtime.evaluate", {"expression": js, "returnByValue": True, "awaitPromise": True}, session)
        if "exceptionDetails" in res:
            raise RuntimeError(res["exceptionDetails"].get("exception", {}).get("description", "script error"))
        return res["result"].get("value")

    def resize(self, width: int, session: str) -> None:
        self.call("Emulation.setDeviceMetricsOverride",
                  {"width": width, "height": 1200, "deviceScaleFactor": SCALE, "mobile": False}, session)

    def settle(self, session: str) -> None:
        """Wait until the chart's markup has been the same for 0.3 s (redraws and transitions done), 5 s at most."""
        last, same, end = None, 0, time.monotonic() + 5
        while same < 3 and time.monotonic() < end:
            time.sleep(0.1)
            now = self.evaluate(MARKUP, session)
            last, same = now, same + 1 if now == last else 0

    def shoot(self, page: Path, scheme: str) -> dict:
        """{image (base64 WebP), width, height, section, heading} of the page's first chart."""
        target = self.call("Target.createTarget", {"url": "about:blank"})["targetId"]
        try:
            s = self.call("Target.attachToTarget", {"targetId": target, "flatten": True})["sessionId"]
            self.resize(WIDTH, s)
            self.call("Emulation.setEmulatedMedia", {"features": [
                {"name": "prefers-color-scheme", "value": scheme},
                {"name": "prefers-reduced-motion", "value": "reduce"}]}, s)
            self.call("Page.navigate", {"url": page.as_uri()}, s)
            end = time.monotonic() + 20
            while not self.evaluate(READY, s):
                if time.monotonic() > end:
                    raise RuntimeError("its first chart was not drawn within 20 s")
                time.sleep(0.1)
            self.settle(s)
            over = self.evaluate(OVERFLOW, s)
            if over > 1:
                self.resize(WIDTH + min(over, 600) + 20, s)
                self.settle(s)
            box = self.evaluate(ISOLATE, s)
            pad = 8
            clip = {"x": max(0, box["x"] - pad), "y": max(0, box["y"] - pad),
                    "width": box["width"] + 2 * pad, "height": box["height"] + 2 * pad, "scale": 1}
            shot = self.call("Page.captureScreenshot", {"format": "webp", "quality": QUALITY, "clip": clip,
                                                        "captureBeyondViewport": True}, s)
            return {"image": shot["data"], "width": round(clip["width"]), "height": round(clip["height"]),
                    "section": box["section"], "heading": box["heading"]}
        finally:
            self.call("Target.closeTarget", {"targetId": target})

    def close(self) -> None:
        try:
            self.call("Browser.close", timeout=5)
        except (RuntimeError, OSError):
            pass
        try:
            self.proc.wait(5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
        os.close(self.w)
        os.close(self.r)
        shutil.rmtree(self.profile, ignore_errors=True)


def previous(summary: Path) -> dict:
    """{dashboard folder: snapshot} embedded in the summary.html built last time."""
    if not summary.exists():
        return {}
    found = re.findall(r'<script type="application/json" class="preview-info">(.*?)</script>',
                       summary.read_text(encoding="utf-8"), re.S)
    images = dict(re.findall(r'data-preview="([^"]+)" (?:src|srcset)="data:image/webp;base64,([^"]+)"',
                             summary.read_text(encoding="utf-8")))
    out = {}
    for raw in found:
        info = json.loads(raw)
        light, dark = images.get(info["dir"] + ":light"), images.get(info["dir"] + ":dark")
        if light and dark:
            out[info["dir"]] = info | {"light": light, "dark": dark}
    return out


def previews(topic: Path, dirs: list[str], summary: Path, clean=lambda page: page) -> dict:
    """{dashboard folder: {dir, key, section, heading, width, height, light, dark}}, retaking only what changed.
    A dashboard whose chart can't be taken is left out, with the reason printed. clean(bytes) drops the parts of a page
    that don't affect its chart from the key (publish_dashboard.py: the breadcrumb bar and links script)."""
    old, out, browser = previous(summary), {}, None
    exe = os.environ.get("CHROME") or next((p for p in map(shutil.which, BROWSERS) if p), None)
    try:
        for d in dirs:
            page = topic / d / "standalone.html"
            if not page.exists():
                print(f"  {d}: no chart snapshot (no standalone.html)")
                continue
            key = hashlib.sha256(SETTINGS.encode() + clean(page.read_bytes())).hexdigest()[:16]
            if old.get(d, {}).get("key") == key:
                out[d] = old[d]
                continue
            if not exe:
                print(f"  {d}: no chart snapshot (no Chrome or Chromium found: set CHROME to its path)")
                continue
            try:
                browser = browser or Browser(exe)
                light, dark = browser.shoot(page, "light"), browser.shoot(page, "dark")
            except (RuntimeError, OSError) as e:
                print(f"  {d}: no chart snapshot ({e})")
                continue
            out[d] = {"dir": d, "key": key, "light": light.pop("image"), "dark": dark["image"], **light}
            kb = (len(out[d]["light"]) + len(out[d]["dark"])) // 1024
            print(f"  {d}: took a snapshot of #{light['section']} ({light['width']}x{light['height']}, {kb} KB)")
    finally:
        if browser:
            browser.close()
    return out


def figure(p: dict, esc) -> str:
    """The snapshot as HTML: a picture (light and dark) linking to its section of the dashboard, and a caption."""
    d, uri = p["dir"], "data:image/webp;base64,"
    info = json.dumps({k: v for k, v in p.items() if k not in ("light", "dark")}).replace("<", "\\u003c")
    href = f'{esc(d)}/standalone.html#{esc(p["section"])}'
    return (f'<figure class="preview"><a href="{href}"><picture>'
            f'<source media="(prefers-color-scheme: dark)" data-preview="{esc(d)}:dark" srcset="{uri}{p["dark"]}">'
            f'<img data-preview="{esc(d)}:light" src="{uri}{p["light"]}" width="{p["width"]}" height="{p["height"]}" '
            f'alt="Snapshot of the dashboard\'s first chart: {esc(p["heading"])}"></picture></a>'
            f'<figcaption>{esc(p["heading"])}: the first chart, as the dashboard opens</figcaption>'
            f'<script type="application/json" class="preview-info">{info}</script></figure>')
