"""Finding Warcraft III: its process, its window, whether it is in front."""
import ctypes
import ctypes.wintypes as wt

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

GAME_EXE = "warcraft iii.exe"
BROWSER_EXE = "blizzardbrowser.exe"

TH32CS_SNAPPROCESS = 0x2


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", wt.DWORD), ("cntUsage", wt.DWORD), ("th32ProcessID", wt.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wt.DWORD),
                ("cntThreads", wt.DWORD), ("th32ParentProcessID", wt.DWORD),
                ("pcPriClassBase", ctypes.c_long), ("dwFlags", wt.DWORD),
                ("szExeFile", ctypes.c_wchar * 260)]


kernel32.CreateToolhelp32Snapshot.restype = wt.HANDLE


def processes(name):
    """Process ids of every running process with this exe name (lower case)."""
    snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    out = []
    pe = PROCESSENTRY32W()
    pe.dwSize = ctypes.sizeof(pe)
    ok = kernel32.Process32FirstW(snap, ctypes.byref(pe))
    while ok:
        if pe.szExeFile.lower() == name:
            out.append(pe.th32ProcessID)
        ok = kernel32.Process32NextW(snap, ctypes.byref(pe))
    kernel32.CloseHandle(snap)
    return out


def game_pid():
    p = processes(GAME_EXE)
    return p[0] if p else 0


def foreground_pid():
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), ctypes.byref(pid))
    return pid.value


import time as _time

_pids = ([], 0.0)          # the game's process ids, and when they were listed
_win = 0                   # its window, kept while it lasts


def _game_pids():
    """The game's process ids; listing every process takes ~10 ms, so once a second."""
    global _pids
    pids, at = _pids
    now = _time.time()
    if now - at > 1.0:
        _pids = (processes(GAME_EXE), now)
    return _pids[0]


def in_front():
    pid = foreground_pid()
    return bool(pid) and pid in _game_pids()


def window():
    """The game's main window, or 0 (found once, then kept while it is a visible window
    of the game)."""
    global _win
    if _win and user32.IsWindow(_win) and user32.IsWindowVisible(_win):
        pid = wt.DWORD()
        user32.GetWindowThreadProcessId(_win, ctypes.byref(pid))
        if pid.value in _game_pids():
            return _win
    _win = _find_window()
    return _win


def _find_window():
    pids = set(processes(GAME_EXE))
    found = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def each(hwnd, _):
        pid = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value in pids and user32.IsWindowVisible(hwnd):
            found.append(hwnd)
            return False
        return True

    user32.EnumWindows(each, 0)
    return found[0] if found else 0


def client_rect(h=None):
    """(left, top, width, height) of the game's drawing area on screen, or None."""
    h = h or window()
    if not h:
        return None
    r = wt.RECT()
    user32.GetClientRect(h, ctypes.byref(r))
    pt = wt.POINT(0, 0)
    user32.ClientToScreen(h, ctypes.byref(pt))
    return pt.x, pt.y, r.right - r.left, r.bottom - r.top


user32.WindowFromPoint.argtypes = [wt.POINT]
user32.WindowFromPoint.restype = wt.HWND
user32.GetAncestor.argtypes = [wt.HWND, ctypes.c_uint]
user32.GetAncestor.restype = wt.HWND


def owner_at(x, y):
    """(pid, class name) of the top window at this screen point."""
    h = user32.WindowFromPoint(wt.POINT(int(x), int(y)))
    if not h:
        return 0, ""
    root = user32.GetAncestor(h, 2) or h            # GA_ROOT
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(root, ctypes.byref(pid))
    buf = ctypes.create_unicode_buffer(128)
    user32.GetClassNameW(root, buf, 128)
    return pid.value, buf.value


