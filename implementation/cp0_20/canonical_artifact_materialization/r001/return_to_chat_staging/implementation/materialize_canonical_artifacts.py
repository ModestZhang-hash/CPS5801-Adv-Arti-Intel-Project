"""Fail-closed canonical JSON materialization for the CP0-20 r001 artifacts."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any


def canonical_json_bytes(value: Any) -> bytes:
    """Return the contract's canonical JSON representation."""
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def _reject_constant(value: str) -> None:
    raise ValueError(f"non-finite JSON constant prohibited: {value}")


def load_json(path: Path) -> Any:
    raw = Path(path).read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        raise ValueError(f"UTF-8 BOM prohibited: {path}")
    return json.loads(raw.decode("utf-8"), parse_constant=_reject_constant)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def render_and_verify_payloads(bundle_path: Path, expected_path: Path) -> dict[str, bytes]:
    """Render every normative payload and compare it with the frozen identities."""
    bundle = load_json(Path(bundle_path))
    expected = load_json(Path(expected_path))
    payloads = bundle.get("payloads")
    identities = expected.get("artifacts")
    if not isinstance(payloads, dict) or not isinstance(identities, dict):
        raise ValueError("payload or expected-artifact mapping missing")
    if set(payloads) != set(identities) or len(payloads) != 12:
        raise ValueError("expected identity mismatch: filename set is not the frozen 12")

    rendered: dict[str, bytes] = {}
    for filename, payload in payloads.items():
        if Path(filename).name != filename or not filename.endswith(".json"):
            raise ValueError(f"unsafe artifact filename: {filename}")
        data = canonical_json_bytes(payload)
        identity = identities[filename]
        actual_size = len(data)
        actual_hash = sha256_bytes(data)
        if actual_size != identity.get("byte_count") or actual_hash != identity.get("sha256"):
            raise ValueError(
                f"expected identity mismatch: {filename}: "
                f"actual=({actual_size},{actual_hash}) expected="
                f"({identity.get('byte_count')},{identity.get('sha256')})"
            )
        rendered[filename] = data
    return rendered


def materialize_to_directory(bundle_path: Path, expected_path: Path, destination: Path) -> dict[str, Any]:
    """Stage, reverify, then atomically finalize the 12 artifacts and sidecars."""
    destination = Path(destination)
    if destination.exists():
        raise FileExistsError(f"append-only destination already exists: {destination}")

    # Complete every identity check before creating the destination or staging tree.
    rendered = render_and_verify_payloads(Path(bundle_path), Path(expected_path))
    destination.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{destination.name}.staging-", dir=destination.parent))
    try:
        for filename, data in rendered.items():
            (staging / filename).write_bytes(data)
            digest = sha256_bytes(data)
            (staging / f"{filename}.sha256").write_bytes(f"{digest}  {filename}\n".encode("ascii"))

        for filename, data in rendered.items():
            if (staging / filename).read_bytes() != data:
                raise OSError(f"staging byte verification failed: {filename}")
            expected_sidecar = f"{sha256_bytes(data)}  {filename}\n".encode("ascii")
            if (staging / f"{filename}.sha256").read_bytes() != expected_sidecar:
                raise OSError(f"staging sidecar verification failed: {filename}")
        os.replace(staging, destination)
    except Exception:
        if staging.exists():
            shutil.rmtree(staging)
        raise

    return {
        "pass": True,
        "artifact_count": len(rendered),
        "sidecar_count": len(rendered),
        "destination": str(destination),
        "filenames": list(rendered),
    }
