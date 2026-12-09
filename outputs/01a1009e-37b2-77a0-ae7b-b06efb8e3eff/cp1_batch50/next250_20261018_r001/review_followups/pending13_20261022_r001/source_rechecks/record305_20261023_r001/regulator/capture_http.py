import pathlib, urllib.request, datetime, json, hashlib, concurrent.futures
base=pathlib.Path(__file__).resolve().parent
items=[
("LARA_RESULT_20221118","https://www.michigan.gov/lara/bureau-list/ucc/unarmed-combat-commission-events/2022/11/18/-/media/ABA50A3DCC474D9998580352E82DF4E2.ashx"),
("LARA_APPROVED_20221118","https://www.michigan.gov/lara/-/media/Project/Websites/lara/ucc/2022-Approved-Bouts/Approved-Bouts-11-18-22.pdf?hash=34805BC55A479C0594BBDC1B9449AD10&rev=6de8ee95b7404cc9add4a6dd6941ea0e"),
("LARA_APPROVED_ASHX_20221118","https://www.michigan.gov/lara/bureau-list/ucc/unarmed-combat-commission-events/2022/11/18/-/media/AA7EE2F91AFA4F7494AB282D88DD5513.ashx")
]
def capture(item):
 key,url=item
 r={"key":key,"url":url,"access_started_utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),"human_examination":False}
 try:
  with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0"}),timeout=45) as response:
   body=response.read()
   ctype=response.headers.get("Content-Type","")
   suffix=".pdf" if body.startswith(b"%PDF") else ".html"
   file=base/(key+suffix)
   file.write_bytes(body)
   r.update({"status":response.status,"content_type":ctype,"final_url":response.geturl(),"response_bytes":len(body),"response_sha256":hashlib.sha256(body).hexdigest(),"snapshot_path":str(file),"looks_like_pdf":body.startswith(b"%PDF"),"headers":dict(response.headers)})
 except Exception as e:
  r.update({"error":str(e),"error_type":type(e).__name__})
 r["access_ended_utc"]=datetime.datetime.now(datetime.timezone.utc).isoformat()
 (base/(key+".access.json")).write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding="utf-8")
 return r
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
 results=list(ex.map(capture,items))
(base/"HTTP_CAPTURE_RESULTS.json").write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding="utf-8")
print(json.dumps([{k:r.get(k) for k in ("key","status","content_type","response_bytes","response_sha256","looks_like_pdf","error")} for r in results],ensure_ascii=False,indent=2))

