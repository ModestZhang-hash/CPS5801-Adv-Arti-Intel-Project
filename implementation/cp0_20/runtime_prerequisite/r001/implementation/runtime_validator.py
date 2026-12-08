"""Validate exact installed closure and SDK imports without client creation."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any


SDK_PROBE = r"""
import importlib.metadata,json,os
for name in list(os.environ):
 if name.upper() in {'OPENAI_API_KEY','OPENAI_ORG_ID','OPENAI_PROJECT_ID'} or 'TOKEN' in name.upper() or 'AUTHORIZATION' in name.upper(): os.environ.pop(name,None)
import openai,httpx,pydantic,jiter,anyio,distro,sniffio,tqdm,typing_extensions
from openai import OpenAI
print(json.dumps({'openai_version':openai.__version__,'openai_class_imported':OpenAI.__name__=='OpenAI','imports_pass':True}))
"""


def compare_distribution_sets(expected: dict[str, str], actual: dict[str, str]) -> dict[str, Any]:
    missing = sorted(set(expected) - set(actual))
    extra = sorted(set(actual) - set(expected))
    wrong = sorted(name for name in set(expected) & set(actual) if expected[name] != actual[name])
    return {"pass": not missing and not extra and not wrong, "missing": missing, "extra": extra, "wrong_version": wrong}


def probe_sdk(python: Path, environment: dict[str, str]) -> dict[str, Any]:
    process = subprocess.run([str(python), "-c", SDK_PROBE], capture_output=True, text=True, env=environment, check=False)
    if process.returncode:
        return {"pass": False, "stderr": process.stderr.strip(), "exit_code": process.returncode}
    result = json.loads(process.stdout)
    result["pass"] = result.get("openai_version") == "2.48.0" and result.get("imports_pass") is True
    result["api_calls"] = 0
    return result
