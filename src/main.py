"""WC3 Access: runs beside Warcraft III, never inside it.

Waits for Warcraft III.exe, then:
  - menus: reads the menu page over Chromium's DevTools port (menus.py);
  - matches: reads what the player can see from the game's memory, read-only
    (gamemem.py, match.py), and gives the scanner and status keys.
One keyboard hook takes the mod's keys only while Warcraft III is the window in front.
Ctrl+F1 opens the accessibility settings (settings.py) anywhere: menus or a match.
"""
import sys
import queue
import threading
import time

import gamewin
import speech
from keyhook import KeyHook, is_down
from log import log

VERSION = "0.6"
VK_INSERT, VK_CAPITAL, VK_LWIN, VK_RWIN = 0x2D, 0x14, 0x5B, 0x5C


class App:
    def __init__(self):
        import menus
        import settings
        self.menus = menus.Menus()
        self.settings = settings.Menu()
        self.match = None
        self.jobs = queue.Queue()
        self.game_in_front = False
        self._front_checked = 0.0

    # The hook callback must return at once: decide, queue, return.
    def on_key(self, vk, ctrl, shift, alt):
        now = time.time()
        if now - self._front_checked > 0.15:
            self.game_in_front = gamewin.in_front()
            self._front_checked = now
        if not self.game_in_front:
            return False
        if is_down(VK_INSERT) or is_down(VK_CAPITAL) or is_down(VK_LWIN) or is_down(VK_RWIN):
            return False     # screen reader and Windows keys pass
        if self.settings.wants(vk, ctrl, shift, alt):
            self.jobs.put(("settings", vk, (ctrl, shift)))
            return True
        name = self.menus.wants(vk, ctrl, shift, alt)
        if name:
            self.jobs.put(("menu", name, shift))
            return True
        m = self.match
        if m is not None and not self.menus.menu and m.wants(vk, ctrl, shift, alt):
            self.jobs.put(("match", vk, (ctrl, shift, alt)))
            return True
        if m is not None and not self.menus.menu and vk == 0x1B and not (ctrl or shift or alt) \
                and m.active and not m.chat and not m.dialog:
            self.jobs.put(("escape", None, None))     # the game's Escape: its queue follows
        if m is not None and not self.menus.menu and 0x30 <= vk <= 0x39 and not alt and not shift \
                and m.active and not m.chat:
            # A control group: the game gets the key; the mod says what is in the group.
            self.jobs.put(("group", vk - 0x30, ctrl))
        return False

    def worker(self):
        while True:
            kind, a, b = self.jobs.get()
            try:
                if kind == "settings":
                    self.settings.key(a, *b)
                elif kind == "menu":
                    self.menus.key(a, b)
                elif kind == "match" and self.match is not None:
                    self.match.key(a, *b)
                elif kind == "escape" and self.match is not None:
                    self.match.game_escape()
                elif kind == "group" and self.match is not None:
                    self.match.group_key(a, b)
            except Exception as e:
                log(f"key {kind} {a} failed: {e!r}")
                import traceback
                log(traceback.format_exc())

    def run(self):
        log(f"WC3 Access {VERSION} started")
        threading.Thread(target=self.worker, name="keys", daemon=True).start()
        hook = KeyHook(self.on_key)
        hook.start()
        announced = False
        while True:
            pid = gamewin.game_pid()
            if not pid:
                if announced:
                    log("Warcraft III closed")
                    self.menus.stop()
                    if self.match:
                        self.match.stop()
                        self.match = None
                    import menus
                    self.menus = menus.Menus()
                    announced = False
                time.sleep(1.0)
                continue
            if not announced:
                log(f"Warcraft III found, pid {pid}")
                speech.speak("WC3 Access running")
                self.menus.start()
                self._start_match(pid)
                announced = True
            time.sleep(0.5)

    def _start_match(self, pid):
        try:
            import match
            self.match = match.Match(pid, self.menus)
            self.match.start()
        except Exception as e:
            log(f"match reader not started: {e!r}")
            import traceback
            log(traceback.format_exc())


def main():
    # Threads take turns every half millisecond (Python's own is 5 ms): a key's many small
    # memory reads never queue behind the background search for long.
    sys.setswitchinterval(0.0005)
    App().run()
