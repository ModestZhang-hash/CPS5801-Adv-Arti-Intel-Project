"""Read answer fields only after independent decisions are sealed."""
import hashlib
import json
import re
import unicodedata
from datetime import datetime
from source_support import ROOT,OUT,sha,now
from assemble_batch import read,save

RAW=ROOT/"CP0-04B_Local_Execution/CP0-04B_Codex_Handoff_Package/execution/raw/rgb"
def flat(x):
    if isinstance(x,list):return [v for item in x for v in flat(item)]
    return [str(x)]
def norm(x):
    x=unicodedata.normalize("NFKD",str(x)).casefold()
    x="".join(c for c in x if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]","",x)
def parse_date(x):
    x=re.sub(r"(\d)(st|nd|rd|th)",r"\1",str(x).replace(",",""))
    x=" ".join(x.split())
    for fmt in ["%Y-%m-%d","%B %d %Y","%b %d %Y","%d %B %Y","%d %b %Y","%m/%d/%Y"]:
        try:return datetime.strptime(x,fmt).date().isoformat()
        except ValueError:pass
    return None
def equal(expected,actual):
    if norm(expected)==norm(actual):return True
    if parse_date(expected) and parse_date(expected)==parse_date(actual):return True
    # Legalcorporate suffixes and independently documented issuer product shorthand.
    aliases={"facebookinc":{"facebook","facebookincorporated"},
        "microsoft365copilot":{"copilot","microsoftcopilot"},
        "richardchildressracingrcr":{"richardchildressracing","rcr"}}
    return norm(actual) in aliases.get(norm(expected),set())
def main():
    seal=read(OUT/"INDEPENDENT_DECISION_SEAL.json")
    assert seal["before_benchmark_read"]
    for row in seal["files"]:assert sha(ROOT/row["path"])==row["sha256"]
    independent=read(OUT/"INDEPENDENT_COMPONENT_LEDGER.json")
    parents={p["source_id"]:p for p in read(OUT/"PARENT_PROJECTION.json")}
    loaded={};records=[];preserved={}
    for unit in independent["components"]:
        if unit["assistant_disposition"]!="FACT_VERIFIED":continue
        p=parents[unit["source_id"]];filename=p["source_file"]
        if filename not in loaded:
            assert sha(RAW/filename)==p["raw_file_sha256"]
            loaded[filename]=(RAW/filename).read_bytes().splitlines(keepends=True)
        line=loaded[filename][p["raw_position"]-1]
        assert hashlib.sha256(line).hexdigest()==p["raw_line_sha256_including_delimiter"]
        raw=json.loads(line)
        assert raw["query"]==p["original_query"] and str(raw["id"])==str(p["raw_id"])
        fields={k:raw[k] for k in ["asnwer1","answer1","answer2"] if k in raw}
        answer=raw["answer"]
        ordinal=unit["component_ordinal"];count=len(p["component_ids"])
        firstkey="asnwer1" if "asnwer1" in fields else "answer1"
        field=firstkey if ordinal==1 else "answer2"
        if count>1 and field in fields:
            mapped=fields[field];method="Original explicit"+field+"component field; preserved originalorder."
        elif count==1:
            mapped=answer;method="Singlecomponent originalanswer field, including all alternatives/sets."
        else:
            mapped=None;method="No uniquely bound originalcomponent field; no remapping byexpectedanswer."
        preserved[unit["source_id"]]={"raw_answer":answer,"original_component_fields":fields,
            "raw_file":(RAW/filename).relative_to(ROOT).as_posix(),"raw_file_sha256":p["raw_file_sha256"],
            "raw_position":p["raw_position"],"raw_line_sha256":p["raw_line_sha256_including_delimiter"]}
        expected=unit["truth_record"]["independent_answer"]
        comparison="BENCHMARK_UNCLEAR"
        reason="原始值已保留；组件映射、别名、范围或精度不足以判定完整等价，未补写benchmark内容。"
        if mapped is not None:
            values=flat(mapped)
            if isinstance(expected,list):
                if len(values)==len(expected) and all(any(equal(e,v) for v in values) for e in expected):
                    comparison="BENCHMARK_MATCH";reason="完整成员集合与先封存的独立来源答案一致，顺序差异不影响。"
            elif any(equal(expected,v) for v in values):
                comparison="BENCHMARK_MATCH";reason="原始完整答案或明确日期与先封存独立答案等价。"
            elif isinstance(expected,(int,float)) and len(values)==1:
                try:
                    number=float(values[0])
                    if number!=float(expected):
                        comparison="BENCHMARK_STALE_OR_WRONG";reason="原始明确数值与先封存的同口径独立数值不同；不调整题意或资格。"
                except ValueError:pass
            elif parse_date(expected) and len(values)==1 and parse_date(values[0]):
                comparison="BENCHMARK_STALE_OR_WRONG";reason="原始完整日期与同一已固定事件的独立日期不同。"
        records.append({"unit_id":unit["unit_id"],"global_rank":unit["global_rank"],
            "component_ordinal":ordinal,"raw_parent_answer":answer,"original_component_fields":fields,
            "mapped_component_answer":mapped,"mapping_method":method,"comparison":comparison,
            "explanation":reason,"compared_utc":now(),"independent_seal_sha256":sha(OUT/"INDEPENDENT_DECISION_SEAL.json"),
            "eligibility_changed_by_benchmark":False})
    save("BENCHMARK_COMPARISON.json",{"created_utc":now(),
        "independent_ledger_sha256":sha(OUT/"INDEPENDENT_COMPONENT_LEDGER.json"),
        "independent_seal_sha256":sha(OUT/"INDEPENDENT_DECISION_SEAL.json"),
        "only_source_verified_units_compared":True,"parent_answers":preserved,"components":records,
        "fake_or_positive_or_negative_evidence_exported":False,"eligibility_changed_by_benchmark":False})
    print(json.dumps({"compared_components":len(records),"comparison_counts":dict(__import__("collections").Counter(r["comparison"] for r in records))},ensure_ascii=False))
if __name__=="__main__":main()
