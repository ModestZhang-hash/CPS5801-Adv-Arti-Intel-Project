import hashlib
import json
from pathlib import Path


def canonical_json_bytes(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_new_bytes(path: Path, data: bytes, allowed_root: Path) -> None:
    resolved_root = allowed_root.resolve()
    resolved_path = path.resolve()
    if resolved_path != resolved_root and resolved_root not in resolved_path.parents:
        raise ValueError(f"WRITE_OUTSIDE_ALLOWED_ROOT:{resolved_path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(data)


def assert_utf8_lf(data: bytes) -> None:
    if data.startswith(b"\xef\xbb\xbf"):
        raise ValueError("UTF8_BOM_FORBIDDEN")
    if b"\r" in data:
        raise ValueError("CR_FORBIDDEN")
    if b"\x00" in data:
        raise ValueError("NUL_FORBIDDEN")
    try:
        data.decode("utf-8", errors="strict")
    except UnicodeDecodeError as error:
        raise ValueError("INVALID_UTF8") from error
    if not data.endswith(b"\n") or data.endswith(b"\n\n"):
        raise ValueError("EXACTLY_ONE_TRAILING_LF_REQUIRED")

