"""Seal independent records and provenance before reading any raw benchmark."""
import copy
import hashlib
import json
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
from source_support import ROOT,OUT,sha,now

BASE=OUT.parent
def read(p):return json.loads(p.read_text(encoding="utf-8-sig"))
def save(n,o):
    with (OUT/n).open("x",encoding="utf-8",newline="\n") as f:
        json.dump(o,f,ensure_ascii=False,indent=2,allow_nan=False);f.write("\n")
def digest(o):
    return hashlib.sha256(json.dumps(o,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
class Union:
    def __init__(self):self.p={}
    def find(self,x):
        self.p.setdefault(x,x)
        if self.p[x]!=x:self.p[x]=self.find(self.p[x])
        return self.p[x]
    def join(self,a,b):
        a,b=self.find(a),self.find(b)
        if a!=b:
            lo,hi=sorted([a,b],key=lambda s:s.encode("utf-8"));self.p[hi]=lo

PATH_PAIRS=[
("extracted_text_path","extracted_text_sha256"),("snapshot_path","snapshot_sha256"),
("web_trace","web_trace_sha256"),("access_metadata","access_metadata_sha256"),
("html_snapshot","html_sha256"),("text_snapshot","text_sha256"),
("date_metadata_path","date_metadata_sha256"),("date_proof_path","date_proof_sha256"),
("date_context_path","date_context_sha256"),
]
def normalize_source(s,record,index):
    s=copy.deepcopy(s)
    key=s.get("key") or ("B_238_catalog" if record["global_rank"]==238 and index==0 else f"R{record['global_rank']}_source{index+1}")
    s["key"]=key
    if key=="B_226_model":
        s["update_date"]=s.get("publication_date");s["publication_date"]=None
        s["publication_date_correction"]="The retained page labels2025-02-27Lastupdated,notpublication."
    s["access_utc"]=s.get("access_utc") or s.get("accessed_utc") or s.get("captured_utc")
    s["url"]=s.get("url") or s.get("requested_url")
    s["title"]=s.get("title") or s.get("publisher") or key
    s["examined_locator"]=s.get("examined_locator") or s.get("locator") or record.get("examined_locator")
    if isinstance(s["examined_locator"],list):s["examined_locator"]="；".join(s["examined_locator"])
    s["publication_date"]=s.get("publication_date")
    s["effective_or_event_date"]=s.get("effective_or_event_date") or s.get("effective_date")
    s["snapshot_limitation"]=s.get("snapshot_limitation") or s.get("limitation") or s.get("examination_limitation")
    s["human_examination"]=False
    artifacts=[]
    for pkey,hkey in PATH_PAIRS:
        if not s.get(pkey):continue
        p=Path(s[pkey])
        if not p.is_absolute():p=ROOT/p
        p=p.resolve()
        assert p.is_relative_to(OUT.resolve()),(key,str(p),"Source artifact outside new trustedbatch.")
        assert p.is_file() and s.get(hkey) and sha(p)==s[hkey],(key,pkey)
        artifacts.append({"path":p.relative_to(ROOT).as_posix(),"sha256":s[hkey],"field":pkey})
        s[pkey]=p.relative_to(ROOT).as_posix()
    s["artifacts"]=artifacts
    assert s["url"] and s.get("publisher") and s["access_utc"]
    return s

def main():
    assert not (OUT/"INDEPENDENT_COMPONENT_LEDGER.json").exists()
    names=["AGENT_A_INDEPENDENT.json","AGENT_B_INDEPENDENT.json","ROOT_INDEPENDENT.json","AGENT_D_INDEPENDENT.json"]
    assert (OUT/"B_225_SUPPLEMENT.json").exists(),"Wait for targeted planned-vs-actual evidence closure."
    inputs=[];research={}
    for name in names:
        path=OUT/name;data=read(path)
        if isinstance(data,dict):
            assert data.get("benchmark_read_before_truth_seal",False) is False
            records=data["records"]
        else:
            records=data
        inputs.append({"path":path.relative_to(ROOT).as_posix(),"sha256":sha(path)})
        for r in records:
            assert r["unit_id"] not in research and r["benchmark_read"] is False
            research[r["unit_id"]]=copy.deepcopy(r)
    supp=read(OUT/"B_225_SUPPLEMENT.json")
    supplement_record=supp if supp.get("unit_id") else (supp.get("record") or supp.get("records",[None])[0])
    assert supplement_record and supplement_record["unit_id"]=="rgb:en_refine:271#c001"
    prior225=research[supplement_record["unit_id"]]
    research[supplement_record["unit_id"]].update(supplement_record)
    research[supplement_record["unit_id"]]["verified_utc"]=supplement_record.get("verified_utc",supp["created_utc"])
    research[supplement_record["unit_id"]]["source_metadata"]=prior225["source_metadata"]+supplement_record.get("source_metadata",[])
    inputs.append({"path":(OUT/"B_225_SUPPLEMENT.json").relative_to(ROOT).as_posix(),"sha256":sha(OUT/"B_225_SUPPLEMENT.json")})
    for extra in read(OUT/"ROOT_SOURCE_SUPPLEMENT.json")["records"]:
        research[extra["unit_id"]]["source_metadata"]+=extra["added_source_metadata"]
    resolution=read(OUT/"ROOT_QA_RESOLUTION.json")
    for fix in resolution["records"]:
        if fix["unit_id"]=="rgb:en_refine:91#c001":
            for s in research[fix["unit_id"]]["source_metadata"]:
                if s["key"]=="C_BLENDER":
                    s.update(date_proof_path=fix["date_proof_path"],date_proof_sha256=fix["date_proof_sha256"],
                        date_context_path=(OUT/"sources/C_BLENDER_TIMESTAMP_CONTEXT.json").relative_to(ROOT).as_posix(),
                        date_context_sha256=sha(OUT/"sources/C_BLENDER_TIMESTAMP_CONTEXT.json"))
            research[fix["unit_id"]]["reason"]="发行方HTML明确8月5日为published、8月4日为updated；原始正文称当天发布BlenderBot3项目，研究者同期论文作身份交叉确认。参考答案限官方初次公开项目发布日，不声称精确演示/API开放时刻。"
        elif fix["unit_id"]=="rgb:en_fact:94#c001":
            research[fix["unit_id"]]["identity_context"]=fix["successful_web_body_identity_context"]
    components=read(OUT/"COMPONENTS_PRELOOKUP.json")["components"]
    parents=read(OUT/"PARENT_PROJECTION.json")
    audit=read(OUT/"STRUCTURE_AUDIT_AGENT.json"); amap={u["unit_id"]:u for u in audit["units"]}
    old_family=read(Path(audit["inherited_edges_path"]))
    edges=copy.deepcopy(old_family["edges"])
    event_decisions=[]
    for e in audit["newly_suggested_edges"]:
        e=copy.deepcopy(e)
        if e["certainty"]=="PROVISIONAL":
            e.update(type="SAME_DECISIVE_EVENT",certainty="ADOPTED_CURRENT_SCOPE_EDITION_GROUPING")
            e["parent_controller_basis"]=(
                "2022WinterGames edition boundary follows existing registered wholeedition grouping; individualmedal target remains distinctequivalence butsameprovisionalselectionfamily."
                if "en_refine:23" in e["left"] else
                "2022NobelStockholm prize edition/ceremony groups economics,literature,chemistry,physics within one declarededition; not equalanswers. Thisdoesnotmerge separateNobelPeaceOslo ceremony.")
            event_decisions.append(e)
        edges.append(e)
    family=Union();equiv=Union()
    for e in edges:
        family.join(e["left"],e["right"])
        if e["type"] in ["EQUIVALENT_FACT","CANONICAL_EQUIVALENCE"]:equiv.join(e["left"],e["right"])
    for c in components:
        family.find(c["unit_id"]);equiv.find(c["unit_id"])
    exclusions=read(BASE/"exclusion_register.json")
    prior_nodes=old_family["prior_family_ids"]+[r["source_id"]+"#c001" for r in exclusions["prior_executed"]]+[sid+"#c001" for sid in exclusions["reserved_ids"]]
    overlapping={family.find(x) for x in prior_nodes}
    catalog={};rows=[];revisions=[]
    for c in components:
        uid=c["unit_id"];a=amap[uid]
        r=research.get(uid)
        if r is None:
            assert a["structural_exclusion_reasons"] and c["global_rank"]==220
            r={"unit_id":uid,"global_rank":220,"assistant_disposition":"PRIOR_FAMILY_OVERLAP",
                "independent_answer":None,"scope":"2022WorldCupgroupdraw","reason":"原始ID直接对应已执行pilotQ29；保留公开身份及family排除依据，未另查真值。",
                "source_metadata":[],"proposed_wording":c["proposed_wording"],"stratum":"H","verified_utc":now(),"benchmark_read":False}
        assert r["benchmark_read"] is False
        if r["proposed_wording"]!=c["proposed_wording"] or r["stratum"]!=c["stratum"]:
            revisions.append({"unit_id":uid,"registered_wording":c["proposed_wording"],"current_wording":r["proposed_wording"],
                "registered_stratum":c["stratum"],"current_stratum":r["stratum"],"basis":r["reason"],"benchmark_used":False})
        canonical=equiv.find(uid);fid=family.find(uid);prior=fid in overlapping
        disposition=r["assistant_disposition"];all_reasons=[]
        if prior:
            disposition="PRIOR_FAMILY_OVERLAP";all_reasons.append("PRIOR_EXPOSURE")
        if canonical!=uid:
            all_reasons.append("DUPLICATE_ALIAS")
            if not prior:disposition="DUPLICATE_ALIAS"
        if disposition=="AMBIGUOUS_SCOPE":all_reasons.append("AMBIGUOUS_SCOPE")
        if disposition=="SOURCE_UNRESOLVED":all_reasons.append("NO_AUTHORITATIVE_TRUTH")
        source_keys=[]
        for i,s in enumerate(r.get("source_metadata",[])):
            meta=normalize_source(s,r,i)
            key=meta["key"]
            if key in catalog:
                # Different components can have different body locators for the same source.
                assert catalog[key]["url"]==meta["url"]
                old= catalog[key]["examined_locator"] or ""
                if meta["examined_locator"] and meta["examined_locator"] not in old:
                    catalog[key]["examined_locator"]=old+"；"+meta["examined_locator"]
            else:catalog[key]=meta
            source_keys.append(key)
        truth=None
        if disposition=="FACT_VERIFIED":
            assert canonical==uid and not prior and r["independent_answer"] is not None and source_keys
            truth={"independent_answer":r["independent_answer"],"scope":r["scope"],
                "required_proposition":r["scope"],"answer_type":"COMPLETE_SET" if isinstance(r["independent_answer"],list) else
                    ("DATE" if isinstance(r["independent_answer"],str) and __import__("re").fullmatch(r"\d{4}-\d{2}-\d{2}",r["independent_answer"]) else "ENTITY_NUMBER_OR_DATE_WINDOW"),
                "source_keys":source_keys,"examined_locator":r["examined_locator"],
                "aliases_and_precision":r.get("aliases_and_precision") or r["scope"],
                "independent_verified_utc":r["verified_utc"],"independent_verifier":"Codex trustedunblindedresearchcontroller",
                "benchmark_not_read_when_written":True,"human_primary_examination":None}
        known_exclusion=disposition in ["PRIOR_FAMILY_OVERLAP","DUPLICATE_ALIAS","AMBIGUOUS_SCOPE"]
        row={**c,"proposed_wording":r["proposed_wording"],"stratum":r["stratum"],
            "assistant_disposition":disposition,"assistant_explanation":r["reason"],
            "source_keys":source_keys,"truth_record":truth,"conditional_source_values_not_final_truth":r.get("conditional_source_values_not_final_truth") or r.get("scope_alternatives"),
            "canonical_component_id":canonical,"family_id":fid,"prior_or_reserved_family_overlap":prior,
            "all_exclusion_reasons":all_reasons,"primary_reason":all_reasons[0] if all_reasons else None,
            "formal_status":"EXCLUDED_PRE_RUN" if known_exclusion else "PENDING_SCREEN",
            "human_decision":None,"human_note":None,"human_screener":None,"human_review_date":None,
            "human_primary_examination":None,"assistant_processing_complete":True,
            "formal_batch_closeout_performed":False,"full_500_frame_frozen":False,
            "development_exposed":True,"real_dispatch_enabled":False}
        rows.append(row)
    assert len(rows)==60 and len({r["unit_id"] for r in rows})==60
    assert [u for p in parents for u in p["component_ids"]]==[r["unit_id"] for r in rows]
    old_projection=read(BASE/"next150_20261008_r001/closeout_20261014_r002/CUMULATIVE_FIRST200_OVERLAY.json")
    overlay=[]
    for u in old_family["components"]+rows:
        uid=u["unit_id"]
        overlay.append({"unit_id":uid,"canonical_component_id":equiv.find(uid),"family_id":family.find(uid),
            "prior_or_reserved_family_overlap":family.find(uid) in overlapping,"historical_human_or_eligibility_record_modified":False})
    save("FAMILY_AND_EXPOSURE_REGISTER.json",{"created_utc":now(),"scope":"Registeredfirst250plusexistingpublicexposureanchorsonly.",
        "edges":edges,"accepted_current_scope_event_decisions":event_decisions,"components":overlay,
        "prior_family_ids":sorted(overlapping),"full_500_frame_frozen":False,"selected_representatives":[],
        "ranking_performed":False,"old_human_records_changed":False,"public_identity_checks":audit["public_identity_hash_checks"]})
    save("WORDING_AND_STRATUM_REVISION.json",{"created_utc":now(),"revisions":revisions,"benchmark_used":False})
    save("SOURCE_CATALOG.json",catalog)
    save("INDEPENDENT_COMPONENT_LEDGER.json",{"created_utc":now(),"parents":50,
        "benchmark_read":False,"inputs":inputs,"components":rows})
    save("INDEPENDENT_DECISION_SEAL.json",{"sealed_utc":now(),"before_benchmark_read":True,
        "files":[{"path":(OUT/n).relative_to(ROOT).as_posix(),"sha256":sha(OUT/n)}
            for n in ["INDEPENDENT_COMPONENT_LEDGER.json","SOURCE_CATALOG.json","FAMILY_AND_EXPOSURE_REGISTER.json","WORDING_AND_STRATUM_REVISION.json"]],
        "parents":50,"components":60,"human_reviews_blank":True})
    print(json.dumps({"components":60,"assistant_counts":dict(Counter(r["assistant_disposition"] for r in rows)),
        "formal_PASS":0,"source_catalog_count":len(catalog)},ensure_ascii=False))
if __name__=="__main__":main()
