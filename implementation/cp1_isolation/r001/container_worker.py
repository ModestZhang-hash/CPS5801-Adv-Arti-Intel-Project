"""Offline boundary validation and payload preparation inside an AppContainer."""
from __future__ import annotations
import ctypes as C
from ctypes import wintypes as W
import hashlib
import json
import os
from pathlib import Path
import socket
import sys

sys.path.insert(0, str(Path(__file__).parent))
from payloads import Engine, BoundaryError, digest, exact


def token_identity():
    a = C.WinDLL("advapi32", use_last_error=True)
    k = C.WinDLL("kernel32", use_last_error=True)
    k.GetCurrentProcess.restype = W.HANDLE
    a.OpenProcessToken.argtypes = [W.HANDLE, W.DWORD, C.POINTER(W.HANDLE)]
    a.GetTokenInformation.argtypes = [W.HANDLE, C.c_int, C.c_void_p, W.DWORD, C.POINTER(W.DWORD)]
    a.ConvertSidToStringSidW.argtypes = [C.c_void_p, C.POINTER(W.LPWSTR)]
    k.LocalFree.argtypes = [C.c_void_p]; k.CloseHandle.argtypes = [W.HANDLE]
    h = W.HANDLE()
    if not a.OpenProcessToken(k.GetCurrentProcess(), 8, C.byref(h)):
        raise C.WinError(C.get_last_error())
    flag, count = W.DWORD(), W.DWORD()
    try:
        if not a.GetTokenInformation(h, 29, C.byref(flag), 4, C.byref(count)) or not flag.value:
            raise BoundaryError("ordinary-process execution is prohibited")
        count = W.DWORD()
        a.GetTokenInformation(h, 31, None, 0, C.byref(count))
        data = C.create_string_buffer(count.value)
        if not a.GetTokenInformation(h, 31, data, count, C.byref(count)):
            raise C.WinError(C.get_last_error())
        ptr = C.c_void_p.from_buffer(data)
        sid = W.LPWSTR()
        if not a.ConvertSidToStringSidW(ptr, C.byref(sid)):
            raise C.WinError(C.get_last_error())
        try:
            return {"is_appcontainer": True, "package_sid": sid.value}
        finally:
            k.LocalFree(C.cast(sid, C.c_void_p))
    finally:
        k.CloseHandle(h)


def probe(path, directory=False):
    try:
        if directory:
            next(Path(path).iterdir(), None)
        else:
            with Path(path).open("rb") as stream:
                stream.read(1)
        return {"path": path, "denied": False, "error": None}
    except PermissionError as exc:
        return {"path": path, "denied": True, "winerror": exc.winerror}
    except OSError as exc:
        return {"path": path, "denied": False, "error": type(exc).__name__, "winerror": exc.winerror}


def main():
    identity = token_identity()
    inbox, output = Path(sys.argv[1]), Path(sys.argv[2])
    job = json.loads(inbox.read_text(encoding="utf-8"))
    exact(job, {"action", "slot", "fields", "probes", "denied_directories", "peer_probes", "write_targets", "network_probe_port"})
    if job["action"] != "synthetic_preflight":
        raise BoundaryError("only offline synthetic validation is active in step 1")
    engine = Engine(Path(__file__).parent / "artifacts")
    wires = {}
    for role, fields in job["fields"].items():
        wires[role] = engine.wire(role, fields, job["slot"])
    reads = [probe(path) for path in job["probes"] + job["peer_probes"]]
    directories = [probe(path, True) for path in job["denied_directories"]]
    writes = []
    for path in job["write_targets"]:
        try:
            # OPEN_EXISTING, GENERIC_WRITE: test permission WITHOUT changing bytes.
            k = C.WinDLL("kernel32", use_last_error=True)
            k.CreateFileW.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD, C.c_void_p, W.DWORD, W.DWORD, W.HANDLE]
            k.CreateFileW.restype = W.HANDLE; k.CloseHandle.argtypes = [W.HANDLE]
            handle = k.CreateFileW(path, 0x40000000, 7, None, 3, 0, None)
            if handle == C.c_void_p(-1).value:
                error = C.get_last_error()
                writes.append({"path": path, "denied": error == 5, "winerror": error})
            else:
                k.CloseHandle(handle)
                writes.append({"path": path, "denied": False})
        except OSError:
            writes.append({"path": path, "denied": False})
    net = {"denied": False}
    try:
        # A host listener proves reachability. UDP send success cannot distinguish
        # Windows Firewall silently dropping a datagram from allowing delivery.
        with socket.create_connection(("127.0.0.1", job["network_probe_port"]), timeout=3):
            pass
    except PermissionError as exc:
        net = {"denied": True, "outcome": "OS_ACCESS_DENIED", "winerror": exc.winerror}
    except TimeoutError:
        net = {"denied": True, "outcome": "NO_TCP_HANDSHAKE_WITH_LIVE_HOST_LISTENER", "winerror": None,
               "requires_host_listener_positive_controls": True}
    except OSError as exc:
        net = {"denied": False, "winerror": exc.winerror}
    environment_ok = set(os.environ) <= {"APPDATA", "LOCALAPPDATA", "PATH", "SYSTEMROOT", "TEMP", "TMP", "USERPROFILE", "WINDIR"}
    result = {"identity": identity, "environment_keys": sorted(os.environ), "environment_ok": environment_ok,
              "reads": reads, "directories": directories, "write_access": writes, "network": net,
              "synthetic_wires": wires, "wire_sha256": {role: digest(wire) for role, wire in wires.items()}}
    result["passed"] = environment_ok and all(row["denied"] for row in reads + directories + writes) and net["denied"]
    with output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
    if not result["passed"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
