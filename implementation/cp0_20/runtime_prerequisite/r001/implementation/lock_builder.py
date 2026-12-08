"""Generate a fully pinned, hash-required requirements lock."""

from __future__ import annotations

from typing import Any

from common import normalize_name


def build_hash_pinned_lock(entries: list[dict[str, Any]]) -> str:
    lines = []
    seen = set()
    for item in sorted(entries, key=lambda entry: normalize_name(entry["normalized_name"])):
        name = normalize_name(item["normalized_name"])
        if name in seen:
            raise ValueError(f"duplicate lock distribution: {name}")
        seen.add(name)
        version = str(item["version"])
        digest = str(item["wheel_sha256"])
        if len(digest) != 64 or any(ch not in "0123456789abcdef" for ch in digest):
            raise ValueError(f"invalid SHA-256 for {name}")
        if any(token in name + version for token in ("@", "[", "]", "://")):
            raise ValueError(f"URL, path, or extras prohibited: {name}")
        lines.append(f"{name}=={version} --hash=sha256:{digest}")
    return "\n".join(lines) + "\n"
