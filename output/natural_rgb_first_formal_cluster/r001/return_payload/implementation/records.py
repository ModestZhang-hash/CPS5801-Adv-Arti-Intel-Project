"""Secret-safe append-only record persistence."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any


class SecretError(ValueError):
    pass


SECRET_KEYS = {"api_key", "authorization", "proxy_authorization", "cookie", "set_cookie", "access_token", "bearer_token"}


def assert_no_secrets(value: Any) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            if str(key).casefold().replace("-", "_") in SECRET_KEYS:
                raise SecretError("secret field prohibited")
            assert_no_secrets(child)
    elif isinstance(value, list):
        for child in value:
            assert_no_secrets(child)
    elif isinstance(value, str) and re.search(r"(?i)\bbearer\s+\S+|\bsk-[A-Za-z0-9_-]{8,}", value):
        raise SecretError("credential-shaped content prohibited")


class AppendOnlyStore:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def write_json(self, relative_path: str, value: Any) -> Path:
        assert_no_secrets(value)
        target = (self.root / relative_path).resolve()
        if self.root not in target.parents:
            raise ValueError("path escapes append-only root")
        target.parent.mkdir(parents=True, exist_ok=True)
        data = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
        with target.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(data)
        return target

    def append_jsonl(self, relative_path: str, value: Any) -> Path:
        assert_no_secrets(value)
        target = (self.root / relative_path).resolve()
        if self.root not in target.parents:
            raise ValueError("path escapes append-only root")
        target.parent.mkdir(parents=True, exist_ok=True)
        data = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
        with target.open("a", encoding="utf-8", newline="\n") as stream:
            stream.write(data)
        return target
