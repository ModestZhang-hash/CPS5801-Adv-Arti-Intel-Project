"""Provision only the isolated runtime; never copy review or raw dataset material."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
import shutil
import sys
import zipfile
from windows_container import package_sid, grant, launch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
RUNTIME = ROOT / "runtime/cp1_isolation/r001_container"
REPORTS = ROOT / "outputs/cp1_isolation/r001"


def provision(create_profiles=True):
    RUNTIME.mkdir(parents=True, exist_ok=True)
    REPORTS.mkdir(parents=True, exist_ok=True)
    python = RUNTIME / "python"
    python.mkdir(exist_ok=True)
    source = Path(sys.executable).parent
    for name in ("python.exe", "python3.dll", "python313.dll", "vcruntime140.dll", "vcruntime140_1.dll"):
        shutil.copy2(source / name, python / name)
    shutil.copytree(source / "DLLs", python / "DLLs", dirs_exist_ok=True)
    with zipfile.ZipFile(python / "python313.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted((source / "Lib").rglob("*.py")):
            relative = path.relative_to(source / "Lib")
            if not {"site-packages", "test", "tests", "idlelib", "tkinter", "ensurepip", "__pycache__"} & set(relative.parts):
                archive.write(path, relative.as_posix())
    (python / "python313._pth").write_text("python313.zip\nDLLs\n.\n", encoding="utf-8")
    code = RUNTIME / "code"
    code.mkdir(exist_ok=True)
    worker = code / "probe.py"
    worker.write_text('''import ctypes, json, os, sys
from pathlib import Path
from ctypes import wintypes as W
a=ctypes.WinDLL("advapi32",use_last_error=True)
k=ctypes.WinDLL("kernel32",use_last_error=True)
k.GetCurrentProcess.restype=W.HANDLE
a.OpenProcessToken.argtypes=[W.HANDLE,W.DWORD,ctypes.POINTER(W.HANDLE)]
a.GetTokenInformation.argtypes=[W.HANDLE,ctypes.c_int,ctypes.c_void_p,W.DWORD,ctypes.POINTER(W.DWORD)]
h=W.HANDLE()
if not a.OpenProcessToken(k.GetCurrentProcess(),8,ctypes.byref(h)): raise ctypes.WinError(ctypes.get_last_error())
flag=W.DWORD();size=W.DWORD()
if not a.GetTokenInformation(h,29,ctypes.byref(flag),4,ctypes.byref(size)): raise ctypes.WinError(ctypes.get_last_error())
k.CloseHandle.argtypes=[W.HANDLE];k.CloseHandle(h)
Path(sys.argv[1]).write_text(json.dumps({"is_appcontainer":bool(flag.value),"environment_keys":sorted(os.environ),"python":sys.executable}),encoding="utf-8")
''', encoding="utf-8")
    config = {"version": "cp1-isolation-v1", "runtime": str(RUNTIME), "slots": []}
    for number in range(1, 4):
        name = f"cp1.boundary.01a101b5.r001.slot{number}"
        sid = package_sid(name, create=create_profiles)
        slot = RUNTIME / "slots" / f"slot{number}"
        inbox, outbox = slot / "inbox", slot / "outbox"
        inbox.mkdir(parents=True, exist_ok=True)
        outbox.mkdir(exist_ok=True)
        for path in (python, code, slot, inbox):
            grant(path, sid)
        grant(outbox, sid, write=True)
        config["slots"].append({"name": name, "sid": sid, "inbox": str(inbox), "outbox": str(outbox)})
        output = outbox / "bootstrap_probe.json"
        run = launch(name, python / "python.exe", ["-I", "-B", str(worker), str(output)], slot)
        print(json.dumps({"slot": number, "launch": run, "result": json.loads(output.read_text()) if output.exists() else None}))
        if run["exit_code"] != 0 or not output.exists() or not json.loads(output.read_text())["is_appcontainer"]:
            raise RuntimeError("AppContainer interpreter verification failed")
    (REPORTS / "container_config.json").write_text(json.dumps(config, indent=2), encoding="utf-8")
    return config


if __name__ == "__main__":
    if "--profiles-only" in sys.argv:
        for number in range(1, 4):
            print(package_sid(f"cp1.boundary.01a101b5.r001.slot{number}", create=True))
    else:
        provision(create_profiles="--use-existing-profiles" not in sys.argv)
