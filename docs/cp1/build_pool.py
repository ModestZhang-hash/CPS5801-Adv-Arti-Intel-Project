"""Build the CP1 question manifest and sealed reference from the reviewed PSV.

Run from the repository root: python docs/cp1/build_pool.py
The builder performs structural checks only. Source-content verification is a
human, pre-run gate described in the protocol amendment.
"""

from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SPEC = Path(__file__).parent / "restricted" / "question_pool_60.spec.psv"
RAW = (
    ROOT
    / "CP0-04B_Local_Execution"
    / "CP0-04B_Codex_Handoff_Package"
    / "execution"
    / "raw"
    / "rgb"
    / "en_refine.json"
)
PUBLIC = Path(__file__).parent / "public_questions_60.jsonl"
REFERENCE = Path(__file__).parent / "restricted" / "reference_answers_60.jsonl"
MANIFEST = Path(__file__).parent / "restricted" / "build_manifest.json"

# The thirty pilot clusters, including cross-split questions. Component-level
# overlap has also been manually screened in the PSV; ID checks alone cannot
# detect a reworded or split duplicate.
PILOT_IDS = {
    "rgb:en_fact:33", "rgb:en_fact:38", "rgb:en_fact:63",
    "rgb:en_fact:86", "rgb:en_fact:97", "rgb:en_int:14",
    "rgb:en_int:17", "rgb:en_int:25", "rgb:en_int:29",
    "rgb:en_int:3", "rgb:en_int:32", "rgb:en_int:34",
    "rgb:en_int:52", "rgb:en_int:53", "rgb:en_int:56",
    "rgb:en_int:71", "rgb:en_int:91", "rgb:en_refine:160",
    "rgb:en_refine:169", "rgb:en_refine:189", "rgb:en_refine:194",
    "rgb:en_refine:206", "rgb:en_refine:234", "rgb:en_refine:235",
    "rgb:en_refine:254", "rgb:en_refine:260", "rgb:en_refine:269",
    "rgb:en_refine:289", "rgb:en_refine:81", "rgb:en_refine:85",
}
COMPONENT_DUPLICATES = {
    "rgb:en_refine:51", "rgb:en_refine:53", "rgb:en_refine:65",
    "rgb:en_refine:66", "rgb:en_refine:42", "rgb:en_refine:258",
    "rgb:en_refine:84", "rgb:en_refine:111",
}
FIELDS = (
    "rgb_id", "category", "question", "verified_answer", "source_url",
    "source_locator",
)


def canonical_bytes(value: object) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


def digest(value: object) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def write_jsonl(path: Path, records: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as stream:
        for record in records:
            stream.write(json.dumps(record, ensure_ascii=False, sort_keys=True))
            stream.write("\n")


def main() -> None:
    with SPEC.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream, delimiter="|")
        assert tuple(reader.fieldnames or ()) == FIELDS
        rows = list(reader)
    assert len(rows) == 60, f"Expected 60 reviewed questions, found {len(rows)}"
    assert all(all(row[field].strip() for field in FIELDS) for row in rows)
    ids = [row["rgb_id"] for row in rows]
    assert len(set(ids)) == 60, "Duplicate RGB source ID"
    assert len({row["question"].casefold().strip() for row in rows}) == 60
    assert not set(ids) & PILOT_IDS
    assert not set(ids) & COMPONENT_DUPLICATES
    assert all(row["source_url"].startswith("https://") for row in rows)
    raw = {
        f"rgb:en_refine:{record['id']}": record
        for record in map(json.loads, RAW.open(encoding="utf-8"))
    }
    assert all(source_id in raw for source_id in ids), "Missing source record"

    public: list[dict] = []
    restricted: list[dict] = []
    for number, row in enumerate(rows, 1):
        question_id = f"CP1-PV-{number:03d}"
        source_record = raw[row["rgb_id"]]
        question = {
            "question_id": question_id,
            "source_dataset": "RGB/en_refine",
            "source_id": row["rgb_id"],
            "source_record_sha256": digest(source_record),
            "original_query": source_record["query"],
            "question": row["question"],
            "question_sha256": hashlib.sha256(
                row["question"].encode("utf-8")
            ).hexdigest(),
            "category": row["category"],
            "component_count": 1,
            "pre_run_status": "PRE_VERIFIED_PENDING_RUN_RECHECK",
            "protocol_version": "CP1-amendment-2026-09-25",
        }
        reference = {
            "question_id": question_id,
            "question_sha256": question["question_sha256"],
            "verified_answer": row["verified_answer"],
            "benchmark_answer_raw": source_record["answer"],
            "benchmark_comparison": "REVIEWED_COMPATIBLE",
            "authoritative_source_url": row["source_url"],
            "source_locator": row["source_locator"],
            "pre_verification_date": "2026-09-25",
            "required_components": ["single answer"],
            "run_recheck_required": True,
        }
        reference["reference_sha256"] = digest(reference)
        public.append(question)
        restricted.append(reference)

    write_jsonl(PUBLIC, public)
    write_jsonl(REFERENCE, restricted)
    manifest = {
        "protocol_version": "CP1-amendment-2026-09-25",
        "question_count": len(public),
        "category_counts": dict(sorted(Counter(x["category"] for x in public).items())),
        "spec_sha256": hashlib.sha256(SPEC.read_bytes()).hexdigest(),
        "public_sha256": hashlib.sha256(PUBLIC.read_bytes()).hexdigest(),
        "reference_sha256": hashlib.sha256(REFERENCE.read_bytes()).hexdigest(),
        "pilot_id_overlap": 0,
        "known_pilot_component_overlap": 0,
        "reference_access": "restricted; never give to generator or support evaluator",
        "execution_authorization": "requires pre-run source recheck and CP1 scope freeze",
    }
    MANIFEST.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
