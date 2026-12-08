import requests,io,sys,json,hashlib
from datetime import datetime,timezone
from pathlib import Path
sys.path.append('C:/Users/WIN/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/Lib/site-packages')
from pypdf import PdfReader
url,key,needle=sys.argv[1:4]
out=Path(__file__).resolve().parents[3]/'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50/next150_20261008_r001'
meta={'url':url,'key':key,'access_utc':datetime.now(timezone.utc).isoformat(),'snapshot_limitation':'No full PDF or page text archived. Short factual locator only; no reproduction license asserted.','human_access':False}
try:
 r=requests.get(url,timeout=35);meta.update(http_status=r.status_code,final_url=r.url,response_sha256=hashlib.sha256(r.content).hexdigest(),bytes=len(r.content));r.raise_for_status()
 if not r.content.startswith(b'%PDF'):raise ValueError('Not PDF')
 reader=PdfReader(io.BytesIO(r.content));loc=[]
 for i,p in enumerate(reader.pages):
  ls=(p.extract_text() or '').splitlines()
  for j,l in enumerate(ls):
   if needle.lower() in l.lower():
    print('PDF page',i+1,'line',j+1,' / '.join(ls[max(0,j-2):j+3])[:1500]);loc.append({'pdf_page':i+1,'line':j+1})
 meta['needle']=needle;meta['matches']=loc
except Exception as e:meta['error']=str(e);print(type(e).__name__,str(e))
with (out/'http'/f'{key}.access.json').open('x',encoding='utf8') as f:json.dump(meta,f,ensure_ascii=False,indent=2)
