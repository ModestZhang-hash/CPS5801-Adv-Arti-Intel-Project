from __future__ import annotations

import hashlib
import json
from pathlib import Path


TOKENIZER_FILES = ("config.json", "special_tokens_map.json", "tokenizer.json", "tokenizer_config.json")
PUNKT_FILES = ("abbrev_types.txt", "collocations.tab", "ortho_context.tab", "sent_starters.txt")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _inventory_identity(root: Path, names: tuple[str, ...]) -> str:
    rows = [{"byte_count": (root / name).stat().st_size, "relative_path": name, "sha256": _sha256(root / name)} for name in sorted(names)]
    data = json.dumps(rows, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def verify_resources(package_root: Path) -> dict[str, object]:
    registry = json.loads((package_root / "RESOURCE_AND_INPUT_REGISTRY.json").read_text(encoding="utf-8"))
    tokenizer_root = package_root / "resources/tokenizer"
    punkt_root = package_root / "resources/nltk_data/tokenizers/punkt_tab/english"
    tokenizer_identity = _inventory_identity(tokenizer_root, TOKENIZER_FILES)
    punkt_identity = _inventory_identity(punkt_root, PUNKT_FILES)
    if tokenizer_identity != registry["tokenizer"]["snapshot_inventory_sha256"]:
        raise RuntimeError("modified tokenizer file is blocked")
    if punkt_identity != registry["nltk"]["punkt_english_resource_inventory_sha256"]:
        raise RuntimeError("modified NLTK resource file is blocked")
    return {"punkt_file_count": 4, "punkt_inventory_sha256": punkt_identity, "status": "PASS", "tokenizer_file_count": 4, "tokenizer_inventory_sha256": tokenizer_identity}


def load_frozen_tokenizer(package_root: Path):
    verify_resources(package_root)
    from transformers import AutoTokenizer
    tokenizer = AutoTokenizer.from_pretrained(package_root / "resources/tokenizer", local_files_only=True, trust_remote_code=False, use_fast=True)
    if not tokenizer.is_fast:
        raise RuntimeError("frozen tokenizer is not fast")
    return tokenizer


def load_rgb_segmenter(package_root: Path):
    verify_resources(package_root)
    import nltk
    from nltk.tokenize.punkt import PunktTokenizer
    nltk.data.path[:] = [str(package_root / "resources/nltk_data")]
    return PunktTokenizer("english")
