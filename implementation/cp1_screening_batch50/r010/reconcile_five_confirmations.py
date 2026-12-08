"""Register five real human decisions; assess closure without executing it."""
import copy
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / "outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50"
BATCH = BASE / "next150_20261008_r001"
PREV = BATCH / "closeout_20261014_r001"
OUT = BATCH / "confirmation_reconciliation_20261014_r001"
T0 = "2026-10-03T07:18:08.027012Z"
PROTOCOL = ROOT / "docs/CP1_formal_question_selection_and_annotation_protocol_v2.5_2026-09-28.md"
DECISIONS = {
    "rgb:en_refine:210#c001": (1, "可采纳"),
    "rgb:en_int:45#c002": (2, "可采纳"),
    "rgb:en_int:1#c001": (3, "可采纳"),
    "rgb:en_fact:54#c001": (4, "可采纳"),
    "rgb:en_fact:39#c001": (5, "不采纳"),
}
USER_REVIEW = "经过我的确认，1， 2， 3， 4我确认为可采纳，5.我确认为不采纳。现在我已经给出了我的人工审阅结果，接下来的整理工作需要你完成；整理完这些待确认内容后，返回你的处理结果，并告知我是否可以将前150条原始记录的处理工作正式收口。"
AUTHORITY_LIMIT = "你只需要在完成5项待确认的内容处理后，分析评估并告知我现阶段是否具备可以将150条原始记录处理工作完整收口的条件，向我征求确认收口操作的正式授权。"


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rh(obj):
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True,
        separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()


def rehash(obj):
    obj["record_sha256"] = rh({k: v for k, v in obj.items() if k != "record_sha256"})


def rel(path):
    return path.relative_to(ROOT).as_posix()


def save(name, obj):
    with (OUT / name).open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(obj, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def main():
    assert not OUT.exists(), "Preserve completed revisions; choose a new revision."
    now = datetime.now(timezone.utc).isoformat()
    old_state = read(PREV / "RECONCILED_STATE.json")
    old_units = read(PREV / "UNIT_LEDGER.json")
    old_truths = read(PREV / "TRUTH_RECORDS.json")
    old_parents = read(PREV / "PARENT_LEDGER.json")
    old_approvals = read(PREV / "HUMAN_APPROVAL_RECEIPTS.json")
    assert old_state["parents"] == 150 and old_state["components"] == 180
    assert Counter(u["formal_status"] for u in old_units) == {
        "PASS": 91, "EXCLUDED_PRE_RUN": 77, "PENDING_SCREEN": 12}
    assert old_state["T0_utc"] == T0
    assert sha(PROTOCOL) == old_state["protocol_sha256"]
    protected = list(BASE.rglob("*"))
    protected = [p for p in protected if p.is_file()]
    protected += [PROTOCOL, ROOT / "outputs/cp1_isolation/r001/ACTIVE_BOUNDARY.json",
        ROOT / "outputs/cp1_isolation/r001/FROZEN_BASELINE_v2.json"]
    preservation = [{"path": rel(p), "sha256": sha(p)} for p in sorted(set(protected))]
    OUT.mkdir()
    save("PRESERVATION_BASELINE.json", preservation)
    save("AUTHORIZATION.json", {
        "recorded_utc": now, "user_instruction_verbatim": AUTHORITY_LIMIT,
        "scope": "Register only five human decisions; assess whether ranks51-200 can close.",
        "five_decision_reconciliation_authorized": True,
        "formal_batch_closeout_authorized": False,
        "formal_batch_closeout_performed": False,
        "prior_closeout_authorization_not_reused_for_new_finalization": True,
        "new_source_lookup_authorized": False, "selection_authorized": False,
        "real_dispatch_enabled": False,
    })
    old_map = {u["unit_id"]: u for u in old_units}
    old_truth_map = {t["unit_id"]: t for t in old_truths}
    decisions = []
    for uid, (number, decision) in DECISIONS.items():
        u = old_map[uid]
        assert u["formal_status"] == "PENDING_SCREEN" and u["required_owner_action"]
        decisions.append({
            "confirmation_number": number, "unit_id": uid,
            "batch_rank": u["batch_rank"], "component_ordinal": u["component_ordinal"],
            "human_decision": decision, "question": u["closeout_wording"],
            "reference_answer": old_truth_map[uid]["independent_answer"]
                if uid in old_truth_map else None,
        })
    receipt = {
        "version": "cp1-five-human-decisions-receipt-r010",
        "reviewer": old_state["reviewer"],
        "reviewer_identity_basis": "Same project owner and reviewer as the existing150-row human review; identity retained.",
        "human_review_date": "2026-10-14",
        "review_date_basis": "Current-day human submission in this conversation; precise source-reading time was not supplied.",
        "exact_human_examination_timestamp": None,
        "submission_recorded_utc": now, "user_message_verbatim": USER_REVIEW,
        "context_reference": rel(PREV / "TARGETED_CONFIRMATION.md"),
        "context_sha256": sha(PREV / "TARGETED_CONFIRMATION.md"),
        "interpretation": "The user explicitly submitted human review decisions for the five previously listed source/scope confirmations; not merely approval of task progress.",
        "decisions": decisions, "formal_batch_closeout_authorized": False,
    }
    save("HUMAN_CONFIRMATION_RECEIPT.json", receipt)
    receipt_path = OUT / "HUMAN_CONFIRMATION_RECEIPT.json"
    units = copy.deepcopy(old_units)
    truths = copy.deepcopy(old_truths)
    tmap = {t["unit_id"]: t for t in truths}
    approvals = copy.deepcopy(old_approvals)
    updates = []
    for u in units:
        uid = u["unit_id"]
        if uid not in DECISIONS:
            continue
        number, decision = DECISIONS[uid]
        u["latest_human_confirmation"] = {
            "confirmation_number": number, "human_decision": decision,
            "reviewer": receipt["reviewer"], "human_review_date": receipt["human_review_date"],
            "evidence_reference": rel(receipt_path), "evidence_sha256": sha(receipt_path),
        }
        u["required_owner_action"] = None
        u.pop("pending_explanation", None)
        u["final_review_conclusion"] = decision
        u["final_review_conclusion_actor"] = "Human reviewer via explicit current chat submission"
        u["conclusion_basis"] = "Five-item actual human confirmation"
        if decision == "可采纳":
            assert uid == u["canonical_component_id"] and not u["prior_or_reserved_family_overlap"]
            truth = tmap[uid]
            assert truth["human_primary_examination"] is None
            assert truth["confirmed_wording"] == u["closeout_wording"]
            proof = {
                "reviewer": receipt["reviewer"],
                "actual_review_date": receipt["human_review_date"],
                "review_date_precision": receipt["review_date_basis"],
                "exact_examination_timestamp": None,
                "statement": USER_REVIEW,
                "statement_interpretation": receipt["interpretation"],
                "evidence_reference": rel(receipt_path), "evidence_sha256": sha(receipt_path),
                "context_reference": receipt["context_reference"],
                "context_sha256": receipt["context_sha256"],
                "final_human_decision": "可采纳",
                "examined_required_proposition": True,
                "confirmation_number": number,
            }
            u.update(formal_status="PASS",
                candidate_pool_status="QUALIFIED_WITHIN_REGISTERED_SCOPE",
                wording_owner_confirmed=True, primary_reason=None, all_reasons=[],
                human_primary_examination=proof)
            truth.update(formal_status="PASS", wording_owner_confirmed=True,
                human_primary_examination=copy.deepcopy(proof))
            rehash(truth)
            u["truth_record_sha256"] = truth["record_sha256"]
            approvals.append({"unit_id": uid, **proof})
        else:
            assert uid not in tmap
            u.update(formal_status="EXCLUDED_PRE_RUN", candidate_pool_status="NOT_ADMITTED",
                primary_reason="AMBIGUOUS_SCOPE", all_reasons=["AMBIGUOUS_SCOPE"])
            u["owner_nonadoption_basis"] = "User explicitly chose nonadoption for the original unspecified-platform release question; no first-release interpretation accepted."
        rehash(u)
        updates.append({
            "unit_id": uid, "batch_rank": u["batch_rank"],
            "component_ordinal": u["component_ordinal"], "human_decision": decision,
            "before_status": old_map[uid]["formal_status"], "after_status": u["formal_status"],
            "prior_record_sha256": old_map[uid]["record_sha256"],
            "current_record_sha256": u["record_sha256"],
        })
    umap = {u["unit_id"]: u for u in units}
    parents = copy.deepcopy(old_parents)
    for p in parents:
        p["components"] = [umap[uid] for uid in p["component_ids"]]
        p["formal_status_counts"] = dict(Counter(u["formal_status"] for u in p["components"]))
        p["component_review_conclusion_counts"] = dict(Counter(u["final_review_conclusion"] for u in p["components"]))
    cumulative = copy.deepcopy(read(PREV / "CUMULATIVE_FIRST200_OVERLAY.json"))
    for r in cumulative:
        if r["batch"] == "NEXT150":
            u = umap[r["unit_id"]]
            r.update(formal_status=u["formal_status"], source_record_sha256=u["record_sha256"])
    remaining = [u for u in units if u["formal_status"] == "PENDING_SCREEN"]
    assert len(remaining) == 7
    proposed = [{
        "unit_id": u["unit_id"], "batch_rank": u["batch_rank"],
        "component_ordinal": u["component_ordinal"],
        "current_status": "PENDING_SCREEN", "proposed_final_status": "EXCLUDED_PRE_RUN",
        "current_review_conclusion": u["final_review_conclusion"],
        "reason": u["closeout_explanation"],
        "current_reason_code": u["primary_reason"],
        "proposed_primary_reason": "NO_AUTHORITATIVE_TRUTH",
        "scientific_evidence_gap_resolved": False, "new_owner_source_lookup_task": False,
        "status_change_performed": False,
    } for u in remaining]
    state = {
        "version": "cp1-next150-five-confirmations-reconciled-r010",
        "created_utc": now, "scope": "Ranks51-200 only; five human confirmations registered.",
        "parents": 150, "components": 180,
        "five_confirmation_reconciliation_complete": True,
        "human_decision_counts_this_submission": {"可采纳": 4, "不采纳": 1},
        "formal_status_counts": dict(Counter(u["formal_status"] for u in units)),
        "review_conclusion_counts": dict(Counter(u["final_review_conclusion"] for u in units)),
        "qualified_strata": dict(Counter(u["stratum"] for u in units if u["formal_status"] == "PASS")),
        "unresolved_five_item_owner_actions": 0,
        "remaining_previously_documented_nonadmitted_components": 7,
        "additional_owner_source_lookup_tasks": 0,
        "ready_to_request_formal_batch_closeout_authorization": True,
        "formal_batch_closeout_authorized": False, "formal_batch_closeout_performed": False,
        "batch_formal_eligibility_closed": False, "latest_closeout_pointer_changed": False,
        "proposed_closeout_counts_not_current": {"PASS": 95, "EXCLUDED_PRE_RUN": 85, "PENDING_SCREEN": 0},
        "cumulative_first200_component_status_counts": dict(Counter(
            r["formal_status"] for r in cumulative if not r["zero_component"])),
        "first50_records_unchanged": True,
        "T0_utc": T0, "protocol_sha256": old_state["protocol_sha256"],
        "full_frame_frozen": False, "selection_authorized": False,
        "real_dispatch_enabled": False, "model_dispatch_count": 0,
        "new_source_lookup_count": 0, "real_retrieval_performed": False,
    }
    proposal = {
        "version": "cp1-next150-closeout-assessment-r010", "assessment_complete": True,
        "condition_satisfied": "Five decisions registered; every150 parent and180 component accounted for; seven scientific gaps have already documented nonadmission grounds and no new lookup task.",
        "formal_closeout_requires_new_explicit_user_authorization": True,
        "formal_closeout_performed": False,
        "proposed_scope": "Finalize the150-parent batch with95PASS and85 exclusions; record the seven existing nonadmission dispositions as terminal exclusions; publish validated final state and advance latest-closeout pointer.",
        "current_counts": state["formal_status_counts"],
        "proposed_counts_not_current": state["proposed_closeout_counts_not_current"],
        "proposed_seven_dispositions": proposed,
        "scientific_gap_closure_meaning": "Exclusion closes processing; it does not establish missing truth or certify unknown facts.",
        "full500_frame_freeze_included": False, "new50_processing_included": False,
        "selection_included": False, "real_dispatch_included": False,
    }
    for name, obj in [
        ("UNIT_LEDGER.json", units), ("TRUTH_RECORDS.json", truths),
        ("HUMAN_APPROVAL_RECEIPTS.json", approvals), ("PARENT_LEDGER.json", parents),
        ("CUMULATIVE_FIRST200_OVERLAY.json", cumulative),
        ("FIVE_DECISION_UPDATES.json", updates), ("RECONCILED_STATE.json", state),
        ("CLOSEOUT_ASSESSMENT.json", proposal),
        ("REMAINING_DISPOSITIONS_FOR_AUTHORIZATION.json", proposed),
    ]:
        save(name, obj)
    questions = [{"unit_id": u["unit_id"], "question_text": u["closeout_wording"],
        "question_text_sha256": hashlib.sha256(u["closeout_wording"].encode()).hexdigest()}
        for u in units if u["formal_status"] == "PASS"]
    save("ANSWER_FREE_WORDING.json", {
        "scope": "Trusted-controller administrative records; not exported execution inputs.",
        "questions": questions,
    })
    report = [
        "# CP1 后续150条人工确认整理结果",
        "",
        "5项人工确认已经登记：第004条组件1、第007条组件2、第017条组件1和第091条组件1可采纳；第131条组件1不采纳。四项新增合格组件沿用现有独立真值、范围及来源，并绑定本次真实人工提交；原审核表和历史材料保持原字节。",
        "",
        "本批具备申请正式收口的条件。正式收口尚未授权或执行；其余7项已有证据不足、不入池处置，仅列出拟最终排除方案，当前仍保留PENDING_SCREEN。",
        "",
        "| 指标 | 整理后的实际状态 | 正式收口拟定状态 |",
        "| --- | ---: | ---: |",
        "| 原始记录 | 150 | 150 |",
        "| 组件 | 180 | 180 |",
        "| PASS | 95 | 95 |",
        "| EXCLUDED_PRE_RUN | 78 | 85 |",
        "| PENDING_SCREEN | 7 | 0 |",
        "| 五项确认缺口 | 0 | 0 |",
        "",
        "合格组件U=5、H=90。人工身份沿用本批已有记录Xiaoqian Zhang (Joe)，本次结果提交日期2026-10-14；未生成精确来源查阅时刻。",
        "",
        "## 五项处理结果",
        "",
        "| 确认序号 | 本批记录及组件 | 内容 | 人工结论 | 整理状态 |",
        "| --- | --- | --- | --- | --- |",
        "| 1 | 004／1 | Nebraska主教练，Matt Rhule，按既定T0范围 | 可采纳 | PASS |",
        "| 2 | 007／2 | Black Adam的Ishmael扮演者，Marwan Kenzari | 可采纳 | PASS |",
        "| 3 | 017／1 | 2022 Citrus Bowl冠军，Kentucky | 可采纳 | PASS |",
        "| 4 | 091／1 | The Crown第四季实际上线，2020-11-15 | 可采纳 | PASS |",
        "| 5 | 131／1 | Assassin's Creed Valhalla发行日期范围 | 不采纳 | EXCLUDED_PRE_RUN |",
        "",
        "## 收口授权范围",
        "",
        "拟将本批第009、079、099、112、114、124条组件1及第145条组件2的既有不入池处置登记为最终排除，保留每项证据缺口、原人工结论及理由；随后形成95个合格组件、85个排除组件、0个待定组件的最终批次状态，并发布最终报告及更新批次入口。证据不足的排除不表示对应事实已被证伪。",
        "",
        "本次仅完成5项整理和收口评估。完整500条框架冻结、选题、后续50条处理及正式模型实验均不属于拟定授权范围。",
        "",
        "详细人工收据、150条父台账、180组件台账、95条真值记录、七项拟处置依据和保全校验记录均保存在本目录。",
        "",
    ]
    (OUT / "RECONCILIATION_REPORT.md").write_text("\n".join(report), encoding="utf-8")
    # Validate actual human receipt bindings, scientific provenance and authorization boundaries.
    assert Counter(u["formal_status"] for u in units) == {"PASS": 95, "EXCLUDED_PRE_RUN": 78, "PENDING_SCREEN": 7}
    assert len(parents) == 150 and len(units) == len(set(umap)) == 180
    assert [p["processing_rank"] for p in parents] == list(range(51, 201))
    assert [uid for p in parents for uid in p["component_ids"]] == [u["unit_id"] for u in units]
    assert len(truths) == len(approvals) == len(questions) == 95
    assert len({a["unit_id"] for a in approvals}) == 95
    assert Counter(u["stratum"] for u in units if u["formal_status"] == "PASS") == {"U": 5, "H": 90}
    assert sum(bool(u["required_owner_action"]) for u in units) == 0
    assert len(updates) == 5
    for u in units:
        assert u["human_review"] == old_map[u["unit_id"]]["human_review"]
        assert rh({k: v for k, v in u.items() if k != "record_sha256"}) == u["record_sha256"]
        if u["unit_id"] not in DECISIONS:
            assert u == old_map[u["unit_id"]]
    artifacts = {}
    for t in truths:
        uid = t["unit_id"]
        assert t["formal_status"] == "PASS" and t["human_primary_examination"]
        assert t["record_sha256"] == umap[uid]["truth_record_sha256"]
        assert rh({k: v for k, v in t.items() if k != "record_sha256"}) == t["record_sha256"]
        assert t["sources"] == old_truth_map[uid]["sources"]
        assert t["benchmark_comparison"] == old_truth_map[uid]["benchmark_comparison"]
        if uid in DECISIONS:
            assert sha(ROOT / t["human_primary_examination"]["evidence_reference"]) == t["human_primary_examination"]["evidence_sha256"]
        for s in t["sources"]:
            for key, hkey in [
                ("extracted_text_path", "extracted_text_sha256"),
                ("snapshot_path", "snapshot_sha256"),
                ("web_trace", "web_trace_sha256"),
                ("access_metadata", "access_metadata_sha256"),
            ]:
                if s.get(key):
                    p = (ROOT / s[key]).resolve()
                    assert p.is_relative_to(ROOT) and p.is_file() and sha(p) == s[hkey]
                    artifacts[rel(p)] = s[hkey]
    for p in parents:
        assert p["components"] == [umap[uid] for uid in p["component_ids"]]
    for r, old in zip(cumulative, read(PREV / "CUMULATIVE_FIRST200_OVERLAY.json")):
        if r["batch"] != "NEXT150":
            assert r == old
    for row in preservation:
        assert sha(ROOT / row["path"]) == row["sha256"], row["path"]
    boundary = read(ROOT / "outputs/cp1_isolation/r001/ACTIVE_BOUNDARY.json")
    assert boundary["real_dispatch_enabled"] is False and boundary["T0_utc"] == T0
    result = {
        "passed": True, "verified_utc": datetime.now(timezone.utc).isoformat(),
        "parents": 150, "components": 180, "five_decisions_registered": 5,
        "original_files_byte_unchanged": len(preservation),
        "unchanged_component_records": 175, "source_artifact_hashes_verified": len(artifacts),
        "all_original_human_fields_preserved": True,
        "four_new_PASS_bound_to_real_human_submission": True,
        "seven_pending_records_unchanged": True,
        "formal_closeout_performed": False, "latest_closeout_pointer_unchanged": True,
        "full_frame_frozen": False, "model_dispatch_count": 0,
        "status_counts": state["formal_status_counts"],
    }
    save("VALIDATION.json", result)
    manifest_files = sorted([p for p in OUT.iterdir() if p.is_file()] + [Path(__file__)])
    save("ARTIFACT_MANIFEST.json", {
        "files": [{"path": rel(p), "sha256": sha(p), "bytes": p.stat().st_size} for p in manifest_files],
        "self_excluded_to_avoid_circular_hash": True,
        "prior_closeout_pointer_not_advanced": True,
    })
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
