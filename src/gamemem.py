"""Read-only access to Warcraft III's memory from outside the game (ReadProcessMemory only:
nothing is written, nothing is injected)."""
import ctypes
import ctypes.wintypes as wt
import struct

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.OpenProcess.restype = wt.HANDLE
kernel32.ReadProcessMemory.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t,
                                       ctypes.POINTER(ctypes.c_size_t)]
kernel32.VirtualQueryEx.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t]
kernel32.VirtualQueryEx.restype = ctypes.c_size_t

PROCESS_VM_READ = 0x0010
PROCESS_QUERY_INFORMATION = 0x0400
MEM_COMMIT, MEM_PRIVATE, MEM_IMAGE = 0x1000, 0x20000, 0x1000000
PAGE_READWRITE, PAGE_WRITECOPY, PAGE_EXECUTE_READWRITE, PAGE_GUARD = 0x04, 0x08, 0x40, 0x100


class MBI(ctypes.Structure):
    _fields_ = [("BaseAddress", ctypes.c_ulonglong), ("AllocationBase", ctypes.c_ulonglong),
                ("AllocationProtect", wt.DWORD), ("PartitionId", wt.WORD), ("RegionSize", ctypes.c_ulonglong),
                ("State", wt.DWORD), ("Protect", wt.DWORD), ("Type", wt.DWORD)]


class Process:
    def __init__(self, pid):
        self.pid = pid
        self.h = kernel32.OpenProcess(PROCESS_VM_READ | PROCESS_QUERY_INFORMATION, False, pid)
        if not self.h:
            raise OSError(f"OpenProcess failed ({ctypes.get_last_error()})")
        self.base, self.size = self._main_module()

    def close(self):
        if self.h:
            kernel32.CloseHandle(self.h)
            self.h = None

    def _main_module(self):
        psapi = ctypes.WinDLL("psapi")
        mods = (ctypes.c_void_p * 1)()
        need = wt.DWORD()
        psapi.EnumProcessModulesEx(self.h, mods, ctypes.sizeof(mods), ctypes.byref(need), 3)

        class MODINFO(ctypes.Structure):
            _fields_ = [("base", ctypes.c_void_p), ("size", wt.DWORD), ("entry", ctypes.c_void_p)]
        mi = MODINFO()
        psapi.GetModuleInformation(self.h, ctypes.c_void_p(mods[0]), ctypes.byref(mi), ctypes.sizeof(mi))
        return mi.base or 0, mi.size

    def alive(self):
        code = wt.DWORD()
        return bool(kernel32.GetExitCodeProcess(self.h, ctypes.byref(code))) and code.value == 259

    # ------------------------------------------------------------ reads
    def read(self, addr, n):
        if not addr or n <= 0:
            return b""
        buf = ctypes.create_string_buffer(n)
        got = ctypes.c_size_t()
        kernel32.ReadProcessMemory(self.h, ctypes.c_void_p(addr), buf, n, ctypes.byref(got))
        return buf.raw[:got.value]

    def u32(self, addr):
        b = self.read(addr, 4)
        return struct.unpack("<I", b)[0] if len(b) == 4 else None

    def i32(self, addr):
        b = self.read(addr, 4)
        return struct.unpack("<i", b)[0] if len(b) == 4 else None

    def u64(self, addr):
        b = self.read(addr, 8)
        return struct.unpack("<Q", b)[0] if len(b) == 8 else None

    def f32(self, addr):
        b = self.read(addr, 4)
        return struct.unpack("<f", b)[0] if len(b) == 4 else None

    def cstr(self, addr, n=128):
        b = self.read(addr, n)
        i = b.find(b"\0")
        return (b if i < 0 else b[:i]).decode("utf-8", "replace")

    # ------------------------------------------------------------ regions
    def regions(self, private_only=True, max_size=0x40000000):
        """(base, size) of readable committed regions."""
        out = []
        a = 0x10000
        m = MBI()
        while kernel32.VirtualQueryEx(self.h, ctypes.c_void_p(a), ctypes.byref(m), ctypes.sizeof(m)):
            if (m.State == MEM_COMMIT and (not private_only or m.Type == MEM_PRIVATE)
                    and m.Protect & (PAGE_READWRITE | PAGE_EXECUTE_READWRITE | PAGE_WRITECOPY)
                    and not m.Protect & PAGE_GUARD and m.RegionSize <= max_size):
                out.append((m.BaseAddress, m.RegionSize))
            nxt = m.BaseAddress + m.RegionSize
            if nxt <= a or nxt >= 0x7fffffffffff:
                break
            a = nxt
        return out

    def find_all(self, pattern, align=8, regions=None, limit=100000):
        """Addresses where `pattern` (bytes) starts, `align`-aligned."""
        out = []
        for base, size in regions if regions is not None else self.regions():
            data = self.read(base, size)
            i = data.find(pattern)
            while i >= 0:
                if (base + i) % align == 0:
                    out.append(base + i)
                    if len(out) >= limit:
                        return out
                i = data.find(pattern, i + 1)
        return out
