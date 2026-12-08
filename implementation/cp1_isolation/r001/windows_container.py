"""Windows AppContainer launcher: no inherited handles, environment or network.

The controller remains trusted. Each slot has a distinct package SID and inbox.
No fallback to an ordinary process is permitted.
"""
from __future__ import annotations

import ctypes as C
from ctypes import wintypes as W
import json
import os
from pathlib import Path
import subprocess


class IsolationError(RuntimeError):
    pass


class STARTUPINFO(C.Structure):
    _fields_ = [("cb", W.DWORD), ("lpReserved", W.LPWSTR), ("lpDesktop", W.LPWSTR),
                ("lpTitle", W.LPWSTR), ("dwX", W.DWORD), ("dwY", W.DWORD),
                ("dwXSize", W.DWORD), ("dwYSize", W.DWORD),
                ("dwXCountChars", W.DWORD), ("dwYCountChars", W.DWORD),
                ("dwFillAttribute", W.DWORD), ("dwFlags", W.DWORD),
                ("wShowWindow", W.WORD), ("cbReserved2", W.WORD),
                ("lpReserved2", C.c_void_p), ("hStdInput", W.HANDLE),
                ("hStdOutput", W.HANDLE), ("hStdError", W.HANDLE)]


class STARTUPINFOEX(C.Structure):
    _fields_ = [("StartupInfo", STARTUPINFO), ("lpAttributeList", C.c_void_p)]


class PROCESS_INFORMATION(C.Structure):
    _fields_ = [("hProcess", W.HANDLE), ("hThread", W.HANDLE),
                ("dwProcessId", W.DWORD), ("dwThreadId", W.DWORD)]


class SECURITY_CAPABILITIES(C.Structure):
    _fields_ = [("AppContainerSid", C.c_void_p), ("Capabilities", C.c_void_p),
                ("CapabilityCount", W.DWORD), ("Reserved", W.DWORD)]


def api():
    if os.name != "nt":
        raise IsolationError("Windows AppContainer is required")
    k = C.WinDLL("kernel32", use_last_error=True)
    u = C.WinDLL("userenv", use_last_error=True)
    a = C.WinDLL("advapi32", use_last_error=True)
    u.CreateAppContainerProfile.argtypes = [W.LPCWSTR, W.LPCWSTR, W.LPCWSTR, C.c_void_p, W.DWORD, C.POINTER(C.c_void_p)]
    u.CreateAppContainerProfile.restype = C.c_long
    u.DeriveAppContainerSidFromAppContainerName.argtypes = [W.LPCWSTR, C.POINTER(C.c_void_p)]
    u.DeriveAppContainerSidFromAppContainerName.restype = C.c_long
    a.ConvertSidToStringSidW.argtypes = [C.c_void_p, C.POINTER(W.LPWSTR)]
    a.ConvertSidToStringSidW.restype = W.BOOL
    a.FreeSid.argtypes = [C.c_void_p]
    k.LocalFree.argtypes = [C.c_void_p]
    k.InitializeProcThreadAttributeList.argtypes = [C.c_void_p, W.DWORD, W.DWORD, C.POINTER(C.c_size_t)]
    k.UpdateProcThreadAttribute.argtypes = [C.c_void_p, W.DWORD, C.c_size_t, C.c_void_p, C.c_size_t, C.c_void_p, C.c_void_p]
    k.DeleteProcThreadAttributeList.argtypes = [C.c_void_p]
    k.CreateProcessW.argtypes = [W.LPCWSTR, W.LPWSTR, C.c_void_p, C.c_void_p, W.BOOL, W.DWORD,
                                 C.c_void_p, W.LPCWSTR, C.POINTER(STARTUPINFOEX), C.POINTER(PROCESS_INFORMATION)]
    k.CreateProcessW.restype = W.BOOL
    k.WaitForSingleObject.argtypes = [W.HANDLE, W.DWORD]
    k.GetExitCodeProcess.argtypes = [W.HANDLE, C.POINTER(W.DWORD)]
    k.CloseHandle.argtypes = [W.HANDLE]
    k.TerminateProcess.argtypes = [W.HANDLE, W.UINT]
    return k, u, a


def package_sid(name: str, create: bool = False) -> str:
    k, u, a = api()
    ptr = C.c_void_p()
    if create:
        hr = u.CreateAppContainerProfile(name, name, "CP1 offline isolation boundary", None, 0, C.byref(ptr))
        if hr not in (0, C.c_long(0x800700B7).value):
            raise IsolationError(f"CreateAppContainerProfile HRESULT {hr & 0xffffffff:08x}")
    if not ptr.value:
        hr = u.DeriveAppContainerSidFromAppContainerName(name, C.byref(ptr))
        if hr:
            raise IsolationError(f"DeriveAppContainerSid HRESULT {hr & 0xffffffff:08x}")
    text = W.LPWSTR()
    try:
        if not a.ConvertSidToStringSidW(ptr, C.byref(text)):
            raise C.WinError(C.get_last_error())
        return text.value
    finally:
        if text:
            k.LocalFree(C.cast(text, C.c_void_p))
        a.FreeSid(ptr)


def grant(path: Path, sid: str, write: bool = False) -> None:
    """Add rights only to dedicated capsule paths; existing research ACLs stay intact."""
    rights = "(OI)(CI)(M)" if write else "(OI)(CI)(RX)"
    command = ["icacls", str(path), "/grant", f"*{sid}:{rights}"]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode:
        raise IsolationError("AppContainer ACL grant failed: " + str(path))
    if write:
        owner = subprocess.check_output(["whoami"], text=True).strip()
        # The new directory's owner needs WRITE_OWNER to set its low label.
        result = subprocess.run(["icacls", str(path), "/grant", f"{owner}:(OI)(CI)(F)"], capture_output=True)
        if result.returncode:
            raise IsolationError("Output owner permission setup failed")
        result = subprocess.run(["icacls", str(path), "/setintegritylevel", "(OI)(CI)L"], capture_output=True)
        if result.returncode:
            raise IsolationError("Low-integrity output label failed: " + result.stderr.decode(errors="replace"))


def security_descriptor(path: Path) -> str:
    """Stable SID-based owner/group/DACL/integrity fingerprint, no ACL changes."""
    k, u, a = api()
    a.GetFileSecurityW.argtypes = [W.LPCWSTR, W.DWORD, C.c_void_p, W.DWORD, C.POINTER(W.DWORD)]
    a.ConvertSecurityDescriptorToStringSecurityDescriptorW.argtypes = [C.c_void_p, W.DWORD, W.DWORD, C.POINTER(W.LPWSTR), C.c_void_p]
    needed = W.DWORD()
    information = 1 | 2 | 4 | 16
    a.GetFileSecurityW(str(path), information, None, 0, C.byref(needed))
    if not needed.value:
        raise C.WinError(C.get_last_error())
    data = C.create_string_buffer(needed.value)
    if not a.GetFileSecurityW(str(path), information, data, needed, C.byref(needed)):
        raise C.WinError(C.get_last_error())
    value = W.LPWSTR()
    if not a.ConvertSecurityDescriptorToStringSecurityDescriptorW(data, 1, information, C.byref(value), None):
        raise C.WinError(C.get_last_error())
    try:
        return value.value
    finally:
        k.LocalFree(C.cast(value, C.c_void_p))


def launch(name: str, executable: Path, args: list[str], cwd: Path, timeout_ms: int = 45000) -> dict:
    k, u, a = api()
    ptr = C.c_void_p()
    hr = u.DeriveAppContainerSidFromAppContainerName(name, C.byref(ptr))
    if hr:
        raise IsolationError("Missing AppContainer SID")
    size = C.c_size_t()
    k.InitializeProcThreadAttributeList(None, 1, 0, C.byref(size))
    attrs = C.create_string_buffer(size.value)
    initialized = False
    pi = PROCESS_INFORMATION()
    clean_env = {"SystemRoot": os.environ.get("SystemRoot", r"C:\Windows"),
                 "WINDIR": os.environ.get("SystemRoot", r"C:\Windows"),
                 "PATH": str(executable.parent), "TEMP": str(cwd / "outbox"),
                 "TMP": str(cwd / "outbox"), "USERPROFILE": str(cwd),
                 "LOCALAPPDATA": str(cwd / "outbox"), "APPDATA": str(cwd / "outbox")}
    env = C.create_unicode_buffer("\0".join(key + "=" + value for key, value in sorted(clean_env.items(), key=lambda x:x[0].upper())) + "\0\0")
    try:
        if not k.InitializeProcThreadAttributeList(attrs, 1, 0, C.byref(size)):
            raise C.WinError(C.get_last_error())
        initialized = True
        caps = SECURITY_CAPABILITIES(ptr, None, 0, 0)
        if not k.UpdateProcThreadAttribute(attrs, 0, 0x20009, C.byref(caps), C.sizeof(caps), None, None):
            raise C.WinError(C.get_last_error())
        si = STARTUPINFOEX()
        si.StartupInfo.cb = C.sizeof(si)
        si.lpAttributeList = C.cast(attrs, C.c_void_p)
        command = C.create_unicode_buffer(subprocess.list2cmdline([str(executable), *args]))
        # Explicit application, Unicode clean environment, no handles, no window.
        flags = 0x00080000 | 0x00000400 | 0x08000000
        if not k.CreateProcessW(str(executable), command, None, None, False, flags,
                                C.cast(env, C.c_void_p), str(cwd), C.byref(si), C.byref(pi)):
            raise C.WinError(C.get_last_error())
        wait = k.WaitForSingleObject(pi.hProcess, timeout_ms)
        if wait != 0:
            k.TerminateProcess(pi.hProcess, 124)
            k.WaitForSingleObject(pi.hProcess, 5000)
            raise IsolationError(f"AppContainer process timed out or wait failed: {wait}")
        code = W.DWORD()
        if not k.GetExitCodeProcess(pi.hProcess, C.byref(code)):
            raise C.WinError(C.get_last_error())
        return {"pid": pi.dwProcessId, "exit_code": code.value, "appcontainer_name": name,
                "network_capabilities": [], "inherited_handles": False,
                "environment_keys": sorted(clean_env)}
    finally:
        if pi.hThread:
            k.CloseHandle(pi.hThread)
        if pi.hProcess:
            k.CloseHandle(pi.hProcess)
        if initialized:
            k.DeleteProcThreadAttributeList(attrs)
        a.FreeSid(ptr)
