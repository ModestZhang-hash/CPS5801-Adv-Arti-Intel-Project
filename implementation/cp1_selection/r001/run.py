"""Create and verify a provisional CP1 v2.6 selection manifest from frozen ranks."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[3]
BATCH = ROOT / "outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50"
RANKING_DIR = BATCH / "family_ranking_20261031_r001"
FREEZE = RANKING_DIR / "INPUT_FREEZE.json"
RANKING = RANKING_DIR / "FAMILY_RANKING.json"
RANKER = ROOT / "implementation/cp1_family_ranking/r001/run.py"
FIRST = BATCH / "consolidated_first250_20261017_r001/CP1_first250_raw_record_processing_list.json"
SECOND = BATCH / "next250_20261018_r001/closeout_20261023_r005/UNIT_LEDGER.json"
OUT = BATCH / "selection_20261031_r001"
MANIFEST = OUT / "SELECTION_MANIFEST_PROVISIONAL.json"
FREEZE_SHA = "910a3304fb23e9d14ed7013a38a9c9183426b696a0aa94eb7a7b0957f1e6d23a"
RANKING_SHA = "9c181a10a3af320f41b7d8fef9e10fad8ad132361022fdc96407436590c3b0e3"
RANKER_SHA = "227f284b3eaa6b3c80700181ee62ea897b346eb8efaa25eab8d796686800f56a"
V25_SHA = "1606d900490ae65785aff3307a90c52fd36820691e54eda2d16a1e099c10c9d1"
V26_SHA = "6ea4054282c5db7882c05ce3e3a81558d79e6bd8e2d1dc1aa26ee0599c3b0049"
SELECTOR = "cp1_v25_family_stratified_selection_v1"
SEED = "5801"
T0 = "2026-10-03T07:18:08.027012Z"


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise ValueError(reason)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def key(*fields: str) -> str:
    return hashlib.sha256(b"\x00".join(field.encode("utf-8") for field in fields)).hexdigest()


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_verified_inputs() -> tuple[dict, dict, dict[str, dict]]:
    require(digest(FREEZE) == FREEZE_SHA, "ranking input freeze changed")
    require(digest(RANKING) == RANKING_SHA, "family ranking changed")
    require(digest(RANKER) == RANKER_SHA, "ranking replay code changed")
    freeze, ranking = read_json(FREEZE), read_json(RANKING)
    require(ranking["input_freeze_sha256"] == FREEZE_SHA, "ranking does not bind frozen inputs")
    require(freeze["selector_id"] == ranking["selector_id"] == SELECTOR and
            freeze["seed"] == ranking["seed"] == SEED, "ranking selector or seed changed")
    require(freeze["v25_protocol_sha256"] == V25_SHA and
            freeze["v26_amendment_sha256"] == V26_SHA, "protocol binding changed")
    require(freeze["T0_utc"] == ranking["T0_utc"] == T0, "T0 changed")
    require(not freeze["selection_performed"] and not ranking["selection_performed"] and
            not freeze["real_dispatch_enabled"] and not ranking["real_dispatch_enabled"],
            "prior stage status changed")
    for relative, expected in freeze["source_sha256"].items():
        path = ROOT / relative
        require(path.is_file() and digest(path) == expected, f"frozen input drift: {relative}")

    identities = {}
    first = read_json(FIRST)
    for parent in first["records"]:
        for review in parent["review_units"]:
            if review["zero_component"]:
                continue
            unit = review["source_unit_verbatim"]
            unit_id = unit["unit_id"]
            require(unit_id not in identities, f"duplicate source component: {unit_id}")
            source_id = parent["parent_id"]
            require(unit.get("parent_id", source_id) == source_id and unit_id.startswith(source_id + "#"),
                    f"first-250 parent/component identity mismatch: {unit_id}")
            identities[unit_id] = {"source_id": source_id,
                                   "source_parent_rank": parent["processing_rank"],
                                   "formal_status": unit["formal_status"],
                                   "canonical_component_id": unit["canonical_component_id"]}
    for unit in read_json(SECOND):
        unit_id = unit["unit_id"]
        require(unit_id not in identities, f"duplicate source component: {unit_id}")
        identities[unit_id] = {"source_id": unit["source_id"],
                               "source_parent_rank": unit["global_rank"],
                               "formal_status": unit["formal_status"],
                               "canonical_component_id": unit["canonical_component_id"]}
    require(len(identities) == 598, "component identity count changed")
    return freeze, ranking, identities


def build_manifest(created_utc: str) -> dict:
    freeze, ranking, identities = load_verified_inputs()
    rows = ranking["families_by_draw_rank"]
    require(len(rows) == 208 and Counter(row["stratum"] for row in rows) == {"U": 21, "H": 187},
            "ranked family capacity changed")
    require(len({row["family_id"] for row in rows}) == 208 and
            len({row["representative_component_id"] for row in rows}) == 208,
            "ranking has duplicate family or representative")
    by_stratum = {}
    for stratum in ("U", "H"):
        stratum_rows = sorted((row for row in rows if row["stratum"] == stratum),
                              key=lambda row: (row["draw_key"], row["family_id"].encode("utf-8")))
        for rank, row in enumerate(stratum_rows, 1):
            family_id, component_id = row["family_id"], row["representative_component_id"]
            require(row["draw_rank_within_stratum"] == rank, "stored DRAW rank differs from key order")
            require(row["draw_key"] == key(SELECTOR, SEED, "DRAW", stratum, family_id),
                    "DRAW key differs from protocol")
            require(row["order_key"] == key(SELECTOR, SEED, "ORDER", family_id),
                    "ORDER key differs from protocol")
            require(row["representative_rep_key"] == key(SELECTOR, SEED, "REP", component_id),
                    "REP key differs from protocol")
            require(row["pass_component_rep_ranking"][0]["component_id"] == component_id,
                    "representative is not first by REP")
            source = identities[component_id]
            require(source["formal_status"] == "PASS" and source["canonical_component_id"] == component_id,
                    "representative is not a canonical PASS component")
            require(component_id.startswith(source["source_id"] + "#"), "component/source identity mismatch")
        by_stratum[stratum] = stratum_rows

    def entry(row: dict, status: str) -> dict:
        family_id = row["family_id"]
        component_id = row["representative_component_id"]
        source = identities[component_id]
        return {"family_id": family_id,
                "stratum": row["stratum"],
                "representative_component_id": component_id,
                "source_id": source["source_id"],
                "source_parent_rank": source["source_parent_rank"],
                "question_cluster_id": "cp1-v25-" + hashlib.sha256(family_id.encode("utf-8")).hexdigest(),
                "draw_rank_within_stratum": row["draw_rank_within_stratum"],
                "representative_rep_key": row["representative_rep_key"],
                "draw_key": row["draw_key"],
                "order_key": row["order_key"],
                "status": status}

    selected_u = [entry(row, "PROVISIONALLY_SELECTED") for row in by_stratum["U"][:21]]
    selected_h = [entry(row, "PROVISIONALLY_SELECTED") for row in by_stratum["H"][:20]]
    reserve_u = [entry(row, "RESERVE") for row in by_stratum["U"][21:]]
    reserve_h = [entry(row, "RESERVE") for row in by_stratum["H"][20:]]
    for reserve_rank, row in enumerate(reserve_h, 1):
        row["reserve_rank_within_stratum"] = reserve_rank
    selected = selected_u + selected_h
    require(len(selected) == 41 and len(reserve_u) == 0 and len(reserve_h) == 167,
            "quota or reserve counts changed")
    require(len({row["family_id"] for row in selected}) == 41 and
            len({row["question_cluster_id"] for row in selected}) == 41,
            "selected family or cluster IDs are not unique")
    require(not ({row["family_id"] for row in selected} & {row["family_id"] for row in reserve_h}),
            "selected and reserve families overlap")
    provisional_order = sorted(selected,
                               key=lambda row: (row["order_key"], row["family_id"].encode("utf-8")))
    return {
        "version": "cp1-v26-provisional-selection-r001",
        "status": "PROVISIONAL_PENDING_TRUTH_RECHECK_AND_FINAL_SELECTION_REFERENCE_SEAL",
        "created_utc": created_utc,
        "T0_utc": T0,
        "v25_protocol_sha256": V25_SHA,
        "v26_amendment_sha256": V26_SHA,
        "input_freeze_sha256": FREEZE_SHA,
        "family_ranking_sha256": RANKING_SHA,
        "selector_id": SELECTOR,
        "seed": SEED,
        "condition": "N",
        "replicate_id": "cp1_first",
        "frame_counts": freeze["counts"],
        "planned_quotas": {"U": 21, "H": 20, "total": 41},
        "provisionally_selected": {"U": selected_u, "H": selected_h},
        "same_stratum_reserve_queues": {"U": reserve_u, "H": reserve_h},
        "provisional_execution_order_cluster_ids": [row["question_cluster_id"] for row in provisional_order],
        "replacement_log": [],
        "truth_recheck_status": "NOT_STARTED",
        "reference_manifest_sha256": None,
        "final_selection_reference_seal_utc": None,
        "selection_finalized": False,
        "real_dispatch_enabled": False,
    }


def main() -> None:
    require(len(sys.argv) == 2 and sys.argv[1] in ("create", "verify"),
            "usage: python -B run.py {create|verify}")
    if sys.argv[1] == "create":
        require(not OUT.exists(), "selection output already exists; do not overwrite")
        manifest = build_manifest(datetime.now(timezone.utc).isoformat())
        OUT.mkdir(parents=True)
        with MANIFEST.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(manifest, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
    else:
        saved = read_json(MANIFEST)
        manifest = build_manifest(saved["created_utc"])
        require(saved == manifest, "selection replay differs from saved manifest")
    print(json.dumps({"phase": sys.argv[1], "passed": True, "selected_U": 21,
                      "selected_H": 20, "U_reserve": 0, "H_reserve": 167,
                      "selection_finalized": False, "real_dispatch_enabled": False}))


if __name__ == "__main__":
    main()
