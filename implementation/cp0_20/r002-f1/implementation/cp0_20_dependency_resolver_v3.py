import hashlib
import json
from pathlib import Path

from cp0_20_equivalence import canonical_bundle_identity


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def verify_sidecar(path, sidecar=None):
    path = Path(path)
    sidecar = Path(sidecar) if sidecar else Path(str(path) + ".sha256")
    if not path.is_file() or not sidecar.is_file():
        raise ValueError(f"sidecar evidence missing for {path}")
    parts = sidecar.read_text(encoding="utf-8-sig").strip().split()
    if not parts or len(parts[0]) != 64:
        raise ValueError(f"sidecar format invalid for {path}")
    actual = sha256_file(path)
    if actual.lower() != parts[0].lower():
        raise ValueError(f"sidecar hash mismatch for {path}")
    return {
        "absolute_path": str(path.resolve()),
        "byte_count": path.stat().st_size,
        "sha256": actual,
        "sidecar_path": str(sidecar.resolve()),
    }


def member_record(path, authority_root, relative_path=None, require_sidecar=True):
    path = Path(path)
    if require_sidecar:
        evidence = verify_sidecar(path)
    else:
        if not path.is_file():
            raise ValueError(f"artifact missing: {path}")
        evidence = {
            "absolute_path": str(path.resolve()),
            "byte_count": path.stat().st_size,
            "sha256": sha256_file(path),
            "sidecar_path": None,
        }
    evidence["relative_path"] = relative_path or path.relative_to(Path(authority_root)).as_posix()
    return evidence


def resolve_bundle(required_members, candidates, resolution_form="COMPLETE_COMPOSITE_SET"):
    by_path = {item["relative_path"].replace("\\", "/"): item for item in candidates}
    required = [item.replace("\\", "/") for item in required_members]
    missing = [item for item in required if item not in by_path]
    if missing:
        return {
            "materialization_status": "VERIFIED_MISSING",
            "resolution_form": "NO_VALID_RESOLUTION",
            "missing_members": missing,
            "members": [by_path[item] for item in required if item in by_path],
        }
    members = [by_path[item] for item in required]
    return {
        "materialization_status": "VERIFIED_PRESENT",
        "resolution_form": resolution_form,
        "missing_members": [],
        "members": members,
        "canonical_solution_sha256": canonical_bundle_identity(members),
    }


def _json_pointer(document, pointer):
    value = document
    if pointer == "":
        return value
    if not pointer.startswith("/"):
        raise ValueError("JSON pointer must begin with /")
    for token in pointer[1:].split("/"):
        key = token.replace("~1", "/").replace("~0", "~")
        if isinstance(value, list):
            value = value[int(key)]
        else:
            value = value[key]
    return value


def canonical_json_bytes(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def resolve_semantic_record(source_path, json_pointer, package_identity):
    source_path = Path(source_path)
    document = json.loads(source_path.read_text(encoding="utf-8-sig"))
    value = _json_pointer(document, json_pointer)
    value_bytes = canonical_json_bytes(value)
    return {
        "materialization_status": "VERIFIED_PRESENT",
        "resolution_form": "ACCEPTED_SEMANTIC_RECORD",
        "accepted_source_path": str(source_path.resolve()),
        "source_file_sha256": sha256_file(source_path),
        "package_identity": package_identity,
        "source_locator": json_pointer,
        "canonical_value": value,
        "canonical_value_serialization": "canonical JSON UTF-8, sorted keys, compact separators",
        "canonical_value_sha256": hashlib.sha256(value_bytes).hexdigest(),
        "standalone_artifact_required": False,
    }


def resolve_logical_index(manifest, actual_matrix_sha256, actual_row_map_sha256):
    payload = manifest.get("canonical_identity_payload", {})
    required = {
        "index_type",
        "embedding_matrix_sha256",
        "row_map_sha256",
        "embedding_configuration_id",
        "exact_search_implementation_sha256",
        "metric",
        "dimension",
        "passage_count",
    }
    missing = sorted(required - set(payload))
    if manifest.get("status") != "PASS" or missing:
        return {
            "materialization_status": "VERIFIED_MISSING",
            "resolution_form": "NO_VALID_RESOLUTION",
            "missing_fields": missing,
        }
    if payload["index_type"] != "PROJECT_EXACT_FLAT_NORMALIZED_DENSE_V1":
        raise ValueError("unsupported logical index type")
    if payload["embedding_matrix_sha256"] != actual_matrix_sha256:
        raise ValueError("logical index matrix identity mismatch")
    if payload["row_map_sha256"] != actual_row_map_sha256:
        raise ValueError("logical index row-map identity mismatch")
    return {
        "materialization_status": "VERIFIED_PRESENT",
        "resolution_form": "ACCEPTED_LOGICAL_INDEX",
        "canonical_solution_sha256": manifest["index_identity_sha256"],
        "logical_index_manifest": manifest,
        "duplicate_index_bytes_required": False,
    }

