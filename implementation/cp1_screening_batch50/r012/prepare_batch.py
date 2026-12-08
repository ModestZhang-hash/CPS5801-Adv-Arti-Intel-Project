"""Register ranks201-250, all explicit components, before truth/benchmark lookup."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parents[3]
BASE=ROOT/"outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50"
OUT=BASE/"next50_20261014_r001"
T0="2026-10-03T07:18:08.027012Z"
SPLITS={
202:["How many titles did Iga Swiatek win in the 2022 season?","How many titles did Novak Djokovic win in the 2022 season?"],
207:["When did Rishi Sunak become Prime Minister of the UK?","When did Liz Truss become Prime Minister of the UK?"],
212:["Which movie won Best Picture at the 95th Academy Awards?","Which movie won Best International Feature Film at the 95th Academy Awards?"],
217:["What was Columbia University's QS ranking in 2023?","What was Carnegie Mellon University's QS ranking in 2023?"],
222:["When was the ChatGPT app for iOS launched?","When was the ChatGPT API launched?"],
227:["When was the 2022 Super Bowl held?","Where was the 2022 Super Bowl held?"],
232:["Who won the 2022 Nobel Prize in Economic Sciences?","Who won the 2022 Nobel Prize in Literature?"],
237:["What was the monthly price of Microsoft 365 Basic as of "+T0+"?","What was the annual price of Microsoft 365 Basic as of "+T0+"?"],
242:["What was the U.S. unemployment rate in August 2022?","What was the U.S. unemployment rate in September 2022?"],
247:["When did ACL 2023 take place?","Where did ACL 2023 take place?"],
}
U={209,211,214,215,218,226,231,237,241,245,249}
def read(p):return json.loads(p.read_text(encoding="utf-8-sig"))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(n,obj):
    with (OUT/n).open("x",encoding="utf-8",newline="\n") as f:
        json.dump(obj,f,ensure_ascii=False,indent=2);f.write("\n")
def main():
    assert not OUT.exists()
    preflight=ROOT/"outputs/cp1_isolation/r001/assessments/next50_start_20261014_r001/preflight_stdout.json"
    gate=ROOT/"outputs/cp1_isolation/r001/assessments/next50_start_20261014_r001/gate_stdout.json"
    assert read(preflight)["passed"] and read(gate)["screening_boundary_verified"]
    order=read(BASE/"processing_order.json")["all_500_in_order"]
    frame={r["source_id"]:r for r in map(json.loads,(BASE/"parent_frame_500.jsonl").read_text(encoding="utf-8").splitlines())}
    exclusion=read(BASE/"exclusion_register.json")
    prior={r["source_id"] for r in exclusion["prior_executed"]}|set(exclusion["reserved_ids"])
    protected=[p for p in BASE.rglob("*") if p.is_file()]
    protected += [ROOT/"docs/CP1_formal_question_selection_and_annotation_protocol_v2.5_2026-09-28.md",
        ROOT/"outputs/cp1_isolation/r001/ACTIVE_BOUNDARY.json",ROOT/"outputs/cp1_isolation/r001/FROZEN_BASELINE_v2.json"]
    preserved=[{"path":p.relative_to(ROOT).as_posix(),"sha256":sha(p)} for p in sorted(set(protected))]
    OUT.mkdir(); now=datetime.now(timezone.utc).isoformat()
    save("AUTHORIZATION.json",{
        "user_message":"我现在正式确认授权你开始下阶段的50条原始记录的处理工作",
        "recorded_utc":now,"scope":"Ranks201-250 only; source/truth screening assistance and one simplified human review form.",
        "T0_utc":T0,"start_preflight":preflight.relative_to(ROOT).as_posix(),
        "start_preflight_sha256":sha(preflight),"start_gate":gate.relative_to(ROOT).as_posix(),
        "formal_batch_closeout_authorized":False,"selection_authorized":False,"real_dispatch_enabled":False,
        "human_editable_fields_per_unit":["审核结论","问题或修改"],
        "review_template":(BASE/"next150_20261008_r001/CP1_batch150_screening.md").relative_to(ROOT).as_posix(),
        "actual_human_reviews_blank":True,
    })
    save("PRESERVATION_BASELINE.json",preserved)
    parents=[];components=[]
    for rank,sid in enumerate(order[200:250],201):
        p=frame[sid]; ids=[]
        questions=SPLITS.get(rank,[p["original_query"]])
        for k,q in enumerate(questions,1):
            uid=f"{sid}#c{k:03d}";ids.append(uid)
            if rank in U and rank not in SPLITS:
                q=f"As of {T0}, "+q[0].lower()+q[1:]
            components.append({"unit_id":uid,"source_id":sid,"global_rank":rank,"batch_rank":rank-200,
                "component_ordinal":k,"original_query":p["original_query"],"proposed_wording":q,
                "stratum":"U" if rank in U else "H",
                "stratum_note":"Prelookup provisional classification by requested relation; event scope ambiguity may later require a documented correction.",
                "transformation_rationale":"All expressly requested components in original order; grammar and explicit existingT0 anchoring only.",
                "direct_prior_or_reserved_source":sid in prior,
                "screening_status":"PENDING_SCREEN","human_decision":None,"human_note":None,
                "human_primary_examination":None,"real_dispatch_enabled":False})
        parents.append({**p,"processing_rank":rank,"batch_local_rank":rank-200,"component_ids":ids,
            "scope_registered_utc":now,"direct_prior_or_reserved_source":sid in prior})
    save("PARENT_PROJECTION.json",parents)
    save("COMPONENTS_PRELOOKUP.json",{"created_utc":now,"before_truth_lookup":True,
        "before_benchmark_read":True,"parents":50,"components":components})
    save("TASK_STATUS.json",{"stage":"COMPLETE_DECOMPOSITION_REGISTERED_BEFORE_LOOKUP","parents":50,
        "components":len(components),"assistant_processing_complete":False,"human_review_complete":False,
        "formal_batch_closeout_authorized":False,"formal_batch_closeout_performed":False,
        "selection_authorized":False,"real_dispatch_enabled":False})
    print(json.dumps({"parents":len(parents),"components":len(components),"output":str(OUT)},ensure_ascii=False))
if __name__=="__main__":main()
