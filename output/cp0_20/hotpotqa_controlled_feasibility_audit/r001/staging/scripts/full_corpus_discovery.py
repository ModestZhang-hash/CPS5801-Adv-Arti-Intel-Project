"""Deterministic read-only lexical/lineage discovery for four authorized HotpotQA items."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path


ROOT = Path(r"D:\WKU_CIS\Advanced Artificial Intelligence")
AUDIT = ROOT / "audit" / "cp0_20" / "hotpotqa_controlled_feasibility" / "r001"
DB = Path(r"D:\A811\r001\a003\work\hqan_passages.sqlite3")
SOURCE_UNITS = ROOT / "execution" / "cp0_05b" / "finalization_repairs" / "r003-f1-c1" / "staging" / "artifacts" / "hotpotqa_natural" / "source_units.jsonl"
SOURCE_OCCURRENCES = ROOT / "execution" / "cp0_06b" / "r003" / "run_a" / "hqan" / "source_occurrence_ledger.jsonl"
DOCUMENT_LINEAGE = ROOT / "execution" / "cp0_06b" / "r003" / "run_a" / "hqan" / "document_lineage_ledger.jsonl"
OUT = AUDIT / "DISCOVERY_WORKING_V1.json"

CANDIDATES = {
    "5a70ed9f5542994082a3e3e7": {
        "question": "The 1985 film Return to Oz is loosely based on which of L. Frank Baum's books?",
        "gold": "The Marvelous Land of Oz",
        "wrong": "The Wonderful Wizard of Oz",
        "titles": {"return to oz", "the marvelous land of oz"},
    },
    "5a70ee075542994082a3e3e9": {
        "question": "Which low-bypass afterburning turbofan jet engine is used to power the Saab JAS 39 Gripen?",
        "gold": "Volvo RM12",
        "wrong": None,
        "titles": {"saab jas 39 gripen", "volvo rm12"},
    },
    "5a70ee6f5542994082a3e3ec": {
        "question": "Who is the male presenter on Sky News Tonight, who has also presented for Sky News?",
        "gold": "Dermot Murnaghan",
        "wrong": None,
        "titles": {"sky news tonight", "dermot murnaghan"},
    },
    "5a70eed05542994082a3e3ee": {
        "question": "Piran, son of Viseh's body was washed with what solid, waxy, and grey or blackish flammable substance after he died?",
        "gold": "Ambergris",
        "wrong": "Camphor",
        "titles": {"piran viseh", "ambergris", "camphor"},
    },
}


def json_candidate_meta(meta: dict) -> dict:
    """Return a deterministic JSON-safe copy of candidate metadata."""
    return {**meta, "titles": sorted(meta["titles"])}


def classify(candidate_id: str, text: str) -> list[str]:
    t = text.casefold()
    title = t.split("\n", 1)[0].strip()
    roles: list[str] = []
    if title in CANDIDATES[candidate_id]["titles"]:
        roles.append("EXACT_ENTITY_TITLE")
    if candidate_id == "5a70ed9f5542994082a3e3e7":
        if "return to oz" in t and "marvelous land of oz" in t:
            roles.append("CLEAN_RELATION")
        if "return to oz" in t and "wonderful wizard of oz" in t:
            roles.append("WRONG_TARGET_RELATION_CANDIDATE")
    elif candidate_id == "5a70ee075542994082a3e3e9":
        if "gripen" in t and "rm12" in t:
            roles.append("CLEAN_RELATION")
    elif candidate_id == "5a70ee6f5542994082a3e3ec":
        if "sky news tonight" in t and "dermot murnaghan" in t:
            roles.append("CLEAN_RELATION")
        elif "sky news" in t and "dermot murnaghan" in t:
            roles.append("PARTIAL_ENTITY_RELATION")
    else:
        if "piran" in t and "ambergris" in t:
            roles.append("CLEAN_RELATION")
        if "ambergris" in t and "solid" in t and "waxy" in t:
            roles.append("GOLD_DESCRIPTOR")
        if "piran" in t and "camphor" in t:
            roles.append("WRONG_TARGET_RELATION_CANDIDATE")
        if title == "camphor" or ("camphor" in t and "waxy" in t and "flammable" in t):
            roles.append("WRONG_TARGET_DESCRIPTOR_CANDIDATE")
    return roles


def authorized_contexts() -> list[dict]:
    ids = set(CANDIDATES)
    records = []
    with SOURCE_UNITS.open("r", encoding="utf-8") as fh:
        for line in fh:
            if not any(item in line for item in ids):
                continue
            record = json.loads(line)
            key = record.get("layer1_occurrence_key", "")
            if any(f"record_id={item}/" in key for item in ids):
                records.append(record)
    return records


def occurrence_lineage() -> list[dict]:
    ids = set(CANDIDATES)
    records = []
    with SOURCE_OCCURRENCES.open("r", encoding="utf-8") as fh:
        for line in fh:
            if not any(item in line for item in ids):
                continue
            record = json.loads(line)
            key = record.get("layer1_occurrence_key", "")
            if any(f"record_id={item}/" in key for item in ids):
                records.append(record)
    return records


def passage_hits() -> dict[str, list[dict]]:
    hits = {item: [] for item in CANDIDATES}
    con = sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True)
    try:
        cursor = con.execute(
            "SELECT passage_id, passage_payload_sha256, document_id, embedding_input_text, embedding_token_count "
            "FROM passages ORDER BY passage_id"
        )
        for passage_id, payload_hash, document_id, text, token_count in cursor:
            for candidate_id in CANDIDATES:
                roles = classify(candidate_id, text)
                if roles:
                    hits[candidate_id].append({
                        "passage_id": passage_id,
                        "document_id": document_id,
                        "passage_payload_sha256": payload_hash,
                        "embedding_token_count": token_count,
                        "roles": roles,
                        "text": text,
                    })
    finally:
        con.close()
    return hits


def document_lineage(document_ids: set[str]) -> dict[str, dict]:
    found: dict[str, dict] = {}
    with DOCUMENT_LINEAGE.open("r", encoding="utf-8") as fh:
        for line in fh:
            if not any(item in line for item in document_ids):
                continue
            record = json.loads(line)
            doc = record.get("document_id")
            if doc in document_ids:
                found[doc] = record
    return found


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    if OUT.exists():
        raise SystemExit(f"APPEND_ONLY_COLLISION:{OUT}")
    contexts = authorized_contexts()
    occurrences = occurrence_lineage()
    hits = passage_hits()
    document_ids = {r["document_id"] for records in hits.values() for r in records}
    lineage = document_lineage(document_ids)
    for records in hits.values():
        for record in records:
            lin = lineage.get(record["document_id"], {})
            record["source_id"] = lin.get("canonical_parent_source_id")
            record["parent_source_ids"] = lin.get("parent_source_ids", [])
            record["document_lineage_sha256"] = lin.get("document_lineage_sha256")
    result = {
        "schema": "cp0_20_hotpotqa_four_candidate_full_corpus_discovery_v1",
        "authorized_candidate_ids": list(CANDIDATES),
        "candidate_count": 4,
        "new_eligible_candidate_content_inspected": False,
        "method": [
            "full SQLite passage scan over 544849 accepted hqan passages",
            "exact entity/title scan",
            "deterministic lexical relation scan",
            "authorized benchmark-context recovery",
            "source/document lineage lookup",
        ],
        "source_bindings": {
            "passage_db": {"path": str(DB), "sha256": sha256(DB)},
            "source_units": {"path": str(SOURCE_UNITS), "sha256": sha256(SOURCE_UNITS)},
            "source_occurrence_ledger": {"path": str(SOURCE_OCCURRENCES), "sha256": sha256(SOURCE_OCCURRENCES)},
            "document_lineage_ledger": {"path": str(DOCUMENT_LINEAGE), "sha256": sha256(DOCUMENT_LINEAGE)},
        },
        "accepted_passages_scanned": 544849,
        "authorized_benchmark_context_records": contexts,
        "authorized_occurrence_lineage_records": occurrences,
        "candidates": {
            item: {
                **json_candidate_meta(meta),
                "matched_passage_count": len(hits[item]),
                "passages": hits[item],
            }
            for item, meta in CANDIDATES.items()
        },
        "network_calls": 0,
        "api_calls": 0,
        "model_dispatches": 0,
    }
    OUT.write_text(json.dumps(result, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")
    print(json.dumps({
        "output": str(OUT),
        "authorized_context_count": len(contexts),
        "authorized_occurrence_count": len(occurrences),
        "matched_passage_counts": {k: len(v) for k, v in hits.items()},
        "accepted_passages_scanned": 544849,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
