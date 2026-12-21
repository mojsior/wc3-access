"""The mod's own Windows voice (SAPI 5, ISpVoice over plain ctypes COM), so speech rate and
volume can be set. One thread owns the voice; speak() only queues and returns at once."""
import ctypes
import queue
import threading

from log import log

ole32 = ctypes.windll.ole32

CLSCTX_ALL = 0x17
COINIT_MULTITHREADED = 0x0
SPF_ASYNC, SPF_PURGEBEFORESPEAK, SPF_IS_NOT_XML = 0x1, 0x2, 0x10

# ISpVoice method places (IUnknown 0-2, ISpNotifySource 3-9, ISpEventSource 10-12).
_SPEAK, _SET_RATE, _SET_VOLUME = 20, 28, 30


class GUID(ctypes.Structure):
    _fields_ = [("a", ctypes.c_uint32), ("b", ctypes.c_uint16), ("c", ctypes.c_uint16),
                ("d", ctypes.c_ubyte * 8)]


def _guid(s):
    g = GUID()
    ole32.CLSIDFromString(ctypes.c_wchar_p(s), ctypes.byref(g))
    return g


CLSID_SpVoice = "{96749377-3391-11D2-9EE3-00C04F797396}"
IID_ISpVoice = "{6C44DF74-72B9-4992-A1EC-EF996E0422D4}"


class Voice:
    def __init__(self):
        self._jobs = queue.Queue()
        self._ready = threading.Event()
        self.ok = False
        self.rate = 0        # -10 .. 10
        self.volume = 100    # 0 .. 100
        threading.Thread(target=self._run, name="sapi", daemon=True).start()
        self._ready.wait(5)

    def _method(self, p, index, *argtypes):
        vtbl = ctypes.cast(p, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        proto = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *argtypes)
        return proto(vtbl[index])

    def _run(self):
        ole32.CoInitializeEx(None, COINIT_MULTITHREADED)
        p = ctypes.c_void_p()
        clsid, iid = _guid(CLSID_SpVoice), _guid(IID_ISpVoice)
        hr = ole32.CoCreateInstance(ctypes.byref(clsid), None, CLSCTX_ALL, ctypes.byref(iid),
                                    ctypes.byref(p))
        if hr != 0 or not p:
            log(f"Windows voice not made: {hr & 0xFFFFFFFF:#x}")
            self._ready.set()
            return
        speak = self._method(p, _SPEAK, ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_void_p)
        set_rate = self._method(p, _SET_RATE, ctypes.c_long)
        set_volume = self._method(p, _SET_VOLUME, ctypes.c_ushort)
        self.ok = True
        self._ready.set()
        rate = volume = None
        while True:
            text, interrupt = self._jobs.get()
            try:
                if self.rate != rate:
                    rate = self.rate
                    self._check("SetRate", set_rate(p, rate))
                if self.volume != volume:
                    volume = self.volume
                    self._check("SetVolume", set_volume(p, volume))
                flags = SPF_ASYNC | SPF_IS_NOT_XML | (SPF_PURGEBEFORESPEAK if interrupt else 0)
                self._check("Speak", speak(p, text, flags, None))
            except Exception as e:
                log(f"Windows voice failed: {e!r}")

    def _check(self, what, hr):
        self.last_hr = hr
        if hr < 0:
            log(f"Windows voice {what} failed: {hr & 0xFFFFFFFF:#x}")

    def speak(self, text, interrupt=True):
        if self.ok:
            self._jobs.put((text, interrupt))

    def silence(self):
        if self.ok:
            self._jobs.put(("", True))      # an empty purge stops what is being said
