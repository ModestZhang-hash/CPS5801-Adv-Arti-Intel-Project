"""Read-only U/H projection of existing CP1 screening closeouts.

No eligibility change, family representative choice, draw, or dispatch occurs.
"""
from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / "outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50"
FIRST = BASE / "consolidated_first250_20261017_r001/CP1_first250_raw_record_processing_list.json"
SECOND = BASE / "next250_20261018_r001/closeout_20261023_r005/UNIT_LEDGER.json"
OUT = BASE / "uh_audit_20261023_r002"

def read(path):
    return json.loads(path.read_text(encoding="utf-8"))

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def rel(path):
    return path.relative_to(ROOT).as_posix()

def main():
    assert not OUT.exists(), "Derived revision exists; never overwrite."
    first = read(FIRST)
    second = read(SECOND)
    assert first["T0_utc"] == "2026-10-03T07:18:08.027012Z"
    by_id = {}
    zero = []
    input_hashes = {rel(FIRST): sha(FIRST), rel(SECOND): sha(SECOND)}
    for batch in first["batches"]:
        ledger_path = ROOT / batch["latest_unit_ledger"]
        input_hashes[rel(ledger_path)] = sha(ledger_path)
        for row in read(ledger_path):
            if row.get("zero_component"):
                zero.append(row["unit_id"])
                continue
            uid = row["unit_id"]
            assert uid not in by_id
            stratum = row.get("technical_checks", {}).get("stratum") if batch["batch"] == 1 else row.get("stratum")
            assert stratum in ("U", "H", None)
            by_id[uid] = {"stratum": stratum, "formal_status": row["formal_status"],
                           "exclusion_reason": row.get("primary_reason"),
                           "stratum_basis": "technical_checks.stratum" if batch["batch"] == 1 else "unit_ledger.stratum",
                           "source_ledger": rel(ledger_path)}
    rows = []
    for parent in first["records"]:
        for item in parent["review_units"]:
            if item["zero_component"]:
                continue
            uid = item["unit_id"]
            source = by_id.pop(uid)
            assert source["formal_status"] == item["formal_status"]
            rows.append({"global_rank": parent["processing_rank"], "batch": parent["batch"],
                         "source_id": parent["parent_id"], "unit_id": uid,
                         "original_query": parent["original_query"], **source})
    assert not by_id and len(rows) == 298 and len(zero) == 1
    for item in second:
        rows.append({"global_rank": item["global_rank"], "batch": 4,
                     "source_id": item["source_id"], "unit_id": item["unit_id"],
                     "original_query": item["original_query"],
                     "stratum": item["stratum"], "formal_status": item["formal_status"],
                     "exclusion_reason": item["primary_exclusion_reason"],
                     "stratum_basis": "user_confirmed_U_override" if item["global_rank"] == 494 else "closeout_unit_ledger.stratum",
                     "source_ledger": rel(SECOND)})
    assert len(rows) == 598 and len({r["unit_id"] for r in rows}) == 598
    assert all(r["formal_status"] in ("PASS", "EXCLUDED_PRE_RUN") for r in rows)
    assert all(r["stratum"] in ("U", "H") for r in rows if r["formal_status"] == "PASS")
    rows.sort(key=lambda r: (r["global_rank"], r["unit_id"].encode("utf-8")))
    groups = {"first250": rows[:298], "next250": rows[298:], "first500": rows}
    assert all(r["global_rank"] <= 250 for r in groups["first250"])
    assert all(r["global_rank"] >= 251 for r in groups["next250"])
    counts = {name: {status: {stratum: sum(r["formal_status"] == status and r["stratum"] == stratum for r in group)
                              for stratum in ("U", "H", None)}
                     for status in ("PASS", "EXCLUDED_PRE_RUN")}
              for name, group in groups.items()}
    assert counts["first250"]["PASS"] == {"U": 10, "H": 135, None: 0}
    assert counts["next250"]["PASS"] == {"U": 13, "H": 115, None: 0}
    assert counts["first500"]["PASS"] == {"U": 23, "H": 250, None: 0}
    assert counts["first500"]["EXCLUDED_PRE_RUN"] == {"U": 48, "H": 242, None: 35}
    assert Counter(r["formal_status"] for r in rows) == {"PASS": 273, "EXCLUDED_PRE_RUN": 325}
    assert all(r["global_rank"] <= 50 for r in rows if r["stratum"] is None)
    OUT.mkdir(parents=True)
    csv_path = OUT / "COMPONENT_UH_CLASSIFICATION.csv"
    fields = ("global_rank", "batch", "source_id", "unit_id", "original_query", "stratum",
              "formal_status", "exclusion_reason", "stratum_basis", "source_ledger")
    with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    u_pass = [r for r in rows if r["stratum"] == "U" and r["formal_status"] == "PASS"]
    md = ["# CP1 已处理500条的U/H分层核对", "",
          "本文件仅把现有收口台账作只读投影；不重判资格、不冻结全框、不选题或排序。",
          "分层对象为有效组件，非父记录。第一批有1条零组件排除父记录，未计入598个有效组件。", "",
          "| 范围 | U PASS | H PASS | U排除 | H排除 | 排除且未分层 | 有效组件 |",
          "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for key, label in (("first250", "总序1–250"), ("next250", "总序251–500"), ("first500", "累计1–500")):
        x = counts[key]; n = sum(sum(v.values()) for v in x.values())
        md.append(f"| {label} | {x['PASS']['U']} | {x['PASS']['H']} | {x['EXCLUDED_PRE_RUN']['U']} | {x['EXCLUDED_PRE_RUN']['H']} | {x['EXCLUDED_PRE_RUN'][None]} | {n} |")
    md += ["", "U是可被同一实体/关系的后来状态替代的事实，要求明确时间锚点；H是已完成事件或其他固定历史事实。年份本身不决定U/H。",
           "", "现有U类PASS组件仅23个。即使每个来自不同题族，可选U代表的上界也只有23，低于协议计划的40；题族去重只能保持或降低数量，缺口至少17。H类250个PASS组件不因此自动填补U名额。", "",
           "## U类PASS组件逐项", "", "| 总序 | 组件ID | 原始问题 |", "| ---: | --- | --- |"]
    for row in u_pass:
        md.append(f"| {row['global_rank']} | `{row['unit_id']}` | {row['original_query'].replace('|', '\\|')} |")
    md += ["", "完整的598个组件（含所有H类PASS及排除项）的总序、题目、U/H、协议状态和排除理由见 `COMPONENT_UH_CLASSIFICATION.csv`。", "",
           "H类250个PASS组件的逐项人类可读清单见 `H_PASS_COMPONENTS.md`。", "",
           "第一批总序1–50有35个有效组件因结构性排除而未登记U/H；这不是35个待审核组件，也不能计入任一分层的可选容量。", ""]
    report = OUT / "CP1_UH_SCREENING_SUMMARY.md"
    report.write_text("\n".join(md), encoding="utf-8")
    h_pass = [r for r in rows if r["stratum"] == "H" and r["formal_status"] == "PASS"]
    assert len(h_pass) == 250
    h_lines = ["# CP1 H类PASS组件逐项清单", "",
               "从已收口台账只读投影；此清单不作题族代表选择或排名。", "",
               "| 总序 | 组件ID | 原始问题 |", "| ---: | --- | --- |"]
    h_lines.extend(f"| {r['global_rank']} | `{r['unit_id']}` | {r['original_query'].replace('|', '\\|')} |" for r in h_pass)
    h_lines.append("")
    h_report = OUT / "H_PASS_COMPONENTS.md"
    h_report.write_text("\n".join(h_lines), encoding="utf-8")
    validation = {"created_utc": datetime.now(timezone.utc).isoformat(),
                  "input_sha256": input_hashes, "effective_components": 598,
                  "zero_component_excluded_parent_ids": zero,
                  "counts": counts, "u_pass_component_upper_bound_on_representatives": 23,
                  "u_planned_quota": 40, "u_shortfall_lower_bound": 17,
                  "full_frame_frozen": False, "selection_performed": False,
                  "real_dispatch_enabled": False,
                  "output_sha256": {rel(csv_path): sha(csv_path), rel(report): sha(report), rel(h_report): sha(h_report)}}
    (OUT / "VALIDATION.json").write_text(json.dumps(validation, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(OUT), "counts": counts, "U_PASS": 23, "H_PASS": 250}, ensure_ascii=False))

if __name__ == "__main__":
    main()
