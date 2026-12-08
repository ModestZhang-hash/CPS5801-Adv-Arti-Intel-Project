"""Build a screening-stage CP1 full-frame summary from accepted closeout records.

This reads existing trusted research records only. It does not perform source
lookup, change screening decisions, rank representatives, freeze the frame, or
dispatch an experimental role.
"""
from __future__ import annotations

from collections import Counter, defaultdict
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
BATCH = ROOT / "outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50"
FIRST = BATCH / "consolidated_first250_20261017_r001/CP1_first250_raw_record_processing_list.json"
SECOND = BATCH / "next250_20261018_r001/closeout_20261023_r005/UNIT_LEDGER.json"
FAMILY = BATCH / "next250_20261018_r001/FAMILY_AND_EXPOSURE_REGISTER.json"
UH_DIR = BATCH / "uh_audit_20261023_r002"
UH_CSV = UH_DIR / "COMPONENT_UH_CLASSIFICATION.csv"
UH_VALIDATION = UH_DIR / "VALIDATION.json"
PROTOCOL = ROOT / "docs/CP1_formal_question_selection_and_annotation_protocol_v2.5_2026-09-28.md"
OUTPUT = BATCH / "full500_summary_20261023_r001"
T0 = "2026-10-03T07:18:08.027012Z"
PROTOCOL_SHA256 = "1606d900490ae65785aff3307a90c52fd36820691e54eda2d16a1e099c10c9d1"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def main() -> None:
    require(not OUTPUT.exists(), "output already exists; previous result must not be overwritten")
    first, second = read_json(FIRST), read_json(SECOND)
    register, validation = read_json(FAMILY), read_json(UH_VALIDATION)
    require(sha256(PROTOCOL) == PROTOCOL_SHA256, "protocol changed")
    require(first["T0_utc"] == T0 and first["protocol_sha256"] == PROTOCOL_SHA256, "first 250 identity changed")
    require(all(unit["T0_utc"] == T0 for unit in second), "later 250 T0 changed")
    for path in (FIRST, SECOND):
        relative = path.relative_to(ROOT).as_posix()
        require(sha256(path) == validation["input_sha256"][relative], f"validated input changed: {relative}")
    relative_csv = UH_CSV.relative_to(ROOT).as_posix()
    require(sha256(UH_CSV) == validation["output_sha256"][relative_csv], "U/H classification changed")
    require(register["full_500_frame_frozen"] is False and register["ranking_performed"] is False
            and register["selected_representatives"] == [], "unexpected selection state")

    first_units = []
    zero_component = 0
    for record in first["records"]:
        for review_unit in record["review_units"]:
            if review_unit["zero_component"]:
                zero_component += 1
                continue
            first_units.append((record["processing_rank"], review_unit["source_unit_verbatim"]))
    second_units = [(unit["global_rank"], unit) for unit in second]
    units = {unit["unit_id"]: (rank, unit) for rank, unit in first_units + second_units}
    require(len(first["records"]) == 250 and len(first_units) == 298 and zero_component == 1,
            "first 250 parent/component accounting failed")
    require(len(second_units) == 300 and len(units) == 598, "component IDs missing or duplicated")
    require({record["processing_rank"] for record in first["records"]} |
            {rank for rank, _ in second_units} == set(range(1, 501)),
            "parent rank frame incomplete")
    require(Counter(unit["formal_status"] for _, unit in units.values()) ==
            {"PASS": 273, "EXCLUDED_PRE_RUN": 325}, "closeout status accounting failed")
    registered = {unit["unit_id"]: unit for unit in register["components"]}
    require(set(registered) == {unit["unit_id"] for _, unit in second_units}, "later 250 family registration incomplete")
    require(all(registered[unit["unit_id"]]["family_id"] == unit["family_id"] for _, unit in second_units),
            "later closeout family IDs differ from family register")

    classification = {}
    with UH_CSV.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            require(row["unit_id"] not in classification, "duplicate U/H classification")
            classification[row["unit_id"]] = row
    require(set(classification) == set(units), "U/H classification does not cover the 598 components")
    count_by_batch = defaultdict(Counter)
    stratum_by_unit = {}
    for unit_id, (rank, unit) in units.items():
        row = classification[unit_id]
        require(int(row["global_rank"]) == rank and row["formal_status"] == unit["formal_status"],
                f"U/H projection differs from closeout: {unit_id}")
        stratum = row["stratum"] or None
        require(stratum in (None, "U", "H"), f"unknown stratum: {unit_id}")
        require(unit["formal_status"] != "PASS" or stratum is not None, f"unstratified PASS: {unit_id}")
        stratum_by_unit[unit_id] = stratum
        count_by_batch["first250" if rank <= 250 else "next250"][(unit["formal_status"], stratum)] += 1
        count_by_batch["first500"][(unit["formal_status"], stratum)] += 1
    expected = validation["counts"]
    for batch, statuses in expected.items():
        for status, strata in statuses.items():
            for stratum_key, value in strata.items():
                stratum = None if stratum_key == "null" else stratum_key
                require(count_by_batch[batch][(status, stratum)] == value,
                        f"U/H count differs from validated projection: {batch}/{status}/{stratum_key}")

    parent = {unit_id: unit_id for unit_id in units}

    def find(unit_id: str) -> str:
        while parent[unit_id] != unit_id:
            parent[unit_id] = parent[parent[unit_id]]
            unit_id = parent[unit_id]
        return unit_id

    for edge in register["edges"]:
        left, right = edge["left"], edge["right"]
        require(left in units and right in units, "family edge points outside the 598 components")
        a, b = find(left), find(right)
        if a != b:
            parent[b] = a
    groups = defaultdict(list)
    for unit_id in units:
        groups[find(unit_id)].append(unit_id)
    families = []
    for members in groups.values():
        passing = sorted((unit_id for unit_id in members if units[unit_id][1]["formal_status"] == "PASS"),
                         key=lambda value: value.encode("utf-8"))
        if not passing:
            continue
        strata = {stratum_by_unit[unit_id] for unit_id in passing}
        require(len(strata) == 1, "mixed-stratum PASS family needs a protocol representative draw")
        for unit_id in members:
            unit = units[unit_id][1]
            reasons = [unit.get("primary_reason"), unit.get("primary_exclusion_reason"),
                       *(unit.get("all_applicable_exclusion_reasons") or [])]
            require(not unit.get("prior_or_reserved_family_overlap") and
                    not any(reason in ("PRIOR_EXPOSURE", "RESERVED_FAMILY") for reason in reasons),
                    "passing family has prior/reserved overlap")
        family_id = min(members, key=lambda value: value.encode("utf-8"))
        families.append({
            "family_id_from_registered_edges": family_id,
            "stratum": next(iter(strata)),
            "pass_component_ids": passing,
            "member_component_ids": sorted(members, key=lambda value: value.encode("utf-8")),
            "source_parent_ranks": sorted({units[unit_id][0] for unit_id in members}),
            "representative_identity_selected": False,
        })
    families.sort(key=lambda row: row["family_id_from_registered_edges"].encode("utf-8"))
    family_counts = Counter(row["stratum"] for row in families)
    require(family_counts == {"U": 21, "H": 187}, "unexpected family capacity; inspect grouping")
    require(sum(len(row["pass_component_ids"]) for row in families) == 273,
            "PASS components not fully accounted for by families")
    require(len([row for row in families if row["stratum"] == "U" and
                 len(row["pass_component_ids"]) > 1]) == 2, "U merges need review")

    source_paths = (FIRST, SECOND, FAMILY, UH_CSV, UH_VALIDATION, PROTOCOL)
    audit = {
        "version": "cp1-full500-screening-summary-r001",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "T0_utc": T0,
        "protocol_sha256": PROTOCOL_SHA256,
        "basis": "Current accepted closeout statuses plus documented family edges; screening-stage capacity, not formal selection",
        "source_sha256": {path.relative_to(ROOT).as_posix(): sha256(path) for path in source_paths},
        "parent_records": 500,
        "effective_components": 598,
        "zero_component_excluded_parents": zero_component,
        "component_counts": {batch: {status: {stratum: count_by_batch[batch][(status, stratum)]
                                              for stratum in ("U", "H", None)}
                                     for status in ("PASS", "EXCLUDED_PRE_RUN")}
                             for batch in ("first250", "next250", "first500")},
        "registered_edge_count": len(register["edges"]),
        "passing_family_count": len(families),
        "passing_family_counts_by_stratum": dict(sorted(family_counts.items())),
        "passing_families": families,
        "full_frame_frozen": False,
        "representative_ranking_performed": False,
        "selection_performed": False,
        "real_dispatch_enabled": False,
    }
    summary = f"""# CP1 full-frame screening summary — 500 RGB raw records

CP1 v2.5; original T0 `{T0}`. This is a screening-stage summary of existing closeouts. The first 250 detailed records were reported separately; this document does not repeat them.

| Measure | Ranks 1–250 | Ranks 251–500 | Full frame |
| --- | ---: | ---: | ---: |
| Raw parent records | 250 | 250 | 500 |
| Effective components | 298 | 300 | 598 |
| `PASS` components | 145 | 128 | 273 |
| `EXCLUDED_PRE_RUN` components | 153 | 172 | 325 |
| Pending formal components | 0 | 0 | 0 |

One excluded parent among ranks 1–250 has no effective component; it remains in the 500-parent denominator.

| Component stratum/status | Ranks 1–250 | Ranks 251–500 | Full frame |
| --- | ---: | ---: | ---: |
| U `PASS` | 10 | 13 | 23 |
| H `PASS` | 135 | 115 | 250 |
| U excluded | 19 | 29 | 48 |
| H excluded | 99 | 143 | 242 |
| Excluded, unstratified | 35 | 0 | 35 |

**Passing family capacity from the registered full-frame grouping:** **21 U and 187 H families** (208 total). The 23 U `PASS` components occupy 21 families: one cross-batch equivalent-fact pair and one two-component parent each contribute a single family. All passing families contain `PASS` components from only one stratum. This is a family count, not a list of selected experimental questions; no representative-ranking or draw has been performed.

The original 40 U allocation cannot be filled from this screened RGB frame. The current U family capacity of 21 falls within the instructor's 20–34 discussion range. Any change to the 40 U + 20 H design still requires a reviewed protocol amendment and applicable authorization; this summary makes no allocation change.

**Scope and audit:** Counts are derived from the final first-250 consolidation, the ranks 251–500 closeout, the existing U/H classification, and the registered family edges. The [machine-readable family audit](FAMILY_CAPACITY_AUDIT.json) records source hashes and every passing family's members and source ranks. The full-frame grouping is not frozen for formal selection. No new truth screening, candidate-specific retrieval, model calls, selection or dispatch were performed.
"""
    OUTPUT.mkdir(parents=True)
    with (OUTPUT / "FAMILY_CAPACITY_AUDIT.json").open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(audit, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    with (OUTPUT / "CP1_FULL500_SCREENING_SUMMARY.md").open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(summary)
    print(json.dumps({"passed": True, "output": str(OUTPUT), "U_families": 21, "H_families": 187,
                      "PASS_components": 273, "source_hashes_recorded": True}))


if __name__ == "__main__":
    main()
