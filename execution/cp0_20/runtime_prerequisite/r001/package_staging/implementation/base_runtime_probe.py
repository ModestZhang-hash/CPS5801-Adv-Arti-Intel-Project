"""Exact CPython 3.13.14 Windows AMD64 base gate."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from common import sha256_file


PROBE = r"""
import ensurepip,json,platform,struct,sys,sysconfig,venv
print(json.dumps({
 "implementation_name":sys.implementation.name,
 "version_info":list(sys.version_info[:5]),
 "sys_version":sys.version,
 "platform_system":platform.system(),
 "platform_machine":platform.machine(),
 "pointer_size_bits":struct.calcsize('P')*8,
 "sysconfig_platform":sysconfig.get_platform(),
 "py_gil_disabled":sysconfig.get_config_var('Py_GIL_DISABLED'),
 "free_threaded":bool(sysconfig.get_config_var('Py_GIL_DISABLED')),
 "venv_available":True,
 "ensurepip_available":True,
 "ensurepip_version":ensurepip.version(),
}))
"""


def probe_interpreter(executable: Path) -> dict[str, object]:
    executable = Path(executable).resolve()
    process = subprocess.run([str(executable), "-c", PROBE], capture_output=True, text=True, check=False)
    if process.returncode:
        raise RuntimeError(process.stderr.strip())
    result = json.loads(process.stdout)
    result["absolute_python_executable"] = str(executable)
    result["python_executable_sha256"] = sha256_file(executable)
    result["exact_gate_pass"] = (
        result["implementation_name"] == "cpython"
        and result["version_info"][:3] == [3, 13, 14]
        and result["platform_system"] == "Windows"
        and str(result["platform_machine"]).upper() in {"AMD64", "X86_64"}
        and result["pointer_size_bits"] == 64
        and result["free_threaded"] is False
        and result["venv_available"] is True
        and result["ensurepip_available"] is True
    )
    return result
