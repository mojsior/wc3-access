"""The menu reader, from outside the game.

Warcraft III draws its menus as a web page in BlizzardBrowser.exe (Chromium). The small
winmm.dll next to BlizzardBrowser.exe only opens Chromium's DevTools port on 127.0.0.1
(9300 + the browser's uid). This module connects to that port, puts wc3access.js into the
menu page, speaks what the script sends (through the "wc3aSpeak" binding) and hands it the
menu keys, which the game itself never passes to the page.
"""
import json
import threading
import time
import urllib.request

import websocket

import paths
import speech
from log import log

PORTS = range(9300, 9316)

# Menu keys handed to the page: (virtual key) -> DOM key name. Up, Down and Tab also while
# an edit field has focus; the rest only when no field is being typed in.
ALWAYS = {0x26: "ArrowUp", 0x28: "ArrowDown", 0x09: "Tab"}
NOT_TYPING = {0x24: "Home", 0x23: "End", 0x25: "ArrowLeft", 0x27: "ArrowRight",
              0x0D: "Enter", 0x20: " ", 0x70: "F1", 0x71: "F2", 0x72: "F3"}
VK_ESCAPE = 0x1B


class Menus:
    def __init__(self):
        self.menu = False        # a menu with controls is on screen
        self.typing = False      # an edit field has focus
        self.main = False        # the main menu (Escape there exits the game)
        self.offline = False     # the way into the game went through Single Player
        self.connected = False
        self.state_changed = time.time()
        self._ws = None
        self._send_lock = threading.Lock()
        self._next_id = 1
        self._esc_armed = 0.0
        self._stop = False

    # ------------------------------------------------------------ connection
    def start(self):
        threading.Thread(target=self._run, name="menus", daemon=True).start()

    def stop(self):
        self._stop = True
        ws = self._ws
        if ws:
            try:
                ws.close()
            except Exception:
                pass

    def _find_page(self):
        for port in PORTS:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=0.5) as r:
                    targets = json.loads(r.read().decode("utf-8", "replace"))
            except Exception:
                continue
            for t in targets:
                if t.get("type") == "page" and t.get("webSocketDebuggerUrl"):
                    return port, t
        return None, None

    def _run(self):
        warned = False
        while not self._stop:
            port, target = self._find_page()
            if not target:
                if not warned:
                    log("menu page not found yet (is winmm.dll next to BlizzardBrowser.exe?)")
                    warned = True
                time.sleep(1.0)
                continue
            warned = False
            try:
                self._session(port, target)
            except Exception as e:
                log(f"menu connection error: {e!r}")
            self.connected = False
            self.menu = False
            time.sleep(1.0)

    def _send(self, method, params=None):
        ws = self._ws
        if not ws:
            return
        with self._send_lock:
            msg = {"id": self._next_id, "method": method, "params": params or {}}
            self._next_id += 1
            ws.send(json.dumps(msg))

    def _session(self, port, target):
        script = open(paths.resource("src", "wc3access.js"), encoding="utf-8-sig").read()
        ws = websocket.create_connection(target["webSocketDebuggerUrl"], timeout=None,
                                         suppress_origin=True, enable_multithread=True)
        self._ws = ws
        self.connected = True
        log(f'connected to menu page "{target.get("title", "")}" on port {port}')
        self._send("Runtime.addBinding", {"name": "wc3aSpeak"})
        self._send("Runtime.enable")
        self._send("Page.enable")
        self._send("Page.addScriptToEvaluateOnNewDocument", {"source": script})
        self._send("Runtime.evaluate", {"expression": script})
        try:
            while not self._stop:
                raw = ws.recv()
                if not raw:
                    break
                msg = json.loads(raw)
                method = msg.get("method")
                if not method:
                    if "exceptionDetails" in json.dumps(msg.get("result", {})) or "error" in msg:
                        log(f"DevTools reply: {raw[:600]}")
                    continue
                p = msg.get("params", {})
                if method == "Runtime.bindingCalled" and p.get("name") == "wc3aSpeak":
                    self._payload(p.get("payload", ""))
                elif method == "Runtime.exceptionThrown":
                    d = p.get("exceptionDetails", {})
                    if not str(d.get("url", "")).startswith("http"):
                        log(f"page exception: {raw[:800]}")
                elif method in ("Inspector.detached", "Inspector.targetCrashed"):
                    log(method)
                    break
        finally:
            self._ws = None
            try:
                ws.close()
            except Exception:
                pass
        log("menu connection closed")

    def _payload(self, s):
        if not s:
            return
        if s[0] == "#" and len(s) >= 4:
            menu, typing, main = s[1] == "1", s[2] == "1", s[3] == "1"
            offline = len(s) >= 5 and s[4] == "1"
            if menu != self.menu:
                self.state_changed = time.time()
            self.menu, self.typing, self.main, self.offline = menu, typing, main, offline
            log(f"STATE menu={int(menu)} typing={int(typing)} main={int(main)} offline={int(offline)}")
            return
        speech.speak(s[1:], interrupt=s[0] != "+")

    # ------------------------------------------------------------ keys
    def wants(self, vk, ctrl, shift, alt):
        """Called on the key hook thread while the game is in front. True: the key is ours."""
        if not self.menu or not self.connected or ctrl or alt:
            return None
        name = ALWAYS.get(vk) or (None if self.typing else NOT_TYPING.get(vk))
        if vk == VK_ESCAPE and self.main and not self.typing:
            # Escape on the main menu exits the game: the first press only warns, the second
            # presses the menu's Exit button (the game itself ignores Escape there).
            name = "Escape"
        return name

    def key(self, name, shift):
        log(f"KEY {name}{' +shift' if shift else ''}")
        expr = f"window.__wc3a&&window.__wc3a.key({json.dumps(name)},{'true' if shift else 'false'})"
        try:
            self._send("Runtime.evaluate", {"expression": expr})
        except Exception as e:
            log(f"key send failed: {e!r}")
