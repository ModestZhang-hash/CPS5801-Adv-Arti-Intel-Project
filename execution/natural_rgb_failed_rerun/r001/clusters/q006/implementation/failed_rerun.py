"""Isolated rerun controller for the nine final RGB-alone failures."""

import hashlib
import json
from pathlib import Path

FAILED_ORDINALS = (6, 7, 9, 16, 17, 24, 25, 27, 29)
HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[2]


def checked_ordinal(ordinal: int) -> int:
    if type(ordinal) is not int or ordinal not in FAILED_ORDINALS:
        raise ValueError("outside owner-authorized final-failure rerun scope")
    return ordinal


def original_cluster_dir(project: Path, ordinal: int) -> Path:
    checked_ordinal(ordinal)
    batch = (
        "natural_rgb_batch_03_20"
        if ordinal <= 20
        else "natural_rgb_batch_21_30"
    )
    return project / f"execution/{batch}/r001/clusters/q{ordinal:03d}"


def rerun_cluster_dir(project: Path, ordinal: int) -> Path:
    checked_ordinal(ordinal)
    return project / f"execution/natural_rgb_failed_rerun/r001/clusters/q{ordinal:03d}"


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _write_json_exclusive(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8") + b"\n"
    with path.open("xb") as handle:
        handle.write(data)


def validate_original_failure(project: Path, ordinal: int) -> dict:
    """Confirm only that the locked predecessor is a settled terminal failure."""
    root = original_cluster_dir(project, ordinal)
    status = _read_json(root / "EXECUTION_STATUS.json")
    question = _read_json(root / "QUESTION_RECORD_PUBLIC.json")
    manifest = _read_json(root / "SELECTION_MANIFEST.json")
    if status.get("terminal_status") != "INCOMPLETE_EMPIRICAL_CLUSTER_VALIDITY_FAILURE":
        raise ValueError("predecessor is not a terminal execution failure")
    if status.get("formal_cluster_execution_complete") is not False:
        raise ValueError("predecessor is not execution-incomplete")
    if status.get("cost_settlement_complete") is not True:
        raise ValueError("predecessor cost is not settled")
    if question.get("cluster_ordinal") != ordinal:
        raise ValueError("predecessor ordinal mismatch")
    if status.get("question_id") != question.get("question_id"):
        raise ValueError("predecessor question mismatch")
    if manifest.get("selected_question_id") != question.get("question_id"):
        raise ValueError("predecessor selection mismatch")
    if manifest.get("selection_locked") is not True:
        raise ValueError("predecessor selection is not locked")
    return status


def build_rerun_question(original: dict, revision: str) -> dict:
    checked_ordinal(original["cluster_ordinal"])
    identity_input = {
        "original_cluster_id": original["question_cluster_id"],
        "question_id": original["question_id"],
        "rerun_revision": revision,
    }
    digest = hashlib.sha256(
        json.dumps(
            identity_input,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()
    rerun = dict(original)
    rerun.update(
        {
            "question_cluster_id": "nrgc-rerun-" + digest[:20],
            "rerun_of_cluster_id": original["question_cluster_id"],
            "rerun_revision": revision,
            "selection_reused": True,
            "retrieval_reused": True,
        }
    )
    return rerun


def canonical_sha256(value: object) -> str:
    data = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def build_rerun_records(
    original_question: dict,
    original_reference: dict,
    original_manifest: dict,
    revision: str,
    batch_authorization_id: str,
) -> dict:
    question = build_rerun_question(original_question, revision)
    reference = dict(original_reference)
    reference.update(
        {
            "question_cluster_id": question["question_cluster_id"],
            "rerun_of_cluster_id": original_question["question_cluster_id"],
            "rerun_revision": revision,
        }
    )
    manifest = dict(original_manifest)
    manifest.update(
        {
            "question_record_hash": canonical_sha256(question),
            "separate_gold_reference_hash": canonical_sha256(reference),
            "selection_reused": True,
            "retrieval_reused": True,
            "rerun_revision": revision,
        }
    )
    authorization = {
        "authorization_id": canonical_sha256(
            {
                "batch_authorization_id": batch_authorization_id,
                "ordinal": question["cluster_ordinal"],
                "revision": revision,
            }
        ),
        "batch_authorization_id": batch_authorization_id,
        "cluster_ordinal": question["cluster_ordinal"],
        "question_limit": 1,
        "rerun_revision": revision,
        "selection_reused": True,
        "retrieval_reused": True,
    }
    rerun_manifest = {
        "rerun_revision": revision,
        "ordinal": question["cluster_ordinal"],
        "question_id": question["question_id"],
        "original_cluster_id": original_question["question_cluster_id"],
        "rerun_cluster_id": question["question_cluster_id"],
        "selection_reused": True,
        "retrieval_reused": True,
        "rerun_scope": "FINAL_EXECUTION_FAILURES_ONLY",
    }
    return {
        "question": question,
        "reference": reference,
        "manifest": manifest,
        "authorization": authorization,
        "rerun_manifest": rerun_manifest,
    }


def prepare_static_rerun(
    project: Path,
    ordinal: int,
    revision: str,
    batch_authorization_id: str,
) -> Path:
    """Create a new single-question namespace while byte-reusing evidence."""
    validate_original_failure(project, ordinal)
    source = original_cluster_dir(project, ordinal)
    target = rerun_cluster_dir(project, ordinal)
    if target.exists():
        raise FileExistsError("rerun namespace already exists")
    records = build_rerun_records(
        _read_json(source / "QUESTION_RECORD_PUBLIC.json"),
        _read_json(source / "restricted" / "REFERENCE_RECORD.json"),
        _read_json(source / "SELECTION_MANIFEST.json"),
        revision,
        batch_authorization_id,
    )
    _write_json_exclusive(target / "QUESTION_RECORD_PUBLIC.json", records["question"])
    _write_json_exclusive(
        target / "restricted" / "REFERENCE_RECORD.json", records["reference"]
    )
    _write_json_exclusive(target / "SELECTION_MANIFEST.json", records["manifest"])
    _write_json_exclusive(target / "AUTHORIZATION_RECEIPT.json", records["authorization"])
    _write_json_exclusive(target / "RERUN_MANIFEST.json", records["rerun_manifest"])
    for index in range(1, 4):
        src = source / "evidence_packages" / f"run_{index}.json"
        dst = target / "evidence_packages" / f"run_{index}.json"
        dst.parent.mkdir(parents=True, exist_ok=True)
        with dst.open("xb") as handle:
            handle.write(src.read_bytes())
    return target


def validate_execution_binding(
    ordinal: int, project: Path = PROJECT
) -> tuple[dict, list[dict]]:
    validate_original_failure(project, ordinal)
    source = original_cluster_dir(project, ordinal)
    target = rerun_cluster_dir(project, ordinal)
    question = _read_json(target / "QUESTION_RECORD_PUBLIC.json")
    reference = _read_json(target / "restricted" / "REFERENCE_RECORD.json")
    manifest = _read_json(target / "SELECTION_MANIFEST.json")
    authorization = _read_json(target / "AUTHORIZATION_RECEIPT.json")
    rerun_manifest = _read_json(target / "RERUN_MANIFEST.json")
    if question.get("cluster_ordinal") != ordinal:
        raise ValueError("rerun ordinal mismatch")
    if question.get("question_id") != manifest.get("selected_question_id"):
        raise ValueError("rerun selection mismatch")
    if canonical_sha256(question) != manifest.get("question_record_hash"):
        raise ValueError("rerun question hash mismatch")
    if canonical_sha256(reference) != manifest.get("separate_gold_reference_hash"):
        raise ValueError("rerun reference hash mismatch")
    if reference.get("question_cluster_id") != question.get("question_cluster_id"):
        raise ValueError("rerun reference cluster mismatch")
    if authorization.get("cluster_ordinal") != ordinal:
        raise ValueError("rerun authorization mismatch")
    if authorization.get("question_limit") != 1:
        raise ValueError("rerun authorization exceeds one question")
    if rerun_manifest.get("rerun_cluster_id") != question.get("question_cluster_id"):
        raise ValueError("rerun manifest cluster mismatch")
    packages = []
    for index in range(1, 4):
        original_path = source / "evidence_packages" / f"run_{index}.json"
        rerun_path = target / "evidence_packages" / f"run_{index}.json"
        if rerun_path.read_bytes() != original_path.read_bytes():
            raise ValueError("frozen evidence package changed")
        package = _read_json(rerun_path)
        if package.get("question_id") != question.get("question_id"):
            raise ValueError("evidence question mismatch")
        packages.append(package)
    return question, packages
