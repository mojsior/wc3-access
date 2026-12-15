"""Speech through Tolk: NVDA, JAWS and other screen readers, or the Windows voice (SAPI)
when none is running. Everything spoken is also written to the log (SPEAK! interrupts,
SPEAK+ queues after what is being said)."""
import ctypes
import threading

import time

import keyhook
import paths
from log import log

_lock = threading.Lock()
MOD_SETTLE = 0.12      # seconds after Shift or Control goes down
_tolk = None


def _load():
    global _tolk
    if _tolk is not None:
        return _tolk
    try:
        # Tolk loads the screen reader client DLLs from the folder it is in.
        ctypes.windll.kernel32.SetDllDirectoryW(paths.resource("speech"))
        t = ctypes.CDLL(paths.resource("speech", "Tolk.dll"))
        t.Tolk_Output.argtypes = [ctypes.c_wchar_p, ctypes.c_bool]
        t.Tolk_Output.restype = ctypes.c_bool
        t.Tolk_Silence.restype = ctypes.c_bool
        t.Tolk_DetectScreenReader.restype = ctypes.c_wchar_p
        t.Tolk_TrySAPI.argtypes = [ctypes.c_bool]
        t.Tolk_TrySAPI(True)
        t.Tolk_Load()
        ctypes.windll.kernel32.SetDllDirectoryW(None)
        log(f"Tolk loaded; screen reader: {t.Tolk_DetectScreenReader() or 'none (SAPI)'}")
        _tolk = t
    except OSError as e:
        log(f"Tolk not loaded: {e}")
        _tolk = False
    return _tolk


quiet = None          # a function: True while a cutscene plays (the mod keeps still)
_held = []            # what to say once it ends


def speak(text, interrupt=True, keep=False):
    """interrupt: cut off what is being said (a key's answer); else after it (news). News
    waits out a cutscene: dropped, or with keep said when it ends."""
    text = (text or "").strip()
    if not text:
        return
    if not interrupt and quiet is not None and quiet():
        log(f"SPEAK~ (cutscene{', later' if keep else ''}) {text}")
        if keep:
            _held.append(text)
            del _held[:-6]
        return
    log(("SPEAK! " if interrupt else "SPEAK+ ") + text)
    # Shift or Control pressed just now (a key with it): NVDA pauses or stops speech for
    # that press a moment later; start after it, or the new speech is cut off.
    wait = keyhook.last_mod_down + MOD_SETTLE - time.time()
    if 0 < wait <= MOD_SETTLE:
        time.sleep(wait)
    with _lock:
        t = _load()
        if t:
            t.Tolk_Output(text, interrupt)


def release():
    """The cutscene ended: what was kept for after it."""
    if _held:
        items = _held[:]
        del _held[:len(items)]
        speak(" ".join(items), interrupt=False)


def silence():
    with _lock:
        t = _load()
        if t:
            t.Tolk_Silence()
