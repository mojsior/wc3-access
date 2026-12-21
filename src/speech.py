"""Speech through Tolk to NVDA, JAWS and other screen readers, or through the mod's own
Windows voice (sapi.py) when none is running or the settings (Ctrl+F1) choose it.

The settings' speech rate and volume: the Windows voice takes them as they are. NVDA gets
the text as SSML, <prosody rate="150%" volume="80%">, which NVDA reads as a share of its
own rate and volume (rate 50 and volume 100 are NVDA as set). That needs NVDA's newer
controller (speech\nvdaControllerClient.dll, speakSsml, NVDA 2024.1 or later); with an
older NVDA, or another screen reader, the text goes through Tolk as before. Everything spoken is also written to the log (SPEAK! interrupts,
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
_voice = None
_reader = (0.0, "")        # (when looked, the screen reader running: "NVDA", "JAWS" or "")
_nvda = None               # NVDA's newer controller (speakSsml), or False
SYMBOL_LEVEL_UNCHANGED, SPEECH_PRIORITY_NORMAL = -1, 0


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


def reader_name():
    """The screen reader running, "" for none (looked at most every 2 seconds)."""
    global _reader
    now = time.time()
    if now - _reader[0] > 2.0:
        t = _load()
        _reader = (now, (t and t.Tolk_DetectScreenReader()) or "")
    return _reader[1]


def reader_running():
    return bool(reader_name())


def _load_nvda():
    global _nvda
    if _nvda is None:
        try:
            n = ctypes.WinDLL(paths.resource("speech", "nvdaControllerClient.dll"))
            n.nvdaController_speakSsml.argtypes = [ctypes.c_wchar_p, ctypes.c_int,
                                                   ctypes.c_int, ctypes.c_ubyte]
            n.nvdaController_speakSsml.restype = ctypes.c_ulong
            n.nvdaController_cancelSpeech.restype = ctypes.c_ulong
            _nvda = n
        except (OSError, AttributeError) as e:
            log(f"NVDA SSML controller not loaded: {e!r}")
            _nvda = False
    return _nvda


def reader_takes_settings():
    """The screen reader in use can be given the rate and volume (NVDA, through SSML)."""
    return reader_name() == "NVDA" and bool(_load_nvda()) and _ssml_ok


_ssml_ok = True            # False once NVDA has refused SSML (too old)


def _ssml(text):
    import settings
    r, v = settings.values["rate"], settings.values["volume"]
    rate = 50 + r if r < 50 else 100 + 2 * (r - 50)        # 0: half, 50: as set, 100: double
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return f'<speak><prosody rate="{rate}%" volume="{v}%">{text}</prosody></speak>'


def _speak_nvda(text, interrupt):
    """True when NVDA took it as SSML with the settings' rate and volume."""
    global _ssml_ok
    import settings
    if settings.values["rate"] == 50 and settings.values["volume"] == 100:
        return False                       # NVDA as set: plain text through Tolk
    if not reader_takes_settings():
        return False
    n = _nvda
    if interrupt:
        n.nvdaController_cancelSpeech()
    err = n.nvdaController_speakSsml(_ssml(text), SYMBOL_LEVEL_UNCHANGED,
                                      SPEECH_PRIORITY_NORMAL, 1)
    if err:
        log(f"NVDA refused SSML ({err}): an NVDA before 2024.1? Rate and volume off for NVDA")
        _ssml_ok = False
        return False
    return True


def using_reader():
    import settings
    return settings.values["voice"] == "reader" and reader_running()


def _windows_voice():
    global _voice
    if _voice is None:
        import sapi
        _voice = sapi.Voice()
        apply()
    return _voice


def apply():
    """The settings' rate and volume to the Windows voice; stop the voice not used now."""
    import settings
    v = _voice
    if v is not None:
        v.rate = round((settings.values["rate"] - 50) / 5)      # SAPI: -10 .. 10
        v.volume = settings.values["volume"]
    if using_reader():
        if v is not None:
            v.silence()
    else:
        t = _load()
        if t and reader_running():
            t.Tolk_Silence()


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
        if using_reader():
            if not _speak_nvda(text, interrupt):
                _load().Tolk_Output(text, interrupt)
            return
        v = _windows_voice()
        if v.ok:
            v.speak(text, interrupt)
        else:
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
        if _voice is not None:
            _voice.silence()
        t = _load()
        if t:
            t.Tolk_Silence()
