"""Freeze CP1 screening inputs and derive family ranking without selecting questions."""

from __future__ import annotations

from collections import Counter, defaultdict
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[3]
BATCH = ROOT / "outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50"
OUT = BATCH / "family_ranking_20261031_r001"
FIRST = BATCH / "consolidated_first250_20261017_r001/CP1_first250_raw_record_processing_list.json"
SECOND = BATCH / "next250_20261018_r001/closeout_20261023_r005/UNIT_LEDGER.json"
SECOND_TRUTH = BATCH / "next250_20261018_r001/closeout_20261023_r005/RESTRICTED_TRUTH_RECORDS.json"
FAMILY = BATCH / "next250_20261018_r001/FAMILY_AND_EXPOSURE_REGISTER.json"
UH_CSV = BATCH / "uh_audit_20261023_r002/COMPONENT_UH_CLASSIFICATION.csv"
UH_VALIDATION = BATCH / "uh_audit_20261023_r002/VALIDATION.json"
AUDIT = BATCH / "full500_summary_20261023_r001/FAMILY_CAPACITY_AUDIT.json"
V25 = ROOT / "docs/CP1_formal_question_selection_and_annotation_protocol_v2.5_2026-09-28.md"
V26 = ROOT / "docs/CP1_formal_question_selection_and_annotation_protocol_v2.6_amendment_2026-10-26.md"
ACTIVATION = ROOT / "docs/CP1_v2.6_approval_and_owner_activation_record_2026-10-31.md"
INSTRUCTOR = ROOT / "email/reply_to_Joe_update8.md"
INPUTS = (FIRST, SECOND, SECOND_TRUTH, FAMILY, UH_CSV, UH_VALIDATION, AUDIT, V25, V26, ACTIVATION, INSTRUCTOR)
T0 = "2026-10-03T07:18:08.027012Z"
V25_SHA = "1606d900490ae65785aff3307a90c52fd36820691e54eda2d16a1e099c10c9d1"
V26_SHA = "6ea4054282c5db7882c05ce3e3a81558d79e6bd8e2d1dc1aa26ee0599c3b0049"
SELECTOR = "cp1_v25_family_stratified_selection_v1"
SEED = "5801"


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise ValueError(reason)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def key(*fields: str) -> str:
    return hashlib.sha256(b"\x00".join(field.encode("utf-8") for field in fields)).hexdigest()


def utf8(value: str) -> bytes:
    return value.encode("utf-8")


def source_hashes() -> dict[str, str]:
    return {path.relative_to(ROOT).as_posix(): digest(path) for path in INPUTS}


def validate_and_group() -> tuple[list[dict], dict]:
    first, second, second_truth = read_json(FIRST), read_json(SECOND), read_json(SECOND_TRUTH)
    family_register, audit, uh_validation = read_json(FAMILY), read_json(AUDIT), read_json(UH_VALIDATION)
    hashes = source_hashes()
    require(hashes[V25.relative_to(ROOT).as_posix()] == V25_SHA, "v2.5 bytes changed")
    require(hashes[V26.relative_to(ROOT).as_posix()] == V26_SHA, "approved v2.6 bytes changed")
    require(first["T0_utc"] == T0 and first["protocol_sha256"] == V25_SHA, "first-250 identity changed")
    require(all(row["T0_utc"] == T0 for row in second_truth + second), "later-250 T0 changed")
    require(audit["T0_utc"] == T0 and audit["protocol_sha256"] == V25_SHA, "capacity-audit identity changed")
    require(not audit["full_frame_frozen"] and not audit["representative_ranking_performed"] and not audit["selection_performed"],
            "screening audit unexpectedly changed stage")
    require(not family_register["full_500_frame_frozen"] and not family_register["ranking_performed"]
            and family_register["selected_representatives"] == [], "family register unexpectedly changed stage")
    for path, expected in audit["source_sha256"].items():
        require(hashes[path] == expected, f"capacity-audit source changed: {path}")
    for path in (FIRST, SECOND):
        relative = path.relative_to(ROOT).as_posix()
        require(hashes[relative] == uh_validation["input_sha256"][relative], f"U/H validation input changed: {relative}")
    relative_csv = UH_CSV.relative_to(ROOT).as_posix()
    require(hashes[relative_csv] == uh_validation["output_sha256"][relative_csv], "U/H classification changed")

    units: dict[str, tuple[int, dict]] = {}
    first_pass_truth = set()
    zero_component = 0
    require(len(first["records"]) == 250, "first-250 parent count changed")
    for parent in first["records"]:
        for review in parent["review_units"]:
            if review["zero_component"]:
                zero_component += 1
                continue
            unit = review["source_unit_verbatim"]
            unit_id = unit["unit_id"]
            require(review["formal_status"] == unit["formal_status"], f"first-250 status mismatch: {unit_id}")
            require(unit_id not in units, f"duplicate component: {unit_id}")
            units[unit_id] = (parent["processing_rank"], unit)
            if unit["formal_status"] == "PASS":
                require(review["accepted_truth_verbatim"] is not None, f"missing first-250 PASS truth: {unit_id}")
                first_pass_truth.add(unit_id)
    for unit in second:
        unit_id = unit["unit_id"]
        require(unit_id not in units, f"duplicate component: {unit_id}")
        units[unit_id] = (unit["global_rank"], unit)
    require(len(units) == 598 and zero_component == 1, "full component accounting failed")
    require({rank for rank, _ in units.values()} == set(range(1, 501)) -
            {parent["processing_rank"] for parent in first["records"] if parent["effective_component_count"] == 0},
            "component parent ranks inconsistent")
    require(Counter(unit["formal_status"] for _, unit in units.values()) ==
            {"PASS": 273, "EXCLUDED_PRE_RUN": 325}, "formal status counts changed")
    require(len(first_pass_truth) == 145, "first-250 PASS truth count changed")
    second_pass = {unit["unit_id"] for unit in second if unit["formal_status"] == "PASS"}
    require(len(second_truth) == 128 and {row["unit_id"] for row in second_truth} == second_pass,
            "later-250 restricted truth does not cover PASS components")

    classification = {}
    with UH_CSV.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            require(row["unit_id"] not in classification, "duplicate U/H classification")
            classification[row["unit_id"]] = row
    require(set(classification) == set(units), "U/H classification is not a full component ledger")
    for unit_id, (rank, unit) in units.items():
        row = classification[unit_id]
        require(int(row["global_rank"]) == rank and row["formal_status"] == unit["formal_status"],
                f"U/H projection mismatch: {unit_id}")
        require(row["stratum"] in ("U", "H") if unit["formal_status"] == "PASS" else
                row["stratum"] in ("U", "H", ""), f"invalid stratum: {unit_id}")

    registered = {row["unit_id"]: row for row in family_register["components"]}
    require(set(registered) == {row["unit_id"] for row in second}, "family register does not cover later-250 ledger")
    for row in second:
        require(registered[row["unit_id"]]["family_id"] == row["family_id"],
                f"registered family mismatch: {row['unit_id']}")
    parent = {unit_id: unit_id for unit_id in units}

    def find(unit_id: str) -> str:
        while parent[unit_id] != unit_id:
            parent[unit_id] = parent[parent[unit_id]]
            unit_id = parent[unit_id]
        return unit_id

    for edge in family_register["edges"]:
        left, right = edge["left"], edge["right"]
        require(left in parent and right in parent, "family edge points outside the component ledger")
        a, b = find(left), find(right)
        if a != b:
            parent[b] = a
    groups: dict[str, list[str]] = defaultdict(list)
    for unit_id in units:
        groups[find(unit_id)].append(unit_id)

    families = []
    for members in groups.values():
        members.sort(key=utf8)
        passing = [unit_id for unit_id in members if units[unit_id][1]["formal_status"] == "PASS"]
        if not passing:
            continue
        strata = {classification[unit_id]["stratum"] for unit_id in passing}
        require(len(strata) == 1, "mixed-stratum PASS family requires representative resolution")
        for unit_id in members:
            unit = units[unit_id][1]
            reasons = [unit.get("primary_reason"), unit.get("primary_exclusion_reason"),
                       *(unit.get("all_applicable_exclusion_reasons") or [])]
            require(not unit.get("prior_or_reserved_family_overlap") and
                    not any(reason in ("PRIOR_EXPOSURE", "RESERVED_FAMILY") for reason in reasons),
                    f"passing family has prior/reserved overlap: {unit_id}")
        families.append({"family_id": members[0], "stratum": next(iter(strata)),
                         "pass_component_ids": passing, "member_component_ids": members})
    families.sort(key=lambda row: utf8(row["family_id"]))
    require(len(families) == 208 and Counter(row["stratum"] for row in families) == {"U": 21, "H": 187},
            "eligible family capacity changed")
    require(sum(len(row["pass_component_ids"]) for row in families) == 273,
            "PASS components not fully represented")
    expected = [{"family_id": row["family_id_from_registered_edges"], "stratum": row["stratum"],
                 "pass_component_ids": row["pass_component_ids"], "member_component_ids": row["member_component_ids"]}
                for row in audit["passing_families"]]
    require(families == expected, "source-derived families disagree with capacity audit")
    counts = {"parent_records": 500, "effective_components": 598, "pass_components": 273,
              "excluded_components": 325, "passing_families": 208,
              "U_families": 21, "H_families": 187, "registered_edges": len(family_register["edges"])}
    require(counts["registered_edges"] == audit["registered_edge_count"], "edge count changed")
    return families, counts


def ranked_rows(families: list[dict]) -> list[dict]:
    rows = []
    for family in families:
        candidates = sorted(({"component_id": component_id,
                              "rep_key": key(SELECTOR, SEED, "REP", component_id)}
                             for component_id in family["pass_component_ids"]),
                            key=lambda row: (row["rep_key"], utf8(row["component_id"])))
        family_id, stratum = family["family_id"], family["stratum"]
        rows.append({"family_id": family_id, "stratum": stratum,
                     "representative_component_id": candidates[0]["component_id"],
                     "representative_rep_key": candidates[0]["rep_key"],
                     "pass_component_rep_ranking": candidates,
                     "nonrepresentative_pass_component_ids": [row["component_id"] for row in candidates[1:]],
                     "draw_key": key(SELECTOR, SEED, "DRAW", stratum, family_id),
                     "order_key": key(SELECTOR, SEED, "ORDER", family_id)})
    rows.sort(key=lambda row: (row["stratum"], row["draw_key"], utf8(row["family_id"])))
    for stratum in ("H", "U"):
        for rank, row in enumerate((row for row in rows if row["stratum"] == stratum), 1):
            row["draw_rank_within_stratum"] = rank
    return rows


def write_json_exclusive(path: Path, value: dict) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


def main() -> None:
    require(len(sys.argv) == 2 and sys.argv[1] in ("freeze", "rank", "verify"),
            "usage: python -B run.py {freeze|rank|verify}")
    phase = sys.argv[1]
    families, counts = validate_and_group()
    if phase == "freeze":
        require(not OUT.exists(), "ranking output already exists; do not overwrite")
        OUT.mkdir(parents=True)
        freeze = {"version": "cp1-v26-ranking-input-freeze-r001",
                  "frozen_at_utc": datetime.now(timezone.utc).isoformat(), "T0_utc": T0,
                  "v25_protocol_sha256": V25_SHA, "v26_amendment_sha256": V26_SHA,
                  "selector_id": SELECTOR, "seed": SEED, "counts": counts,
                  "source_sha256": source_hashes(),
                  "scope": "Hash-pinned screening/grouping/truth inputs for representative ranking only; original human files remain editable",
                  "selection_performed": False, "real_dispatch_enabled": False}
        write_json_exclusive(OUT / "INPUT_FREEZE.json", freeze)
        print(json.dumps({"phase": phase, "passed": True, "input_freeze": str(OUT / "INPUT_FREEZE.json"),
                          "counts": counts}))
        return
    freeze = read_json(OUT / "INPUT_FREEZE.json")
    require(freeze["source_sha256"] == source_hashes() and freeze["counts"] == counts,
            "frozen input hash/count drift")
    require(freeze["selector_id"] == SELECTOR and freeze["seed"] == SEED, "selector drift")
    rows = ranked_rows(families)
    require(rows == ranked_rows(list(reversed(families))), "ranking depends on family input order")
    require(len({row["family_id"] for row in rows}) == 208, "duplicate family in ranking")
    require(len({row["representative_component_id"] for row in rows}) == 208,
            "duplicate representative in ranking")
    require(Counter(row["stratum"] for row in rows) == {"U": 21, "H": 187},
            "ranked family counts changed")
    ranking = {"version": "cp1-v26-family-ranking-r001", "T0_utc": T0,
               "input_freeze_sha256": digest(OUT / "INPUT_FREEZE.json"),
               "selector_id": SELECTOR, "seed": SEED, "counts": counts,
               "scope": "Full representative and within-stratum DRAW ranking; no quota cut, selection, reserve queue, cluster assignment or execution order",
               "families_by_draw_rank": rows, "selection_performed": False,
               "real_dispatch_enabled": False}
    if phase == "rank":
        write_json_exclusive(OUT / "FAMILY_RANKING.json", ranking)
    else:
        require(read_json(OUT / "FAMILY_RANKING.json") == ranking, "ranking replay differs from saved output")
    print(json.dumps({"phase": phase, "passed": True, "ranked_families": len(rows),
                      "U": 21, "H": 187, "selection_performed": False}))


if __name__ == "__main__":
    main()
