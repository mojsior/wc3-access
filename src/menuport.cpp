// WC3 Access, menu port helper. Built as winmm.dll and placed next to BlizzardBrowser.exe (the
// Chromium/CEF program that draws Warcraft III's menus). Every winmm export is forwarded to the
// system DLL. In the browser's main process (no --type= switch) it appends
// --remote-debugging-port=<9300+uid> to the command line before Chromium reads it, so the menu
// page can be reached over the DevTools protocol on 127.0.0.1. That is all it does: reading,
// speech and keys are in "WC3 Access.exe", which runs outside the game.
#include <windows.h>
#include <winternl.h>
#include <share.h>
#include <stdint.h>
#include <stdio.h>
#include <wchar.h>
#include "winmm_exports.h"

static wchar_t g_logPath[MAX_PATH];
static int g_port = 0;

static void Log(const wchar_t* fmt, ...) {
    if (!g_logPath[0]) return;
    FILE* f = _wfsopen(g_logPath, L"a, ccs=UTF-8", _SH_DENYNO);
    if (!f) return;
    SYSTEMTIME t; GetLocalTime(&t);
    fwprintf(f, L"%02d:%02d:%02d.%03d [%lu] ", t.wHour, t.wMinute, t.wSecond, t.wMilliseconds, GetCurrentProcessId());
    va_list a; va_start(a, fmt); vfwprintf(f, fmt, a); va_end(a);
    fputwc(L'\n', f);
    fclose(f);
}

static void InitLog() {
    wchar_t dir[MAX_PATH];
    if (!GetEnvironmentVariableW(L"LOCALAPPDATA", dir, MAX_PATH)) return;
    wcscat_s(dir, L"\\WC3 Access");
    CreateDirectoryW(dir, nullptr);
    swprintf_s(g_logPath, L"%s\\menuport.log", dir);
}

// kernelbase!GetCommandLineW is "mov rax,[rip+disp32]; ret": it returns the Buffer of a cached
// UNICODE_STRING. Point that Buffer (and the PEB copy) at a longer string.
static bool ReplaceCommandLine(const wchar_t* oldCl, wchar_t* newCl) {
    BYTE* f = (BYTE*)GetProcAddress(GetModuleHandleW(L"kernelbase.dll"), "GetCommandLineW");
    if (!f || f[0] != 0x48 || f[1] != 0x8B || f[2] != 0x05 || f[7] != 0xC3) {
        Log(L"GetCommandLineW has unexpected bytes; debugging port not enabled");
        return false;
    }
    wchar_t** bufField = (wchar_t**)(f + 7 + *(int32_t*)(f + 3));
    if (*bufField != oldCl) { Log(L"GetCommandLineW global does not match; skipped"); return false; }
    UNICODE_STRING* us = (UNICODE_STRING*)((BYTE*)bufField - offsetof(UNICODE_STRING, Buffer));
    USHORT bytes = (USHORT)(wcslen(newCl) * sizeof(wchar_t));
    DWORD old;
    VirtualProtect(us, sizeof(*us), PAGE_READWRITE, &old);
    bool lengthOk = us->Length == wcslen(oldCl) * sizeof(wchar_t);
    us->Buffer = newCl;
    if (lengthOk) { us->Length = bytes; us->MaximumLength = bytes + sizeof(wchar_t); }
    VirtualProtect(us, sizeof(*us), old, &old);

    PEB* peb = NtCurrentTeb()->ProcessEnvironmentBlock;
    UNICODE_STRING& pc = peb->ProcessParameters->CommandLine;
    pc.Buffer = newCl; pc.Length = bytes; pc.MaximumLength = bytes + sizeof(wchar_t);
    return true;
}

static void EnableDevTools() {
    const wchar_t* cl = GetCommandLineW();
    if (wcsstr(cl, L"--type=")) return;          // CEF child process (gpu, renderer, utility)
    if (!wcsstr(cl, L"--client=")) return;        // not started by Warcraft III
    if (wcsstr(cl, L"--remote-debugging-port")) return;
    int uid = 0;
    if (const wchar_t* u = wcsstr(cl, L"--uid=")) uid = _wtoi(u + 6);
    int port = 9300 + uid;
    size_t n = wcslen(cl) + 64;
    wchar_t* nc = (wchar_t*)HeapAlloc(GetProcessHeap(), 0, n * sizeof(wchar_t)); // kept for process life
    if (!nc) return;
    swprintf_s(nc, n, L"%s --remote-debugging-port=%d", cl, port);
    if (ReplaceCommandLine(cl, nc)) {
        g_port = port;
        Log(L"host uid=%d: DevTools on 127.0.0.1:%d", uid, port);
    }
}

BOOL WINAPI DllMain(HINSTANCE inst, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(inst);
        InitLog();
        EnableDevTools();
    }
    return TRUE;
}
