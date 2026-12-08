"""Reconcile the reviewed 251–500 CP1 components without changing review inputs.

This trusted research-controller script never writes to the isolated runtime and
does not select, rank, retrieve for, or dispatch experimental agents.
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / "outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50"
BATCH = BASE / "next250_20261018_r001"
FOLLOW = BATCH / "review_followups/pending13_20261022_r001"
OUT = BATCH / "closeout_20261023_r005"
FORM = BATCH / "CP1_batch250_screening.md"
REFORM = FOLLOW / "CP1_pending13_re_review.md"
PROTOCOL = ROOT / "docs/CP1_formal_question_selection_and_annotation_protocol_v2.5_2026-09-28.md"
T0 = "2026-10-03T07:18:08.027012Z"
REVIEWER = "Xiaoqian Zhang (Joe)"

# These answers were established in later human review or source follow-up;
# they are not copied from raw benchmark labels.
SUPPLEMENTAL_ANSWERS = {
    280: "2023-04-28", 294: "2022-10-07", 301: "2019-11-17",
    305: "2022-11-18", 307: "The Metropolitan Museum of Art, New York City",
    320: "Autumn Spice Milkshake", 338: "Savannah Guthrie",
    340: "2022-08-29", 345: "John Fuller",
    355: "thriller; heist drama", 359: "2022-10-13",
    389: "2022-04-12", 399: "approximately 21.27%",
    410: "2022-09-20", 414: "2023-01-18",
    431: "2013-09-23", 448: "Mayyas",
    463: "€405,000,000", 479: "Michael Figge",
}

# Comparison uses only the raw answer field after the independent answer is set.
BENCHMARK_SUPPLEMENTAL_STATUS = {
    280: "BENCHMARK_MATCH", 294: "BENCHMARK_MATCH", 301: "BENCHMARK_MATCH",
    305: "BENCHMARK_MATCH", 307: "BENCHMARK_MATCH", 320: "BENCHMARK_MATCH",
    338: "BENCHMARK_MATCH", 340: "BENCHMARK_MATCH", 345: "BENCHMARK_MATCH",
    355: "BENCHMARK_UNCLEAR", 359: "BENCHMARK_MATCH",
    389: "BENCHMARK_STALE_OR_WRONG", 399: "BENCHMARK_STALE_OR_WRONG",
    410: "BENCHMARK_MATCH", 414: "BENCHMARK_MATCH", 431: "BENCHMARK_MATCH",
    448: "BENCHMARK_MATCH", 463: "BENCHMARK_MATCH",
    479: "BENCHMARK_STALE_OR_WRONG",
}

# Supplementary acceptances require an identifiable primary record in the
# retained materials. The remaining human acceptances are kept verbatim but
# cannot be promoted solely from a factual answer or an undocumented URL.
SUPPLEMENTAL_SOURCE_CLOSED = {280, 294, 305, 307, 320, 338, 340, 345}
SUPPLEMENTAL_UNCLOSED_REASON = {
    301: "NO_AUTHORITATIVE_TRUTH", 355: "AMBIGUOUS_SCOPE",
    359: "NO_AUTHORITATIVE_TRUTH", 389: "INVALID_SOURCE_RECORD",
    399: "INVALID_SOURCE_RECORD", 410: "INVALID_SOURCE_RECORD",
    414: "INVALID_SOURCE_RECORD", 431: "INVALID_SOURCE_RECORD",
    448: "INVALID_SOURCE_RECORD", 463: "INVALID_SOURCE_RECORD",
    479: "NO_AUTHORITATIVE_TRUTH",
}

WORDING = {
    280: "On what date did Grand Crew Season 2 end in its original NBC broadcast?",
    294: "On what date did the iPhone 14 Plus become available in stores?",
    301: "On what date did Season 3 of The Crown premiere on Netflix?",
    305: "On what date was MotorCity Cage Night XII (MotorCity Cage Fights 12) held?",
    307: "At which venue did the 2022 Met Gala take place?",
    340: "On what date did AMD formally unveil its Ryzen 7000 desktop processors?",
    355: "What is the genre of The Endgame (NBC, 2022)?",
    359: "On what date did the first Google Pixel Watch become available for purchase?",
    389: "On what date did Derry Girls Season 3 premiere in its original Channel 4 broadcast?",
    399: "By what percentage did SM Entertainment's consolidated revenue grow from 2021 to 2022?",
    410: "On what date did New Amsterdam Season 5 premiere on NBC?",
    431: "On what date did the first season of The Blacklist premiere on NBC?",
    463: f"How much was the Irish DPC fine in the Instagram children's-data case as of {T0}?",
    494: f"What is the name of China's rover on Mars as of {T0}?",
}

def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()

def rel(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()

def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))

def write(name: str, data):
    path = OUT / name
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path

def reviews(path: Path):
    text = path.read_text(encoding="utf-8-sig")
    matches = list(re.finditer(r"<!-- cp1-review-unit: ([^ ]+) -->", text))
    result = {}
    for marker in matches:
        uid = marker.group(1)
        end = text.find("<!-- /cp1-review-unit -->", marker.end())
        assert end >= 0 and uid not in result, uid
        block = text[marker.start():end]
        conclusion = re.search(r"^\| 审核结论 \| ([^|]*) \|", block, re.M)
        note = re.search(r"^\| 问题或修改 \| ([^|]*) \|", block, re.M)
        assert conclusion and note, uid
        start = text.rfind("\n## ", 0, marker.start())
        section = text[start + 1 if start >= 0 else 0:end]
        result[uid] = {
            "decision": conclusion.group(1).strip(),
            "note": note.group(1).strip(),
            "review_form": rel(path),
            "review_form_sha256": sha(path),
            "section_first_line": text.count("\n", 0, max(0, start)) + 2,
            "section_sha256": hashlib.sha256(section.encode("utf-8")).hexdigest(),
            "source_url_leads": sorted(set(re.findall(r"https?://[^)\s>]+", section))),
        }
    return result

def primary_reason(original, decision, note):
    if decision == "可采纳":
        if original["global_rank"] == 383:
            return "DUPLICATE_ALIAS"
        if original["global_rank"] == 450:
            return "AMBIGUOUS_SCOPE"
        if original["assistant_disposition"] != "FACT_VERIFIED" and original["global_rank"] not in SUPPLEMENTAL_SOURCE_CLOSED:
            return SUPPLEMENTAL_UNCLOSED_REASON[original["global_rank"]]
        return None
    if original["global_rank"] in {357, 491}:
        return "AMBIGUOUS_SCOPE"
    reason = original.get("assistant_proposed_primary_exclusion_reason")
    if reason in {"INVALID_SOURCE_RECORD", "PRIOR_EXPOSURE", "RESERVED_FAMILY",
                  "DUPLICATE_ALIAS", "AMBIGUOUS_SCOPE", "MULTIPART_UNSPLITTABLE",
                  "NO_AUTHORITATIVE_TRUTH", "SOURCE_CONFLICT"}:
        return reason
    if original.get("prior_or_reserved_family_overlap"):
        return "PRIOR_EXPOSURE"
    disposition = original["assistant_disposition"]
    if disposition == "DUPLICATE_ALIAS":
        return "DUPLICATE_ALIAS"
    if disposition == "PRIOR_FAMILY_OVERLAP":
        return "PRIOR_EXPOSURE"
    if "范围" in note or "歧义" in note or disposition == "AMBIGUOUS_SCOPE":
        return "AMBIGUOUS_SCOPE"
    return "NO_AUTHORITATIVE_TRUTH"

def main():
    assert sha(PROTOCOL) == "1606d900490ae65785aff3307a90c52fd36820691e54eda2d16a1e099c10c9d1"
    assert not OUT.exists(), "Closeout revision exists; do not overwrite it"
    original = read(BATCH / "COMPONENT_LEDGER.json")
    assert original["T0_utc"] == T0 and len(original["components"]) == 300
    parents = read(BATCH / "PARENT_LEDGER.json")
    catalog = read(BATCH / "SOURCE_CATALOG.json")
    raw_dir = ROOT / "CP0-04B_Local_Execution/CP0-04B_Codex_Handoff_Package/execution/raw/rgb"
    raw_answers = {}
    for filename in ("en_fact.json", "en_int.json", "en_refine.json"):
        path = raw_dir / filename
        prefix = "rgb:" + path.stem + ":"
        for line in path.read_bytes().splitlines(keepends=True):
            raw = json.loads(line.decode("utf-8-sig"))
            raw_answers[prefix + str(raw["id"])] = raw["answer"]
    first = reviews(FORM)
    second = reviews(REFORM)
    ids = {r["unit_id"] for r in original["components"]}
    assert set(first) == ids and len(first) == 300
    assert len(second) == 13 and all(first[uid]["decision"] == "待核实" for uid in second)
    assert all(r["decision"] in {"可采纳", "不采纳", "待核实"} for r in first.values())
    assert all(r["decision"] in {"可采纳", "不采纳"} for r in second.values())
    source_checks = []
    for key, source in catalog.items():
        for path_key, hash_key in (("text_path", "text_sha256"),
                                   ("access_metadata", "access_metadata_sha256")):
            if source.get(path_key) and source.get(hash_key):
                path = ROOT / source[path_key]
                assert path.is_file() and sha(path) == source[hash_key], (key, path_key)
                source_checks.append({"source_key": key, "artifact": source[path_key],
                                      "sha256": source[hash_key]})
    # Preserve every reviewed component, including exclusions and aliases.
    units = []
    truths = []
    wording = []
    for old in original["components"]:
        uid = old["unit_id"]
        rank = old["global_rank"]
        review = second.get(uid, first[uid])
        assert review["decision"] != "待核实", uid
        date = "2026-10-23" if uid in second and rank != 258 else "2026-10-22"
        reason = primary_reason(old, review["decision"], review["note"])
        status = "PASS" if review["decision"] == "可采纳" and reason is None else "EXCLUDED_PRE_RUN"
        answer = old.get("independent_answer") or SUPPLEMENTAL_ANSWERS.get(rank)
        if status == "PASS":
            assert answer, (rank, uid)
        new_stratum = "U" if rank == 494 else old["stratum"]
        question = WORDING.get(rank, old["proposed_execution_wording"])
        assert answer is None or answer.casefold() not in question.casefold(), (rank, uid)
        source_keys = old.get("source_keys") or []
        assert all(key in catalog for key in source_keys), uid
        source_records = []
        for key in source_keys:
            s = catalog[key]
            source_records.append({k: s.get(k) for k in (
                "key", "publisher", "title", "url", "publication_date",
                "effective_or_event_date", "access_utc", "text_path", "text_sha256",
                "access_metadata", "access_metadata_sha256", "snapshot_limitation")})
        evidence = [first[uid]] + ([second[uid]] if uid in second else [])
        supplemental_source_records = []
        if rank == 280:
            base = FOLLOW / "broadcast_terms/sources"
            for title, url, publication, access, filename, digest, locator in (
                ("Everything to Know About Grand Crew Season 2",
                 "https://www.nbc.com/nbc-insider/grand-crew-season-2-details",
                 "2023-05-04T22:03:02Z", "2026-10-22T15:34:43.098108+00:00",
                 "NBC_S2_DETAILS.txt", "760809ca124aed4ee65cf24afafe8a2d419e94a0d1c209118ce61b762cb4161b",
                 "Finale section, extracted lines 36–39 and 51"),
                ("The Big Questions We Have After Grand Crew's Season 2 Finale",
                 "https://www.nbc.com/nbc-insider/grand-crew-season-2-episode-10-finale-recap",
                 "2023-04-29T01:30:03Z", "2026-10-22T15:34:43.064360+00:00",
                 "NBC_S2_FINALE.txt", "f6bcd133658b588da98544910f14017e9b96f99bab7aae80e25e86e4075f1cb1",
                 "Opening paragraph, extracted lines 24–33")):
                path = base / filename
                assert sha(path) == digest
                supplemental_source_records.append({"publisher": "NBC / NBC Insider", "title": title,
                    "url": url, "publication_date": publication, "access_utc": access,
                    "locator": locator, "text_snapshot": rel(path), "text_sha256": digest,
                    "snapshot_limitation": "Retained extracted text, not original HTML bytes or T0 snapshot."})
        if rank == 305:
            receipt_path = FOLLOW / "human_review_receipts/record305_20261023_r002/HUMAN_REVIEW_RECEIPT.json"
            receipt = read(receipt_path)
            assert len(receipt["individually_attested_sources"]) == 2
            recheck = FOLLOW / "source_rechecks/record305_20261023_r001"
            assert sha(recheck / "ticketing/313_archive_20220925075434.response.bin") == receipt["individually_attested_sources"][0]["snapshot_response_sha256"]
            assert sha(recheck / "ticketing/313_archive_20220925075434.extracted.txt") == receipt["individually_attested_sources"][0]["snapshot_text_sha256"]
            assert sha(recheck / "regulator/LARA_RESULT_20221118.pdf") == receipt["individually_attested_sources"][1]["snapshot_pdf_sha256"]
            supplemental_source_records.extend(receipt["individually_attested_sources"])
        if rank == 320:
            access_path = FOLLOW / "source_rechecks/record320_20261023_r001/source_access.json"
            access = read(access_path)
            body_path = access_path.parent / access["snapshot"]
            assert sha(body_path) == access["sha256"]
            supplemental_source_records.append({"publisher": "Chick-fil-A", "title": "Chick-fil-A spicing up the fall",
                "url": access["url"], "publication_date": "2022-09-08",
                "access_started_utc": access["access_started_utc"],
                "snapshot_path": rel(body_path), "snapshot_sha256": access["sha256"],
                "locator": "Fall 2022 new milkshake and returning sandwich announcement."})
        if rank == 307 and old["component_ordinal"] == 1:
            supplemental_source_records.append({"publisher": "Vogue, official Met Gala red-carpet broadcaster",
                "title": "Watch the Full 2022 Met Gala Red Carpet Livestream",
                "url": "https://www.vogue.com/video/watch/watch-the-full-2022-met-gala-red-carpet-livestream",
                "publication_date": "2022-05-03", "access_date": "2026-10-23",
                "locator": "Opening live-event transcript; host identifies the steps of The Metropolitan Museum of Art in New York City.",
                "snapshot_limitation": "Official video transcript read through web tool; original video bytes not copied."})
        if rank == 340:
            supplemental_source_records.append({"publisher": "AMD", "title":
                "AMD Launches Ryzen 7000 Series Desktop Processors with Zen 4 Architecture",
                "url": "https://www.amd.com/en/newsroom/press-releases/2022-8-29-amd-launches-ryzen-7000-series-desktop-processors-.html",
                "publication_date": "2022-08-29", "access_date": "2026-10-23",
                "locator": "Official release dateline and opening paragraph; web-tool open lines 451–456",
                "evidence": "AMD states that it revealed the desktop lineup on 2022-08-29.",
                "snapshot_limitation": "Direct official web-tool reading retained as locator/access record; original page bytes not copied."})
        if rank == 345:
            source_path = FOLLOW / "source_rechecks/record345_20261023_r002/SOURCE_CATALOG.json"
            official = read(source_path)["sources"][:2]
            for record in official:
                assert sha(source_path.parent / record["snapshot"]) == record["sha256"]
            supplemental_source_records.extend(official)
        benchmark = copy.deepcopy(old["benchmark_comparison"])
        if rank in BENCHMARK_SUPPLEMENTAL_STATUS and status == "PASS":
            benchmark["parent_benchmark_answer"] = raw_answers[old["source_id"]]
            benchmark["independent_answer_sealed"] = answer
            benchmark["status"] = BENCHMARK_SUPPLEMENTAL_STATUS[rank]
            benchmark["mapped_component_benchmark"] = (
                raw_answers[old["source_id"]][old["component_ordinal"] - 1]
                if old["component_ordinal"] > 1 and isinstance(raw_answers[old["source_id"]], list)
                else raw_answers[old["source_id"]][0]
                if rank in {307, 448} and isinstance(raw_answers[old["source_id"]], list)
                else raw_answers[old["source_id"]])
            benchmark["comparison_explanation"] = (
                "Independent answer from primary-source/human review was fixed before reading "
                "the raw benchmark answer; comparison is component-specific. "
                + ("The benchmark is coarser or synonymous under the recorded scope."
                   if benchmark["status"] == "BENCHMARK_MATCH" else
                   "The raw label differs from the reviewed answer under the frozen scope."
                   if benchmark["status"] == "BENCHMARK_STALE_OR_WRONG" else
                   "Genre labels overlap; equivalence cannot be safely asserted."))
        row = {
            "unit_id": uid, "source_id": old["source_id"], "global_rank": rank,
            "component_ordinal": old["component_ordinal"],
            "original_query": old["original_query"],
            "human_decision": review["decision"], "human_note": review["note"],
            "human_screener": REVIEWER, "human_review_date": date,
            "human_review_evidence": evidence,
            "formal_status": status, "primary_exclusion_reason": reason,
            "all_applicable_exclusion_reasons": [reason] if reason else [],
            "assistant_initial_disposition": old["assistant_disposition"],
            "assistant_initial_source_gap_overridden_by_review":
                status == "PASS" and old["assistant_disposition"] != "FACT_VERIFIED",
            "canonical_component_id": old["canonical_component_id"],
            "family_id": old["family_id"],
            "prior_or_reserved_family_overlap": old["prior_or_reserved_family_overlap"],
            "exposure": old["exposure"], "stratum": new_stratum,
            "T0_utc": T0, "frozen_wording_for_this_screened_component": question if status == "PASS" else None,
            "independent_answer": answer if status == "PASS" else None,
            "assistant_source_keys": source_keys,
            "assistant_source_records": source_records,
            "supplemental_primary_source_records": supplemental_source_records,
            "assistant_examined_locator": old.get("examined_locator"),
            "benchmark_comparison": benchmark,
            "review_scope_note": "Human review decision is preserved; formal eligibility is separately assessed.",
            "real_dispatch_enabled": False,
        }
        if rank == 305:
            row["supplemental_primary_source_receipt"] = rel(FOLLOW / "human_review_receipts/record305_20261023_r002/HUMAN_REVIEW_RECEIPT.json")
        if rank == 345:
            row["temporal_evidence_limitation"] = (
                "Human confirmed the office-holder as of 2026-10-23; official before/after "
                "material supports continuity, but no single T0-day archived staff page is claimed. "
                "No additional user link is requested.")
            row["supplemental_official_recheck"] = rel(FOLLOW / "source_rechecks/record345_20261023_r002/SOURCE_CATALOG.json")
        if rank == 494:
            row["stratum_override_basis"] = "User explicitly confirmed U on 2026-10-23; original question has no 'first'."
        units.append(row)
        if status == "PASS":
            truths.append({k: row[k] for k in ("unit_id", "source_id", "global_rank", "stratum",
                "T0_utc", "frozen_wording_for_this_screened_component", "independent_answer",
                "assistant_source_records", "supplemental_primary_source_records", "assistant_source_keys", "assistant_examined_locator",
                "human_screener", "human_review_date", "human_review_evidence",
                "benchmark_comparison", "canonical_component_id", "family_id", "exposure")})
            wording.append({"unit_id": uid, "global_rank": rank, "stratum": new_stratum,
                            "question": question,
                            "question_sha256": hashlib.sha256(question.encode("utf-8")).hexdigest(),
                            "answer_free": True})
    by_id = {u["unit_id"]: u for u in units}
    reconciled_parents = []
    for p in parents:
        q = copy.deepcopy(p)
        q["component_statuses"] = {uid: by_id[uid]["formal_status"] for uid in p["component_ids"]}
        q["component_human_decisions"] = {uid: by_id[uid]["human_decision"] for uid in p["component_ids"]}
        q["screening_status"] = "RECONCILED"
        reconciled_parents.append(q)
    assert [p["processing_rank"] for p in reconciled_parents] == list(range(251, 501))
    counts = {"parents": len(reconciled_parents), "components": len(units),
              "human_decisions": dict(Counter(u["human_decision"] for u in units)),
              "formal_statuses": dict(Counter(u["formal_status"] for u in units)),
              "primary_exclusions": dict(Counter(u["primary_exclusion_reason"] for u in units if u["primary_exclusion_reason"]))}
    assert counts["human_decisions"] == {"可采纳": 141, "不采纳": 159}
    assert counts["formal_statuses"] == {"PASS": 128, "EXCLUDED_PRE_RUN": 172}
    exceptions = [u for u in units if u["human_decision"] == "可采纳" and u["formal_status"] != "PASS"]
    assert [u["global_rank"] for u in exceptions] == [301, 355, 359, 383, 389, 399, 410, 414, 431, 448, 450, 463, 479]
    before = {rel(p): sha(p) for p in (FORM, REFORM, PROTOCOL,
        BATCH / "COMPONENT_LEDGER.json", BATCH / "PARENT_LEDGER.json",
        BATCH / "SOURCE_CATALOG.json")}
    OUT.mkdir(parents=True)
    write("UNIT_LEDGER.json", units)
    write("PARENT_LEDGER.json", reconciled_parents)
    write("RESTRICTED_TRUTH_RECORDS.json", truths)
    write("ANSWER_FREE_WORDING.json", wording)
    state = {"created_utc": datetime.now(timezone.utc).isoformat(),
             "protocol_sha256": sha(PROTOCOL), "T0_utc": T0,
             "scope": "raw parent ranks 251–500 only", "counts": counts,
             "human_accept_but_formally_excluded": [{"rank": u["global_rank"], "unit_id": u["unit_id"],
                "reason": u["primary_exclusion_reason"]} for u in exceptions],
             "input_sha256": before, "source_artifact_checks": len(source_checks),
             "screening_closeout_complete": True,
             "full_first500_selection_or_ranking_performed": False,
             "full_frame_frozen": False, "real_dispatch_enabled": False}
    write("RECONCILED_STATE.json", state)
    write("SOURCE_ARTIFACT_CHECKS.json", source_checks)
    first250_path = BASE / "consolidated_first250_20261017_r001/CP1_first250_raw_record_processing_list.json"
    first250 = read(first250_path)
    assert first250["T0_utc"] == T0 and first250["protocol_sha256"] == sha(PROTOCOL)
    assert first250["raw_record_count"] == 250 and first250["effective_component_status_counts"] == {"PASS": 145, "EXCLUDED_PRE_RUN": 153}
    write("FIRST500_SCREENING_PROGRESS.json", {
        "scope": "Read-only union of separate first250 consolidation and new 251–500 closeout; no cross-batch family freeze or selection.",
        "T0_utc": T0, "protocol_sha256": sha(PROTOCOL),
        "first250_source": rel(first250_path), "first250_source_sha256": sha(first250_path),
        "parent_records": 500, "effective_components": 598,
        "formal_statuses": {"PASS": 273, "EXCLUDED_PRE_RUN": 325},
        "additional_zero_component_excluded_parent_in_first250": 1,
        "full_frame_frozen": False, "selection_performed": False, "real_dispatch_enabled": False})
    issue_descriptions = {
        301: "Netflix第3季日期仍缺可定位的责任方原始记录；原人工备注也写明须在直接查阅后才正式采纳。",
        355: "单一genre问题仍对应thriller与heist drama两种不同层次标签，答案边界未冻结。",
        359: "已留存资料是首发预告；缺10月13日实际开售的可定位主来源正文。",
        383: "人工备注明确指定重复别名，不增加独立抽样机会。",
        389: "Channel 4首播日的具体官方节目页未进入带定位与快照的来源记录。",
        399: "人工备注引用的2023年报第5页未进入可核对来源记录，旧目录为另一份报告。",
        410: "NBC第5季首播的官方正文未进入可核对来源记录。",
        414: "Price City墓园登记第92页未进入带链接和快照哈希的来源记录。",
        431: "Sony原始公告未进入带定位和快照的来源记录。",
        448: "节目官方胜者采访未进入带定位和快照的来源记录。",
        450: "人工备注要求先明确财政年度与付款周期，当前原题缺唯一金额。",
        463: "DPC截至T0的罚款状态表未进入带定位和快照的来源记录。",
        479: "X原帖片段与7月任职资料未形成覆盖T0的可追溯任职区间。",
    }
    lines = ["# CP1 总序251–500人工筛查收口", "",
             f"- 协议：CP1 v2.5；T0 `{T0}`。", 
             f"- 人工审核：{REVIEWER}；原表 2026-10-22，13项复审分别按确认日期登记。",
             "- 250条父记录、300个组件均已对账：人工可采纳141、不采纳159；无待核实。",
             "- 协议收口：PASS 128，EXCLUDED_PRE_RUN 172；无 PENDING_SCREEN。",
             "- 13项人工可采纳未升为PASS：总序383为重复别名，450缺财政年度及付款周期；其余11项缺同一目标的完整主来源记录、T0时效证明或清晰答案范围。原人工结论全部保留，未将其改写成不采纳。",
             "- 总序494按用户确认改列U，执行题面仅补既定T0，没有加入原题不存在的first。",
             "- 总序345保留用户已确认的事实结论；来源记录明确说明没有声称取得T0当日存档页面，也不再向用户索取链接。",
             "- 本批仅完成筛查，不进行全500题族冻结、代表题抽取、排名、实验检索或真实dispatch。",
             "", "## 人工可采纳但本次协议排除", "",
             "人工事实结论与协议资格分开保留；以下不是更改人工结论。", "",
             "| 总序 | 主排除理由 | 具体缺口 |", "| --- | --- | --- |"]
    lines.extend(f"| {u['global_rank']} | `{u['primary_exclusion_reason']}` | {issue_descriptions[u['global_rank']]} |" for u in exceptions)
    lines.extend([
             "", "## 文件", "",
             "- `UNIT_LEDGER.json`：逐组件人工结论、协议状态、来源及benchmark对照。",
             "- `PARENT_LEDGER.json`：逐父记录组件对应。",
             "- `RESTRICTED_TRUTH_RECORDS.json`：仅PASS的参考答案；限可信研究控制区。",
             "- `ANSWER_FREE_WORDING.json`：仅PASS的无答案题面。",
             "- `RECONCILED_STATE.json`、`VALIDATION.json`：计数、输入哈希及校验。",
             "- `FIRST500_SCREENING_PROGRESS.json`：两批处理数量的只读合并，不代表全框冻结。", ""])
    (OUT / "CLOSEOUT_REPORT.md").write_text("\n".join(lines), encoding="utf-8")
    validation = {"valid": True, "verified_at_utc": datetime.now(timezone.utc).isoformat(),
                  "parent_ranks_contiguous": True, "unique_component_ids": len(by_id) == 300,
                  "all_human_decisions_resolved": True, "all_formal_statuses_final": True,
                  "truth_wording_pass_count_equal": len(truths) == len(wording) == 128,
                  "source_artifact_hashes_checked": len(source_checks),
                  "source_inputs_preserved": all(sha(ROOT / p) == h for p, h in before.items()),
                  "output_sha256": {p.name: sha(p) for p in OUT.iterdir() if p.is_file()}}
    assert all(v for k, v in validation.items() if isinstance(v, bool))
    write("VALIDATION.json", validation)
    print(json.dumps({"output": str(OUT), "counts": counts, "validation": validation["valid"]}, ensure_ascii=False))

if __name__ == "__main__":
    main()
