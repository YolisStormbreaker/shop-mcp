"""Minimal Chrome DevTools client for the shop-chrome instance on 127.0.0.1:9222.

One reusable tab per site (matched by domain), so the browser does not pile up tabs.
"""
import fcntl
import itertools
import json
import subprocess
import time
import urllib.parse
import urllib.request
from pathlib import Path

from websockets.sync.client import connect

import pace
from shoplog import log

CDP = "http://127.0.0.1:9222"
_ids = itertools.count(1)
# what a loaded page shows, for pace.check_page: a block page is recognised by its address, title or short text
PROBE_JS = ("({url: location.href, title: document.title, text: (document.body ? document.body.innerText : '').slice(0, 400), "
            "size: (document.body ? document.body.innerText.length : 0), slider: !!document.querySelector('.baxia-dialog-content')})")
LOCKS = Path(__file__).parent / "cache"
LOCK_WAIT = 300  # s; a first full ozon_orders pass holds the tab ~3 min


def _http(path: str, method: str = "GET", timeout: float = 10):
    req = urllib.request.Request(CDP + path, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def _lock_site(domain: str):
    """Hold the site's tab for one call.  Two calls in one tab break each other: one navigates
    away while the other reads the page (2026-09-30).  The stdio servers of several sessions,
    the HTTP server and watch.py are separate processes, hence a file lock."""
    LOCKS.mkdir(exist_ok=True)
    f = open(LOCKS / f"tab-{domain}.lock", "w")
    deadline = time.time() + LOCK_WAIT
    while True:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return f
        except BlockingIOError:
            if time.time() > deadline:
                f.close()
                raise RuntimeError(f"вкладка {domain} занята другим вызовом дольше {LOCK_WAIT} с")
            time.sleep(0.2)


class Tab:
    def __init__(self, ws_url: str, lock=None):
        self.lock = lock
        try:
            self.ws = connect(ws_url, max_size=64 * 1024 * 1024, open_timeout=10)
        except Exception:
            self.close()
            raise

    def close(self):
        if getattr(self, "ws", None):
            self.ws.close()
            self.ws = None
        if self.lock:
            self.lock.close()           # releases the flock
            self.lock = None

    __del__ = close                     # a tab dropped by an exception still frees the site

    def call(self, method: str, timeout: float = 60, **params):
        mid = next(_ids)
        self.ws.send(json.dumps({"id": mid, "method": method, "params": params}))
        deadline = time.time() + timeout
        while True:
            msg = json.loads(self.ws.recv(timeout=max(0.1, deadline - time.time())))
            if msg.get("id") == mid:
                if "error" in msg:
                    raise RuntimeError(f"{method}: {msg['error']}")
                return msg.get("result", {})

    def js(self, expr: str, timeout: float = 60):
        """Evaluate JS (may return a Promise) and return the JSON value.

        A tab that starts navigating as the script is sent answers "Inspected target navigated or closed"
        (2026-11-28 dns_item, and a risk in every module's first js() after tab_for). The new document takes
        the call a moment later, so it is tried once more; a real error is raised as it comes."""
        try:
            return self._js(expr, timeout)
        except RuntimeError as e:
            if "navigated or closed" not in str(e):
                raise
            time.sleep(0.5)
            return self._js(expr, timeout)

    def _js(self, expr: str, timeout: float = 60):
        r = self.call("Runtime.evaluate", timeout=timeout, expression=expr,
                      awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in r:
            d = r["exceptionDetails"]
            raise RuntimeError(d.get("exception", {}).get("description") or d.get("text"))
        return r["result"].get("value")

    def visible(self) -> bool:
        """Only the active tab of a shown window takes clicks; in a background tab or a hidden Chrome they do nothing."""
        return self.js("document.visibilityState") == "visible"

    def heal(self, timeout: float = 30):
        """Reload the page if a debugging probe is left in it.  Such a probe records requests
        into window.__req and rejects POSTs, so a review is not sent while its form is studied.
        On 2026-10-02 one stayed in the Ozon tab and every POST failed with «blocked by probe».
        Not a check for native fetch(): AliExpress and Avito wrap fetch() themselves."""
        try:
            if not self.js("'__req' in window || String(window.fetch).includes('blocked by probe')", timeout=5):
                return
        except Exception:
            return                      # blank or mid-navigation page: nothing to heal
        url = self.js("location.href", timeout=5)
        log.warning("debugging probe left in %s, reloading the tab", url)
        site = pace.site_of(url)
        if site:
            pace.acquire(site, "page")
        self.call("Page.reload")
        deadline = time.time() + timeout
        time.sleep(1.5)
        while time.time() < deadline:
            try:
                if self.js("document.readyState", timeout=5) == "complete":
                    break
            except Exception:
                pass
            time.sleep(0.7)
        if site:
            pace.check_page(site, self._probe())

    def click(self, selector: str) -> bool:
        """Real mouse click (isTrusted) on the element; some sites ignore el.click().

        False if the element is missing or the tab is not on screen (see visible)."""
        if not self.visible():
            return False
        pos = self.js(f"""(() => {{
          const e = document.querySelector({json.dumps(selector)});
          if (!e) return null;
          e.scrollIntoView({{block: 'center'}});
          const b = e.getBoundingClientRect();
          return [b.x + b.width / 2, b.y + b.height / 2];
        }})()""")
        if not pos:
            return False
        time.sleep(0.4)
        for typ in ("mouseMoved", "mousePressed", "mouseReleased"):
            self.call("Input.dispatchMouseEvent", type=typ, x=pos[0], y=pos[1], button="left", clickCount=1)
        return True

    def goto(self, url: str, site: str, wait_js: str | None = None, timeout: float = 30):
        """Load url once the site's budget gives a slot (pace); a block page there stops the site and raises pace.Refused."""
        pace.check_site(url, site)
        pace.acquire(site, "page")
        self.call("Page.navigate", url=url)
        self._settle(wait_js, timeout)
        pace.check_page(site, self._probe())

    def _probe(self):
        try:
            return self.js(PROBE_JS, timeout=5)
        except Exception:
            return None

    def _settle(self, wait_js, timeout):
        deadline = time.time() + timeout
        time.sleep(1.5)
        while time.time() < deadline:
            try:
                ready = self.js("document.readyState", timeout=5)
                # !!: a DOM node can't be returned by value on React pages ("Object reference chain is too long")
                if ready in ("interactive", "complete") and (not wait_js or self.js(f"!!({wait_js})", timeout=5)):
                    return
            except Exception:
                pass  # page is swapping documents mid-navigation
            time.sleep(0.7)
        # fall through: caller extracts whatever is there and reports emptiness


def resolve_short(value, site: str, short_re, parse, error: str, open_tab):
    """Parse a site id/link; a short link is followed once in the logged-in tab (goto takes the pace slot)
    before parsing the final address. Non-short values never open a tab; an unresolved link raises ValueError."""
    s = str(value).strip()
    if not short_re.match(s):
        return parse(s)
    tab = open_tab()
    try:
        tab.goto(s, site, wait_js="document.readyState === 'complete'")
        final = str(tab.js("location.href") or "").strip()
    finally:
        tab.close()
    if not final or short_re.match(final):
        raise ValueError(error.format(url=s))
    return parse(final)


def tab_for(domain: str) -> Tab:
    """The site's tab, held for this caller until tab.close()."""
    lock = _lock_site(domain)
    try:
        tab = _find_tab(domain, lock)
    except BaseException:
        lock.close()
        raise
    try:
        tab.heal()
    except BaseException:
        tab.close()
        raise
    return tab


def site_tab(domain: str, home: str, site: str, ready: str | None = None) -> Tab:
    """tab_for(domain), sent to the home page when it shows another site (fetch() needs the site's origin
    and cookies) or, with ready, when that JS condition is false."""
    tab = tab_for(domain)
    if not tab.js(f"location.hostname.endsWith({json.dumps(domain)})" + (f" && !!({ready})" if ready else "")):
        tab.goto(home, site, wait_js=ready or "document.readyState === 'complete'")
    return tab


def page_json(tab: Tab, method: str, path: str, body, home: str, site: str):
    """JSON from fetch() inside the page, with its cookies, or None.  A non-JSON answer is usually the anti-bot's
    403 page: a real load of the home page renews its cookies, then one more try."""
    opts = {"method": method, "credentials": "include"}
    if body is not None:
        opts["headers"] = {"Content-Type": "application/json"}
        opts["body"] = json.dumps(body)
    for retried in (False, True):
        pace.acquire(site, "api")
        r = tab.js(f"fetch({json.dumps(path)}, {json.dumps(opts)}).then(async r => ({{s: r.status, b: await r.text()}}))")
        try:
            return json.loads(r["b"])
        except ValueError:
            log.warning("%s %s %s: %s non-JSON%s", site, method, path, r["s"], " again after reload" if retried else "")
        if not retried:
            tab.goto(home, site, wait_js="document.readyState === 'complete'")
    pace.blocked(site, "check", f"ответ {r['s']} не JSON и после перезагрузки (вероятно, проверка на бота)")
    return None


CHROME_APP = Path("/Applications/Google Chrome.app")
AGENT = Path.home() / "Library/LaunchAgents/local.shop-chrome.plist"


def _up() -> bool:
    try:
        _http("/json/version", timeout=2)
        return True
    except OSError:
        return False


def _start_chrome():
    """Port 9222 is down: the shop Chrome is closed (it starts only on demand, launchd neither opens it at login
    nor reopens it after quit), crashed, or this Mac never had it set up.  Start it the way the user would
    (shop-chrome start, or setup on first use), or say exactly what is missing.  The MCP servers of several
    sessions, the HTTP server and watch.py are separate processes: the file lock lets one of them start it."""
    if not CHROME_APP.exists():
        raise RuntimeError("Google Chrome не установлен (нет /Applications/Google Chrome.app): установите его, "
                           f"затем {Path(__file__).parent}/shop-chrome setup")
    LOCKS.mkdir(exist_ok=True)
    with open(LOCKS / "chrome-start.lock", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        if _up():
            return                  # another process started it while this one waited for the lock
        cmd = "start" if AGENT.exists() else "setup"    # setup: first use on this Mac, installs the LaunchAgent
        try:
            r = subprocess.run([str(Path(__file__).parent / "shop-chrome"), cmd], capture_output=True, text=True, timeout=90)
        except (OSError, subprocess.SubprocessError) as e:
            raise RuntimeError(f"shop-chrome {cmd} не запустился: {e}") from e
        log.warning("Chrome on 9222 was down: shop-chrome %s -> %s %s", cmd, r.returncode, (r.stdout + r.stderr)[-300:])
        if r.returncode:
            raise RuntimeError(f"shop-chrome {cmd} не удался: {(r.stderr or r.stdout).strip()[-300:]}")
        for _ in range(30):
            if _up():
                time.sleep(2)       # let it restore its tabs
                return
            time.sleep(1)
    raise RuntimeError("Chrome магазинов не поднялся на 127.0.0.1:9222 за 30 с: выполни "
                       f"{Path(__file__).parent}/shop-chrome status")


def _find_tab(domain: str, lock) -> Tab:
    try:
        tabs = _http("/json/list")
    except OSError:
        _start_chrome()
        tabs = _http("/json/list")
    pages = [t for t in tabs if t.get("type") == "page"]
    domain = domain.removeprefix("www.")
    for t in pages:
        h = (urllib.parse.urlparse(t.get("url", "")).hostname or "").lower()
        if h == domain or h.endswith("." + domain):
            return Tab(t["webSocketDebuggerUrl"], lock)
    blank = [t for t in pages if t.get("url", "").startswith(("about:blank", "chrome://newtab"))]
    t = blank[0] if blank else _http("/json/new?about:blank", method="PUT")
    return Tab(t["webSocketDebuggerUrl"], lock)
