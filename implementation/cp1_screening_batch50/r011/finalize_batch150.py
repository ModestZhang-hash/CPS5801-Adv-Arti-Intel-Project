"""Apply explicitly approved seven exclusions, validate, then publish the batch."""
import copy
import hashlib
import json
import shutil
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / "outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50"
BATCH = BASE / "next150_20261008_r001"
PREV = BATCH / "confirmation_reconciliation_20261014_r001"
OUT = BATCH / "closeout_20261014_r002"
POINTER = BATCH / "LATEST_CLOSEOUT.json"
AUTH = "我现在正式确认并授权你按照上述方案完成接下来的收口工作"
T0 = "2026-10-03T07:18:08.027012Z"


def read(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def rel(p):
    return p.relative_to(ROOT).as_posix()


def rh(obj):
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True,
        separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()


def write(name, obj):
    (OUT / name).write_text(json.dumps(obj, ensure_ascii=False, indent=2,
        allow_nan=False) + "\n", encoding="utf-8")


def validate(pointer_updated=False):
    units = read(OUT / "UNIT_LEDGER.json")
    parents = read(OUT / "PARENT_LEDGER.json")
    old_units = {u["unit_id"]: u for u in read(PREV / "UNIT_LEDGER.json")}
    changes = read(OUT / "FINAL_DISPOSITIONS.json")
    changed_ids = {u["unit_id"] for u in changes}
    assert len(changed_ids) == len(changes) == 7
    umap = {u["unit_id"]: u for u in units}
    assert len(umap) == len(units) == 180 and len(parents) == 150
    assert Counter(u["formal_status"] for u in units) == {"PASS": 95, "EXCLUDED_PRE_RUN": 85}
    assert Counter(u["final_review_conclusion"] for u in units) == {"可采纳": 95, "不采纳": 85}
    assert [p["processing_rank"] for p in parents] == list(range(51, 201))
    assert [uid for p in parents for uid in p["component_ids"]] == [u["unit_id"] for u in units]
    for u in units:
        assert u["human_review"] == old_units[u["unit_id"]]["human_review"]
        assert u["required_owner_action"] is None
        assert rh({k: v for k, v in u.items() if k != "record_sha256"}) == u["record_sha256"]
        if u["unit_id"] not in changed_ids:
            assert u == old_units[u["unit_id"]]
        else:
            assert old_units[u["unit_id"]]["formal_status"] == "PENDING_SCREEN"
            assert u["formal_status"] == "EXCLUDED_PRE_RUN"
            assert u["closeout_explanation"] == old_units[u["unit_id"]]["closeout_explanation"]
            assert u["truth_record_sha256"] is None and u["human_primary_examination"] == old_units[u["unit_id"]]["human_primary_examination"]
    for p in parents:
        assert p["components"] == [umap[uid] for uid in p["component_ids"]]
        assert p["formal_status_counts"] == dict(Counter(u["formal_status"] for u in p["components"]))
    truths = read(OUT / "TRUTH_RECORDS.json")
    approvals = read(OUT / "HUMAN_APPROVAL_RECEIPTS.json")
    assert len(truths) == len(approvals) == 95
    assert truths == read(PREV / "TRUTH_RECORDS.json")
    assert approvals == read(PREV / "HUMAN_APPROVAL_RECEIPTS.json")
    artifacts = {}
    for t in truths:
        assert t["formal_status"] == "PASS" and t["human_primary_examination"]
        assert t["record_sha256"] == umap[t["unit_id"]]["truth_record_sha256"]
        proof = t["human_primary_examination"]
        assert sha(ROOT / proof["evidence_reference"]) == proof["evidence_sha256"]
        for s in t["sources"]:
            for key, hkey in [("extracted_text_path", "extracted_text_sha256"),
                ("snapshot_path", "snapshot_sha256"), ("web_trace", "web_trace_sha256"),
                ("access_metadata", "access_metadata_sha256")]:
                if s.get(key):
                    p = (ROOT / s[key]).resolve()
                    assert p.is_relative_to(ROOT) and sha(p) == s[hkey]
                    artifacts[rel(p)] = s[hkey]
    questions = read(OUT / "ANSWER_FREE_WORDING.json")["questions"]
    assert len(questions) == 95 and {q["unit_id"] for q in questions} == {t["unit_id"] for t in truths}
    cumulative = read(OUT / "CUMULATIVE_FIRST200_OVERLAY.json")
    prior_cumulative = read(PREV / "CUMULATIVE_FIRST200_OVERLAY.json")
    assert len(cumulative) == len(prior_cumulative) == 239
    assert Counter(r["formal_status"] for r in cumulative if not r["zero_component"]) == {
        "PASS": 117, "EXCLUDED_PRE_RUN": 120, "PENDING_SCREEN": 1}
    for r, old in zip(cumulative, prior_cumulative):
        if r["batch"] != "NEXT150":
            assert r == old
        else:
            assert r["source_record_sha256"] == umap[r["unit_id"]]["record_sha256"]
    protected = read(OUT / "PRESERVATION_BASELINE.json")
    for r in protected:
        if r["path"] == rel(POINTER) and pointer_updated:
            assert sha(OUT / "PREVIOUS_LATEST_CLOSEOUT.json") == r["sha256"]
        else:
            assert sha(ROOT / r["path"]) == r["sha256"], r["path"]
    boundary = read(ROOT / "outputs/cp1_isolation/r001/ACTIVE_BOUNDARY.json")
    state = read(OUT / "RECONCILED_STATE.json")
    assert state["T0_utc"] == boundary["T0_utc"] == T0
    assert state["protocol_sha256"] == boundary["protocol_sha256"]
    assert state["formal_batch_closeout_authorized"] is True
    assert not state["full_frame_frozen"] and not state["selection_authorized"] and not state["real_dispatch_enabled"]
    if pointer_updated:
        pointer = read(POINTER)
        assert pointer["revision"] == OUT.name
        assert sha(BATCH / pointer["state"]) == pointer["state_sha256"]
        assert state["formal_batch_closeout_performed"] is True
    return {
        "passed": True, "verified_utc": datetime.now(timezone.utc).isoformat(),
        "parents": 150, "components": 180, "formal_status_counts": {"PASS": 95, "EXCLUDED_PRE_RUN": 85, "PENDING_SCREEN": 0},
        "seven_exclusions_recorded": 7, "unchanged_component_records": 173,
        "existing_files_preserved": len(protected) - int(pointer_updated),
        "intentionally_updated_existing_files": [rel(POINTER)] if pointer_updated else [],
        "original_human_fields_preserved": True,
        "truth_and_human_approval_records_unchanged": True,
        "source_artifact_hashes_verified": len(artifacts),
        "remaining_owner_actions": 0, "first50_eligibility_unchanged": True,
        "scientific_gaps_retained_not_claimed_resolved": True,
        "formal_closeout_performed": pointer_updated,
        "full_frame_frozen": False, "real_dispatch_enabled": False,
    }


def prepare():
    assert not OUT.exists(), "Use a new revision rather than overwrite history."
    assert read(PREV / "VALIDATION.json")["passed"]
    proposal = read(PREV / "CLOSEOUT_ASSESSMENT.json")
    assert proposal["proposed_counts_not_current"] == {"PASS": 95, "EXCLUDED_PRE_RUN": 85, "PENDING_SCREEN": 0}
    files = [p for p in BASE.rglob("*") if p.is_file()]
    files += [ROOT / "docs/CP1_formal_question_selection_and_annotation_protocol_v2.5_2026-09-28.md",
        ROOT / "outputs/cp1_isolation/r001/ACTIVE_BOUNDARY.json",
        ROOT / "outputs/cp1_isolation/r001/FROZEN_BASELINE_v2.json"]
    preservation = [{"path": rel(p), "sha256": sha(p)} for p in sorted(set(files))]
    OUT.mkdir()
    write("PRESERVATION_BASELINE.json", preservation)
    shutil.copyfile(POINTER, OUT / "PREVIOUS_LATEST_CLOSEOUT.json")
    authorization = {
        "user_message_verbatim": AUTH, "recorded_utc": datetime.now(timezone.utc).isoformat(),
        "approved_proposal": rel(PREV / "CLOSEOUT_ASSESSMENT.json"),
        "approved_proposal_sha256": sha(PREV / "CLOSEOUT_ASSESSMENT.json"),
        "scope": "Finalize ranks51-200,150 parents,180 components with95PASS,85exclusions,0pending.",
        "formal_batch_closeout_authorized": True, "new_source_lookup_authorized": False,
        "first50_status_changes_authorized": False, "other300_processing_authorized": False,
        "full_frame_freeze_authorized": False, "selection_authorized": False,
        "real_dispatch_enabled": False,
    }
    write("AUTHORIZATION.json", authorization)
    units = copy.deepcopy(read(PREV / "UNIT_LEDGER.json"))
    plan = {u["unit_id"]: u for u in proposal["proposed_seven_dispositions"]}
    changes = []
    for u in units:
        if u["unit_id"] not in plan:
            continue
        old = copy.deepcopy(u)
        assert u["formal_status"] == "PENDING_SCREEN" and u["required_owner_action"] is None
        u.update(formal_status="EXCLUDED_PRE_RUN", final_review_conclusion="不采纳",
            primary_reason=plan[u["unit_id"]]["proposed_primary_reason"],
            all_reasons=list(dict.fromkeys(["NO_AUTHORITATIVE_TRUTH"] + u["all_reasons"])),
            final_review_conclusion_actor="Codex records nonadmission under explicit owner final-closeout authorization",
            conclusion_basis="Previously documented scientific gap; approved final batch exclusion")
        u.pop("pending_explanation", None)
        u["final_disposition_authority"] = {"reference": rel(OUT / "AUTHORIZATION.json"),
            "sha256": sha(OUT / "AUTHORIZATION.json")}
        u["scientific_evidence_gap_resolved"] = False
        u["record_sha256"] = rh({k: v for k, v in u.items() if k != "record_sha256"})
        changes.append({"unit_id": u["unit_id"], "batch_rank": u["batch_rank"],
            "component_ordinal": u["component_ordinal"], "prior_status": old["formal_status"],
            "final_status": u["formal_status"], "prior_review_conclusion": old["final_review_conclusion"],
            "final_disposition": "不采纳", "original_human_review": old["human_review"],
            "reason": old["closeout_explanation"], "scientific_evidence_gap_resolved": False,
            "prior_record_sha256": old["record_sha256"], "final_record_sha256": u["record_sha256"]})
    umap = {u["unit_id"]: u for u in units}
    parents = copy.deepcopy(read(PREV / "PARENT_LEDGER.json"))
    for p in parents:
        p["components"] = [umap[uid] for uid in p["component_ids"]]
        p["formal_status_counts"] = dict(Counter(u["formal_status"] for u in p["components"]))
        p["component_review_conclusion_counts"] = dict(Counter(u["final_review_conclusion"] for u in p["components"]))
        p["screening_status"] = "PASS" if any(u["formal_status"] == "PASS" for u in p["components"]) else "EXCLUDED_PRE_RUN"
        p["processing_closed"] = True
    cumulative = copy.deepcopy(read(PREV / "CUMULATIVE_FIRST200_OVERLAY.json"))
    for r in cumulative:
        if r["batch"] == "NEXT150":
            u = umap[r["unit_id"]]
            r.update(formal_status=u["formal_status"], source_record_sha256=u["record_sha256"])
    for name, obj in [("UNIT_LEDGER.json", units), ("PARENT_LEDGER.json", parents),
        ("FINAL_DISPOSITIONS.json", changes), ("CUMULATIVE_FIRST200_OVERLAY.json", cumulative)]:
        write(name, obj)
    for name in ["TRUTH_RECORDS.json", "HUMAN_APPROVAL_RECEIPTS.json", "ANSWER_FREE_WORDING.json"]:
        shutil.copyfile(PREV / name, OUT / name)
    state = {
        "version": "cp1-next150-formal-closeout-r011",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "Ranks51-200 only;150 parents and180 components.",
        "formal_batch_closeout_authorized": True, "formal_batch_closeout_performed": False,
        "publication_stage": "PREPARED_AWAITING_FINAL_VALIDATION",
        "parents": 150, "components": 180,
        "formal_status_counts": {"PASS": 95, "EXCLUDED_PRE_RUN": 85, "PENDING_SCREEN": 0},
        "final_disposition_counts": {"可采纳": 95, "不采纳": 85, "待核实": 0},
        "qualified_strata": {"U": 5, "H": 90}, "qualified_parent_count": 79,
        "qualified_family_count_provisional": 74,
        "remaining_human_confirmation_items": 0, "additional_owner_source_lookup_tasks": 0,
        "unassigned_assistant_units": 0, "batch_formal_eligibility_closed": True,
        "scientific_gaps_retained_as_exclusion_reasons": True,
        "original_human_reviews_preserved": True,
        "cumulative_first200_component_status_counts": {"PASS": 117, "EXCLUDED_PRE_RUN": 120, "PENDING_SCREEN": 1},
        "first50_eligibility_unchanged": True,
        "cumulative_pending_note": "One historical first50 nonadmitted source-failure component retained unchanged; not an outstanding task in this150-parent batch.",
        "T0_utc": T0, "protocol_sha256": read(PREV / "RECONCILED_STATE.json")["protocol_sha256"],
        "full_frame_frozen": False, "selection_authorized": False, "ranking_performed": False,
        "real_dispatch_enabled": False, "model_dispatch_count": 0,
        "new_source_lookup_count": 0, "real_retrieval_performed": False,
    }
    write("RECONCILED_STATE.json", state)
    write("PREPUBLICATION_VALIDATION.json", validate())
    print(json.dumps({"prepared": True, "output": rel(OUT), "publication_performed": False}, ensure_ascii=False))


def finish(preflight_path, gate_path):
    preflight, gate = read(preflight_path), read(gate_path)
    assert preflight["passed"] and preflight["protocol_unchanged"]
    assert preflight["existing_private_and_historical_files_unchanged"]
    assert preflight["model_dispatch_count"] == 0 and preflight["real_retrieval_performed"] is False
    assert gate["screening_boundary_verified"] is True and gate["real_dispatch_enabled"] is False
    validate()
    assert sha(POINTER) == sha(OUT / "PREVIOUS_LATEST_CLOSEOUT.json")
    shutil.copyfile(preflight_path, OUT / "FINAL_ISOLATION_PREFLIGHT.json")
    shutil.copyfile(gate_path, OUT / "FINAL_GATE.json")
    state = read(OUT / "RECONCILED_STATE.json")
    state.update(formal_batch_closeout_performed=True, publication_stage="FORMALLY_CLOSED",
        closed_utc=datetime.now(timezone.utc).isoformat(),
        final_actual_preflight=rel(preflight_path), final_actual_preflight_sha256=sha(preflight_path),
        final_gate_sha256=sha(gate_path))
    write("RECONCILED_STATE.json", state)
    report = [
        "# CP1 后续150条正式收口报告", "",
        "本批150条原始记录、180个组件已按项目负责人2026年10月14日的明确授权正式收口。最终95个组件合格、85个组件排除、0个待定；没有剩余人工确认或助手待处理任务。", "",
        "| 指标 | 最终数量 |", "| --- | ---: |",
        "| 原始记录 | 150 |", "| 组件 | 180 |", "| PASS | 95 |",
        "| EXCLUDED_PRE_RUN | 85 |", "| PENDING_SCREEN | 0 |",
        "| 合格U类／H类组件 | 5／90 |",
        "| 含合格组件的原始记录／暂定family | 79／74 |", "",
        "## 人工确认及最终处置", "",
        "第004条组件1、第007条组件2、第017条组件1、第091条组件1的人工可采纳结果已绑定真实提交及既有来源真值，计入95个PASS；第131条组件1按人工不采纳结果排除。", "",
        "本批剩余第009、079、099、112、114、124条组件1和第145条组件2已按批准方案登记为最终排除。各项缺失的命题、时间或来源证据以及原人工意见均保留。排除表示未满足入池条件，不表示事实已被证伪。", "",
        "## 校验与交付", "",
        "150条父记录与180个组件逐项对应，95条真值及人工审批记录一致，来源材料哈希和原材料保全校验通过。完整AppContainer预检和随后门禁通过；协议v2.5、既定T0和封存基线保持不变。", "",
        "本次完成的是该150条批次的处理收口。完整500条框架冻结及后续选题、实验仍按其各自门禁办理；本次没有处理后续50条或调用真实模型。", "",
        "本目录包含最终父台账、组件台账、人工审批与真值记录、七项最终排除依据、正式授权、校验结果及文件清单。", "",
    ]
    (OUT / "CLOSEOUT_REPORT.md").write_text("\n".join(report), encoding="utf-8")
    write("TASK_PROGRESS.json", {
        "formal_batch_closeout_authorized": True, "formal_batch_closeout_performed": True,
        "parents_closed": 150, "components_closed": 180,
        "formal_status_counts": state["formal_status_counts"],
        "remaining_owner_actions": 0, "remaining_assistant_actions": 0,
        "full_frame_frozen": False, "real_dispatch_enabled": False,
    })
    pointer = {
        "revision": OUT.name, "state": OUT.name + "/RECONCILED_STATE.json",
        "state_sha256": sha(OUT / "RECONCILED_STATE.json"),
        "report": OUT.name + "/CLOSEOUT_REPORT.md",
        "validation": OUT.name + "/VALIDATION.json",
        "formal_batch_closeout_performed": True,
        "historical_TASK_STATUS_json_is_delivery_snapshot": True,
        "previous_pointer_archived": OUT.name + "/PREVIOUS_LATEST_CLOSEOUT.json",
        "updated_utc": datetime.now(timezone.utc).isoformat(),
    }
    pending = BATCH / "LATEST_CLOSEOUT.r011.pending.json"
    assert not pending.exists()
    pending.write_text(json.dumps(pointer, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    pending.replace(POINTER)
    result = validate(pointer_updated=True)
    result.update(final_actual_preflight=rel(preflight_path),
        final_actual_preflight_scope=preflight["scope"],
        actual_slot_read_denials=[s["protected_file_read_denials"] for s in preflight["slots"]],
        all_future_experiments_isolated_claimed=False)
    write("VALIDATION.json", result)
    files = sorted([p for p in OUT.iterdir() if p.is_file()] + [Path(__file__), POINTER])
    write("ARTIFACT_MANIFEST.json", {
        "files": [{"path": rel(p), "sha256": sha(p), "bytes": p.stat().st_size} for p in files],
        "self_excluded_to_avoid_circular_hash": True,
        "only_existing_file_intentionally_updated": rel(POINTER),
        "previous_pointer_bytes_archived": rel(OUT / "PREVIOUS_LATEST_CLOSEOUT.json"),
    })
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] == "prepare":
        prepare()
    elif len(sys.argv) == 4 and sys.argv[1] == "finish":
        finish((ROOT / sys.argv[2]).resolve(), (ROOT / sys.argv[3]).resolve())
    else:
        raise SystemExit("Use prepare, or finish PREFLIGHT_JSON GATE_JSON.")
