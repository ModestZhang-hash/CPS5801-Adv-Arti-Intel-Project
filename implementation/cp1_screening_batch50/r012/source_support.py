"""Shared research-source helpers; all artifacts stay in the trusted batch area."""
import hashlib
import json
import re
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
import requests

ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/"outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50/next50_20261014_r001"
def now():return datetime.now(timezone.utc).isoformat()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
class Text(HTMLParser):
    def __init__(self):super().__init__();self.bits=[];self.hidden=0
    def handle_starttag(self,t,a):
        if t in ["script","style"]:self.hidden+=1
        if t in ["p","div","li","br","tr","h1","h2","h3","section"]:self.bits.append("\n")
    def handle_endtag(self,t):
        if t in ["script","style"]:self.hidden=max(0,self.hidden-1)
    def handle_data(self,s):
        if not self.hidden:self.bits.append(s)
def fetch(key,url,publisher,locator="",directory="sources"):
    target=OUT/directory;target.mkdir(exist_ok=True)
    path=target/(key+".access.json")
    if path.exists():return json.loads(path.read_text(encoding="utf-8"))
    meta={"key":key,"url":url,"publisher":publisher,"access_utc":now(),
        "examined_locator":locator,"human_examination":False,
        "snapshot_limitation":"Public-source research text extraction, not a T0 snapshot, proof of human reading or republication permission."}
    try:
        r=requests.get(url,headers={"User-Agent":"Mozilla/5.0 research-source-verification"},timeout=35)
        meta.update(http_status=r.status_code,final_url=r.url,content_type=r.headers.get("Content-Type",""),
            response_sha256=hashlib.sha256(r.content).hexdigest(),bytes=len(r.content))
        if r.ok and ("text/html" in meta["content_type"] or "text/plain" in meta["content_type"]):
            if "text/html" in meta["content_type"]:
                parser=Text();parser.feed(r.text)
                body="\n".join(s.strip() for s in "".join(parser.bits).splitlines() if s.strip())
            else:body=r.text
            p=target/(key+".txt");p.write_text(body,encoding="utf-8")
            meta.update(extracted_text_path=p.relative_to(ROOT).as_posix(),
                extracted_text_sha256=sha(p),extracted_chars=len(body),
                title=body.splitlines()[0][:250] if body.splitlines() else None)
        elif r.ok and ("json" in meta["content_type"]):
            p=target/(key+".json");p.write_bytes(r.content)
            meta.update(snapshot_path=p.relative_to(ROOT).as_posix(),snapshot_sha256=sha(p),
                retained_kind="Public source JSON response.")
        elif r.ok and (r.content.startswith(b"%PDF")):
            p=target/(key+".pdf");p.write_bytes(r.content)
            meta.update(snapshot_path=p.relative_to(ROOT).as_posix(),snapshot_sha256=sha(p),
                retained_kind="Public primary-source PDF research copy.")
        else:meta["successful_body_read"]=False
    except Exception as e:meta.update(error_type=type(e).__name__,error=str(e))
    path.write_text(json.dumps(meta,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    meta["access_metadata"]=path.relative_to(ROOT).as_posix()
    meta["access_metadata_sha256"]=sha(path)
    return meta
def save_agent(name,records,notes=None):
    path=OUT/name
    assert not path.exists(),"Keep prior decision versions."
    path.write_text(json.dumps({"created_utc":now(),"benchmark_read_before_truth_seal":False,
        "records":records,"notes":notes or []},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
