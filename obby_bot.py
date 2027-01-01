"""PlayGama Bot — Obby: Barry's Prison Break (WASD human-like play)."""
from __future__ import annotations

import json
import os
import random
import re
import threading
import time
import traceback
from dataclasses import dataclass, field
from typing import Callable, Iterable, Optional

from playwright.sync_api import sync_playwright, Browser, Page, Frame

GAME_URL = "https://playgama.com/sandbox/game/vxzaqpo5jzvyhh"
ERROR_LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                         "obby_errors.log")

VIEWPORTS = [
    (1366, 768), (1920, 1080), (1536, 864), (1440, 900),
    (1280, 720), (1600, 900), (1280, 800), (1024, 768),
]

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/129.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/127.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/129.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/129.0.0.0 Safari/537.36",
]

LOCALES = ["en-US", "en-GB", "fr-FR", "de-DE", "es-ES", "pt-BR", "ar-MA"]
TIMEZONES = ["America/New_York", "Europe/London", "Europe/Paris", "Europe/Berlin",
             "America/Sao_Paulo", "Africa/Casablanca", "Asia/Dubai", "America/Mexico_City"]

STEALTH_JS = """
Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
Object.defineProperty(navigator, 'languages', {get: () => ['en-US', 'en']});
Object.defineProperty(navigator, 'plugins', {get: () => {
    const p = [ {name: 'Chrome PDF Plugin'}, {name: 'Chrome PDF Viewer'},
                {name: 'Native Client'} ];
    p.item = i => p[i];
    p.refresh = () => {};
    return p;
}});
window.chrome = window.chrome || { runtime: {} };
const origQuery = window.navigator.permissions && window.navigator.permissions.query;
if (origQuery) {
    window.navigator.permissions.query = (params) => (
        params && params.name === 'notifications'
            ? Promise.resolve({ state: Notification.permission })
            : origQuery(params)
    );
}
"""

VALID_SCHEMES = {"http", "https", "socks4", "socks5"}

DISMISS_TEXTS = [
    "consent", "accept all", "accept cookies", "accept", "i agree", "agree",
    "allow all", "got it", "ok",
    "i am 18", "i am over 18", "enter", "continue", "start playing",
    "play now", "let's play",
    "close", "no thanks", "not now", "later", "skip", "dismiss",
    "×", "✕", "x",
]

NEVER_CLICK = {
    "buy", "purchase", "subscribe", "download", "install", "share",
    "logout", "sign out", "delete", "leave", "exit game", "back to site",
}

_MOVE_KEYS = ["KeyW", "KeyA", "KeyS", "KeyD"]
_ACTION_KEYS = ["Space", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight"]


# --------------------------------------------------------------------------- #
# Error logging
# --------------------------------------------------------------------------- #

def _log_error(log: Optional[Callable[[str], None]], where: str,
               exc: Optional[BaseException] = None,
               detail: str = ""):
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    lines = [f"❌ ERROR [{where}] {ts}"]
    if detail:
        lines.append(f"   detail: {detail}")
    if exc is not None:
        lines.append(f"   type: {type(exc).__name__}")
        lines.append(f"   msg : {str(exc).splitlines()[0] if str(exc) else ''}")
        tb = traceback.format_exc()
        lines.append("   traceback:")
        for ln in tb.splitlines()[-8:]:
            lines.append(f"     {ln}")
    block = "\n".join(lines)
    if log:
        try:
            log(block)
        except Exception:
            print(block)
    else:
        print(block)
    try:
        with open(ERROR_LOG, "a", encoding="utf-8") as fh:
            fh.write(block + "\n" + "-" * 70 + "\n")
    except Exception:
        pass


@dataclass
class BotConfig:
    url: str = GAME_URL
    total_runs: int = 3          # how many runs
    play_seconds: int = 60       # seconds per run
    parallel: int = 1
    headless: bool = False
    proxies: list = field(default_factory=list)
    default_proxy_type: str = "http"
    nav_timeout_ms: int = 60_000
    canvas_timeout_s: float = 35.0
    blocker_budget: float = 25.0
    max_proxy_failures: int = 2


# --------------------------------------------------------------------------- #
# Proxy parsing & pool
# --------------------------------------------------------------------------- #

def _normalize_scheme(scheme: str) -> str:
    s = (scheme or "").lower()
    if s == "sock5":
        s = "socks5"
    if s not in VALID_SCHEMES:
        s = "http"
    if s == "https":
        s = "http"
    return s


def parse_proxy(line: str, default_type: str = "http") -> Optional[dict]:
    line = (line or "").strip()
    if not line or line.startswith("#"):
        return None
    if "://" in line:
        scheme, rest = line.split("://", 1)
        scheme = _normalize_scheme(scheme)
    else:
        scheme = _normalize_scheme(default_type)
        rest = line
    user = pw = ""
    if "@" in rest:
        auth, hostport = rest.rsplit("@", 1)
        user, _, pw = auth.partition(":")
    else:
        if rest.startswith("["):
            hostport = rest
        else:
            parts = rest.split(":")
            if len(parts) == 4:
                host, port, user, pw = parts
                hostport = f"{host}:{port}"
            else:
                hostport = rest
    if hostport.startswith("["):
        end = hostport.find("]")
        if end == -1:
            return None
        host = hostport[1:end]
        rest2 = hostport[end + 1:]
        if not rest2.startswith(":"):
            return None
        port = rest2[1:]
    else:
        host, sep, port = hostport.rpartition(":")
        if not sep or not host or not port.isdigit():
            return None
    if not port.isdigit() or not (0 < int(port) < 65536):
        return None
    d = {"server": f"{scheme}://{host}:{port}"}
    if user:
        d["username"] = user
    if pw:
        d["password"] = pw
    return d


def parse_proxies(text: str, default_type: str = "http") -> list[dict]:
    return [p for line in text.splitlines()
            if (p := parse_proxy(line, default_type))]


def parse_proxies_with_errors(text: str, default_type: str = "http"):
    valid, invalid = [], []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        p = parse_proxy(line, default_type)
        (valid if p else invalid).append(p if p else line)
    return valid, invalid


class ProxyPool:
    def __init__(self, proxies: list[dict], max_failures: int = 2):
        self.proxies = list(proxies)
        self.max_failures = max_failures
        self.failures: dict[str, int] = {}
        self.lock = threading.Lock()

    def _alive(self, p: dict) -> bool:
        return self.failures.get(p["server"], 0) < self.max_failures

    def next(self, start_idx: int) -> Optional[dict]:
        if not self.proxies:
            return None
        with self.lock:
            n = len(self.proxies)
            for k in range(n):
                p = self.proxies[(start_idx + k) % n]
                if self._alive(p):
                    return p
            return None

    def mark_failed(self, proxy: Optional[dict]) -> int:
        if not proxy:
            return 0
        with self.lock:
            srv = proxy["server"]
            self.failures[srv] = self.failures.get(srv, 0) + 1
            return self.failures[srv]

    def mark_ok(self, proxy: Optional[dict]):
        if not proxy:
            return
        with self.lock:
            self.failures.pop(proxy["server"], None)

    def dead_servers(self) -> list[str]:
        with self.lock:
            return [s for s, n in self.failures.items()
                    if n >= self.max_failures]

    def alive_count(self) -> int:
        with self.lock:
            return sum(1 for p in self.proxies if self._alive(p))


# --------------------------------------------------------------------------- #
# State
# --------------------------------------------------------------------------- #

class State:
    def __init__(self, total: int):
        self.total = total
        self._next = 0
        self.done = 0
        self.failed = 0
        self.lock = threading.Lock()
        self.stop = threading.Event()

    def claim(self) -> Optional[int]:
        with self.lock:
            if self._next >= self.total or self.stop.is_set():
                return None
            idx = self._next
            self._next += 1
            return idx

    def finish(self, ok: bool = True) -> int:
        with self.lock:
            if ok:
                self.done += 1
            else:
                self.failed += 1
        return self.done

    def request_stop(self):
        self.stop.set()


def _interruptible_sleep(seconds: float, stop: threading.Event):
    end = time.time() + seconds
    while time.time() < end and not stop.is_set():
        time.sleep(min(0.1, max(0, end - time.time())))


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


# --------------------------------------------------------------------------- #
# Perception & actions
# --------------------------------------------------------------------------- #

_PERCEIVE_JS = r"""() => {
    const out = { buttons: [], dialogs: [], hasCanvas: false,
                  visibleText: '', url: location.href, canvasRect: null };
    const isVisible = (el) => {
        if (!el) return false;
        const r = el.getBoundingClientRect();
        if (r.width < 2 || r.height < 2) return false;
        const s = getComputedStyle(el);
        if (s.visibility === 'hidden' || s.display === 'none') return false;
        if (parseFloat(s.opacity || '1') < 0.05) return false;
        return true;
    };
    const label = (el) => {
        const t = (el.innerText || el.getAttribute('aria-label') ||
                   el.getAttribute('title') || '').trim();
        return t.replace(/\s+/g, ' ').slice(0, 80);
    };
    const selectors = 'button, [role=button], a, [onclick], ' +
                      'div[class*=btn], div[class*=button], ' +
                      'div[class*=play], span[class*=play], ' +
                      'div[class*=close], [class*=consent], [id*=consent]';
    const seen = new Set();
    for (const el of document.querySelectorAll(selectors)) {
        if (!isVisible(el)) continue;
        const t = label(el);
        if (!t) continue;
        const key = t.toLowerCase();
        if (seen.has(key)) continue;
        seen.add(key);
        const r = el.getBoundingClientRect();
        out.buttons.push({
            text: t, tag: el.tagName,
            x: Math.round(r.x + r.width / 2),
            y: Math.round(r.y + r.height / 2),
            w: Math.round(r.width), h: Math.round(r.height),
        });
    }
    for (const el of document.querySelectorAll('div, section, dialog')) {
        if (!isVisible(el)) continue;
        const s = getComputedStyle(el);
        const isFixed = s.position === 'fixed' || s.position === 'sticky';
        const z = parseInt(s.zIndex || '0', 10);
        if ((isFixed && z >= 100) || el.tagName === 'DIALOG') {
            const t = (el.innerText || '').trim().slice(0, 200);
            if (t) out.dialogs.push(t);
        }
    }
    const canvas = document.querySelector('canvas');
    out.hasCanvas = !!canvas;
    if (canvas) {
        const r = canvas.getBoundingClientRect();
        out.canvasRect = {x: r.x, y: r.y, w: r.width, h: r.height};
    }
    out.visibleText = (document.body && document.body.innerText || '').slice(0, 600);
    return out;
}"""


class Perception:
    def __init__(self, frames_data: list[dict]):
        self.buttons: list[dict] = []
        self.dialogs: list[str] = []
        self.has_canvas = False
        self.canvas_rect: Optional[dict] = None
        self.urls: list[str] = []
        self.text_blob = ""

        for i, fd in enumerate(frames_data):
            if not fd:
                continue
            self.urls.append(fd.get("url", ""))
            self.has_canvas = self.has_canvas or bool(fd.get("hasCanvas"))
            if self.canvas_rect is None and fd.get("canvasRect"):
                self.canvas_rect = fd["canvasRect"]
            self.dialogs.extend(fd.get("dialogs", []))
            for b in fd.get("buttons", []):
                b = dict(b)
                b["frame_index"] = i
                self.buttons.append(b)
            self.text_blob += " " + (fd.get("visibleText") or "")
        self.text_blob = self.text_blob.lower()

    def find(self, texts: Iterable[str], exclude: Iterable[str] = ()) -> Optional[dict]:
        want = [_norm(t) for t in texts]
        bad = {_norm(t) for t in exclude}
        for b in self.buttons:
            t = _norm(b["text"])
            if t in bad:
                continue
            for w in want:
                if t == w or (len(w) >= 3 and w in t):
                    return b
        return None


def _perceive(page: Page) -> Perception:
    data = []
    for fr in page.frames:
        try:
            data.append(fr.evaluate(_PERCEIVE_JS))
        except Exception:
            data.append({})
    return Perception(data)


_CLICK_TEXT_JS = """(texts) => {
    const want = texts.map(t => t.toLowerCase());
    const els = [...document.querySelectorAll(
        'button, [role=button], a, [onclick], ' +
        'div[class*=btn], div[class*=button], div[class*=play], ' +
        'span[class*=play], [aria-label], [class*=consent], [id*=consent]'
    )];
    const norm = s => (s || '').trim().toLowerCase().replace(/\\s+/g, ' ');
    const isVisible = (el) => {
        const r = el.getBoundingClientRect();
        if (r.width < 2 || r.height < 2) return false;
        const s = getComputedStyle(el);
        return s.visibility !== 'hidden' && s.display !== 'none' &&
               parseFloat(s.opacity || '1') >= 0.05;
    };
    const t = els.find(e => isVisible(e) &&
        want.includes(norm(e.innerText || e.getAttribute('aria-label') || '')));
    if (t) { t.scrollIntoView({block: 'center'}); t.click(); return true; }
    return false;
}"""


def _click_text_in_frame(frame: Frame, texts: Iterable[str]) -> bool:
    try:
        return bool(frame.evaluate(_CLICK_TEXT_JS, list(texts)))
    except Exception:
        return False


def _click_at(frame: Frame, x: int, y: int) -> bool:
    js = """([x, y]) => {
        const el = document.elementFromPoint(x, y);
        if (!el) return false;
        el.click();
        return true;
    }"""
    try:
        if frame.evaluate(js, [x, y]):
            return True
    except Exception:
        pass
    try:
        frame.click("body", position={"x": x, "y": y}, timeout=2000)
        return True
    except Exception:
        return False


def _game_frames(page: Page) -> list[Frame]:
    out = []
    for fr in page.frames:
        try:
            info = fr.evaluate("""() => ({
                canvas: !!document.querySelector('canvas'),
                url: location.href
            })""")
        except Exception:
            continue
        if info.get("canvas") or "sandbox/game" in info.get("url", ""):
            out.append(fr)
    return out


def resolve_blockers(page: Page, state: State,
                     log: Optional[Callable[[str], None]] = None,
                     budget: float = 25.0) -> int:
    deadline = time.time() + budget
    actions = 0
    while time.time() < deadline and not state.stop.is_set():
        p = _perceive(page)

        # Playgama Consent popup
        consent_clicked = False
        for text in ("Consent", "Accept all", "Accept", "I agree",
                     "Agree", "Allow all", "Got it"):
            b = p.find([text], exclude=NEVER_CLICK)
            if b:
                fr = page.frames[b["frame_index"]]
                if _click_at(fr, b["x"], b["y"]) or \
                        _click_text_in_frame(fr, [text]):
                    actions += 1
                    consent_clicked = True
                    if log:
                        log(f"   ↳ clicked '{b['text']}'")
                    _interruptible_sleep(random.uniform(0.8, 1.4), state.stop)
                    break
        if consent_clicked:
            continue

        if any("personal data" in d.lower() or "consent to use" in d.lower()
               for d in p.dialogs):
            try:
                vp = page.viewport_size or {"width": 1366, "height": 768}
                page.mouse.click(int(vp["width"] * 0.65),
                                 int(vp["height"] * 0.85))
                actions += 1
                if log:
                    log("   ↳ consent popup clicked by position")
                _interruptible_sleep(1.0, state.stop)
                continue
            except Exception:
                pass

        clicked = False
        for text in DISMISS_TEXTS:
            if text == "consent":
                continue
            b = p.find([text], exclude=NEVER_CLICK)
            if b:
                fr = page.frames[b["frame_index"]]
                if _click_at(fr, b["x"], b["y"]) or \
                        _click_text_in_frame(fr, [text]):
                    actions += 1
                    clicked = True
                    if log:
                        log(f"   ↳ dismissed popup via '{text}'")
                    _interruptible_sleep(random.uniform(0.6, 1.1), state.stop)
                    break
        if clicked:
            continue
        break
    return actions


def _wait_for_canvas(page: Page, state: State, timeout: float = 35.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline and not state.stop.is_set():
        p = _perceive(page)
        if p.has_canvas:
            return True
        resolve_blockers(page, state, budget=5.0)
        _interruptible_sleep(0.5, state.stop)
    return False


def _click_play_button(page: Page, state: State,
                       log: Callable[[str], None]) -> bool:
    """Wait for the menu to appear and click the blue PLAY button."""
    deadline = time.time() + 25.0
    while time.time() < deadline and not state.stop.is_set():
        p = _perceive(page)
        # First dismiss any consent/blocker popup
        if p.dialogs:
            resolve_blockers(page, state, log=None, budget=3.0)
        b = p.find(["Play", "PLAY"])
        if b:
            fr = page.frames[b["frame_index"]]
            if _click_at(fr, b["x"], b["y"]) or \
                    _click_text_in_frame(fr, ["Play", "PLAY"]):
                log("   🎯 clicked PLAY button")
                _interruptible_sleep(random.uniform(1.5, 2.5), state.stop)
                return True

        # Position fallback: the PLAY button is bottom-right of the game view
        try:
            for fr in _game_frames(page) or page.frames:
                box = fr.locator("canvas").first.bounding_box()
                if box:
                    px = box["x"] + box["width"] * 0.89
                    py = box["y"] + box["height"] * 0.93
                    page.mouse.click(px, py)
                    log("   🎯 clicked PLAY button (position fallback)")
                    _interruptible_sleep(random.uniform(1.5, 2.5), state.stop)
                    return True
        except Exception:
            pass

        _interruptible_sleep(0.6, state.stop)
    return False


def _focus_canvas(page: Page) -> Optional[Frame]:
    frames = _game_frames(page) or page.frames
    for fr in frames:
        try:
            loc = fr.locator("canvas").first
            if loc.count():
                box = loc.bounding_box()
                if box:
                    cx = box["x"] + box["width"] / 2
                    cy = box["y"] + box["height"] / 2
                    page.mouse.click(cx, cy)
                else:
                    loc.click(timeout=3000)
                try:
                    fr.evaluate("() => { window.focus();"
                                " if (document.body && document.body.focus)"
                                "   document.body.focus(); }")
                except Exception:
                    pass
                return fr
        except Exception:
            continue
    try:
        page.locator("iframe").first.click(timeout=3000)
    except Exception:
        pass
    return (frames[0] if frames else None)


def _play_human(page: Page, state: State, seconds: int,
                log: Callable[[str], None]):
    """Play with WASD + occasional jump for the requested seconds."""
    log(f"🎮 playing with WASD for {seconds}s")
    _focus_canvas(page)
    end = time.time() + seconds
    last_status = time.time()

    while time.time() < end and not state.stop.is_set():
        # Periodically clear any blocker/overlay
        if random.random() < 0.02:
            p = _perceive(page)
            if p.dialogs:
                resolve_blockers(page, state, log=None, budget=2.0)
                _focus_canvas(page)

        action = random.choices(
            ["run_forward", "strafe", "jump_run", "turn", "idle"],
            weights=[40, 20, 20, 12, 8])[0]

        try:
            if action == "run_forward":
                # Hold W (+ A/D slightly) to move along the obstacle course
                page.keyboard.down("KeyW")
                if random.random() < 0.35:
                    side = random.choice(["KeyA", "KeyD"])
                    page.keyboard.down(side)
                    _interruptible_sleep(random.uniform(0.3, 0.8), state.stop)
                    page.keyboard.up(side)
                else:
                    _interruptible_sleep(random.uniform(0.5, 1.4), state.stop)
                page.keyboard.up("KeyW")

            elif action == "strafe":
                key = random.choice(["KeyA", "KeyD"])
                page.keyboard.down(key)
                _interruptible_sleep(random.uniform(0.25, 0.7), state.stop)
                page.keyboard.up(key)

            elif action == "jump_run":
                # Hold W and jump (Space)
                page.keyboard.down("KeyW")
                _interruptible_sleep(random.uniform(0.15, 0.35), state.stop)
                page.keyboard.press("Space")
                _interruptible_sleep(random.uniform(0.35, 0.8), state.stop)
                page.keyboard.up("KeyW")

            elif action == "turn":
                key = random.choice(["KeyA", "KeyD", "KeyS"])
                page.keyboard.press(key)
                _interruptible_sleep(random.uniform(0.15, 0.35), state.stop)

            else:
                _interruptible_sleep(random.uniform(0.2, 0.6), state.stop)

        except Exception:
            pass

        _interruptible_sleep(random.uniform(0.08, 0.2), state.stop)

        if time.time() - last_status > 30:
            elapsed = int(time.time() - (end - seconds))
            log(f"   ⏱ play {elapsed}s / {seconds}s")
            last_status = time.time()

    log("⏱ play session complete")


# --------------------------------------------------------------------------- #
# One window attempt
# --------------------------------------------------------------------------- #

def _open_and_play(browser: Browser, cfg: BotConfig, proxy: Optional[dict],
                   state: State, wid: int, attempt_i: int,
                   log: Callable[[str], None]) -> tuple[bool, bool]:
    """Returns (success, nav_failed)."""
    pstr = proxy["server"] if proxy else "direct"
    w, h = random.choice(VIEWPORTS)
    context = None
    stage = "OPEN"
    try:
        context = browser.new_context(
            viewport={"width": w, "height": h},
            user_agent=random.choice(USER_AGENTS),
            locale=random.choice(LOCALES),
            timezone_id=random.choice(TIMEZONES),
            proxy=proxy,
            ignore_https_errors=True,
            extra_http_headers={"Accept-Language": "en-US,en;q=0.9"},
        )
        context.add_init_script(STEALTH_JS)
        page = context.new_page()

        log(f"[W{wid}] opening game (attempt {attempt_i}, proxy={pstr})…")
        page.goto(cfg.url, wait_until="domcontentloaded",
                  timeout=cfg.nav_timeout_ms)
        _interruptible_sleep(random.uniform(2.0, 4.0), state.stop)
        if state.stop.is_set():
            return False, False

        stage = "BLOCKERS"
        log(f"[W{wid}] waiting for game to load…")
        resolve_blockers(page, state, log=log, budget=cfg.blocker_budget)
        if not _wait_for_canvas(page, state, timeout=cfg.canvas_timeout_s):
            p = _perceive(page)
            _log_error(log, "do_play/BLOCKERS",
                       detail=f"game canvas never appeared. "
                              f"urls={p.urls[:3]} has_canvas={p.has_canvas} "
                              f"dialogs={p.dialogs[:2]}")
            return False, False

        # Clear any consent popup that appeared after loading
        resolve_blockers(page, state, log=log, budget=8.0)
        _interruptible_sleep(random.uniform(2.0, 4.0), state.stop)

        stage = "MENU"
        log(f"[W{wid}] tapping PLAY…")
        if not _click_play_button(page, state, log):
            log(f"[W{wid}] ⚠ PLAY button not found, trying to play anyway")

        # Wait for the level to start
        _interruptible_sleep(random.uniform(2.0, 3.0), state.stop)
        resolve_blockers(page, state, log=None, budget=3.0)

        stage = "PLAY"
        _play_human(page, state, cfg.play_seconds, log)
        return True, False

    except Exception as e:
        msg = str(e).splitlines()[0] if str(e) else ""
        if stage == "OPEN" and (
                "ERR_TIMED_OUT" in msg or "ERR_CONNECTION" in msg or
                "ERR_PROXY" in msg or "Timeout" in msg or
                "net::" in msg):
            return False, True
        _log_error(log, f"do_play/{stage}", exc=e,
                   detail=f"worker={wid} proxy={pstr}")
        return False, False
    finally:
        if context is not None:
            try:
                context.close()
            except Exception:
                pass


# --------------------------------------------------------------------------- #
# Worker / campaign
# --------------------------------------------------------------------------- #

_LAUNCH_ARGS = [
    "--disable-blink-features=AutomationControlled",
    "--no-sandbox",
    "--disable-dev-shm-usage",
    "--disable-gpu",
]


def _launch(p, cfg: BotConfig) -> Browser:
    return p.chromium.launch(headless=cfg.headless, args=_LAUNCH_ARGS)


def worker(wid: int, cfg: BotConfig, state: State,
           log: Callable[[str], None],
           progress: Callable[[int, int], None],
           pool: ProxyPool):
    with sync_playwright() as p:
        browser: Optional[Browser] = None
        while not state.stop.is_set():
            idx = state.claim()
            if idx is None:
                break
            try:
                if browser is None or not browser.is_connected():
                    browser = _launch(p, cfg)
            except Exception as e:
                _log_error(log, "worker/launch", exc=e,
                           detail=f"worker={wid} headless={cfg.headless}")
                state.finish(ok=False)
                progress(state.done, state.total)
                continue

            ok = False
            proxy_cursor = idx
            tried_direct = False

            while not state.stop.is_set():
                proxy = pool.next(proxy_cursor)
                proxy_cursor += 1
                if proxy is None and cfg.proxies:
                    if tried_direct:
                        break
                    tried_direct = True
                    log(f"[W{wid}] 🌐 all proxies dead → direct connection")
                    proxy = None

                win, nav_failed = _open_and_play(
                    browser, cfg, proxy, state, wid, proxy_cursor, log)

                if win:
                    ok = True
                    pool.mark_ok(proxy)
                    break

                if nav_failed:
                    fails = pool.mark_failed(proxy)
                    pstr = proxy["server"] if proxy else "direct"
                    alive = pool.alive_count()
                    log(f"[W{wid}] ⚠ proxy {pstr} failed "
                        f"({fails}/{cfg.max_proxy_failures}) — "
                        f"alive left: {alive}")
                    if fails >= cfg.max_proxy_failures:
                        log(f"[W{wid}] ⛔ dropping proxy {pstr}")
                    if proxy is None and pool.alive_count() == 0:
                        _log_error(log, "worker/OPEN",
                                   detail="all proxies and direct failed")
                        break
                    continue

                # Non-nav failure (e.g. canvas never appeared) — try next proxy
                if proxy is not None:
                    pool.mark_failed(proxy)
                    log(f"[W{wid}] ⚠ play failed on {proxy['server']} — "
                        f"trying next proxy")
                    continue
                break

            if not ok:
                try:
                    if browser is not None:
                        browser.close()
                except Exception:
                    pass
                browser = None

            state.finish(ok=ok)
            progress(state.done, state.total)
            _interruptible_sleep(random.uniform(0.5, 2.0), state.stop)

        if browser is not None:
            try:
                browser.close()
            except Exception:
                pass


def run_bot(cfg: BotConfig,
            log: Callable[[str], None] = print,
            progress: Callable[[int, int], None] = lambda done, total: None,
            state: Optional[State] = None) -> State:
    state = state or State(cfg.total_runs)
    log(f"🛠  runs={cfg.total_runs} play_seconds={cfg.play_seconds}s "
        f"parallel={cfg.parallel}")

    pool = ProxyPool(cfg.proxies, max_failures=cfg.max_proxy_failures)
    if cfg.proxies:
        log(f"🌐 Proxy pool: {len(cfg.proxies)} proxies "
            f"(drop after {cfg.max_proxy_failures} failures, "
            f"fallback=direct)")
    else:
        log("🌐 Proxy pool: empty → direct connection")

    n_workers = max(1, min(10, int(cfg.parallel)))
    threads = []
    for wid in range(1, n_workers + 1):
        t = threading.Thread(
            target=worker,
            args=(wid, cfg, state, log, progress, pool),
            daemon=True,
            name=f"obby-worker-{wid}",
        )
        t.start()
        threads.append(t)
    for t in threads:
        t.join()
    dead = pool.dead_servers()
    if dead:
        log(f"⛔ Dead proxies dropped: {len(dead)}/{len(cfg.proxies)}")
    return state