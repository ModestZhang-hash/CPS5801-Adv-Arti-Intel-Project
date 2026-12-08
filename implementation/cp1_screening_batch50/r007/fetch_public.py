"""Save public source access evidence only in the trusted screening directory."""
import json,hashlib,sys,re,subprocess
from pathlib import Path
from datetime import datetime,timezone
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
import requests
ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50/next150_20261008_r001'
class Text(HTMLParser):
    def __init__(self):super().__init__();self.bits=[];self.hidden=0
    def handle_starttag(self,t,a):
        if t in ['script','style']:self.hidden+=1
        if t in ['p','div','li','br','tr','h1','h2','h3','section']:self.bits.append('\n')
    def handle_endtag(self,t):
        if t in ['script','style']:self.hidden=max(0,self.hidden-1)
    def handle_data(self,s):
        if not self.hidden:self.bits.append(s)
def fetch(row):
    key=row['key'];directory=OUT/'http';directory.mkdir(exist_ok=True)
    dest=directory/(key+'.access.json')
    if dest.exists():return json.loads(dest.read_text(encoding='utf-8'))
    meta={'key':key,'url':row['url'],'access_utc':datetime.now(timezone.utc).isoformat(),'human_access':False}
    try:
        r=requests.get(row['url'],headers={'User-Agent':'Mozilla/5.0 (Windows NT 10.0; Win64; x64) research-source-verification'},timeout=35)
        meta.update(http_status=r.status_code,final_url=r.url,bytes=len(r.content),content_type=r.headers.get('Content-Type',''),response_sha256=hashlib.sha256(r.content).hexdigest())
        if r.ok and len(r.content)>100 and 'text/html' in meta['content_type']:
            p=Text();p.feed(r.text);text='\n'.join(s.strip() for s in ''.join(p.bits).splitlines() if s.strip())
            f=directory/(key+'.txt');f.write_text(text,encoding='utf-8');meta.update(extracted_text_path=str(f.relative_to(ROOT)),extracted_text_sha256=hashlib.sha256(f.read_bytes()).hexdigest(),snapshot_limitation='Normalized public HTML text extraction, not a pixel snapshot or proof of human examination; no reproduction permission is asserted.')
        elif r.ok and ('application/pdf' in meta['content_type'] or r.content.startswith(b'%PDF')):
            f=directory/(key+'.pdf');f.write_bytes(r.content)
            bundle=Path('C:/Users/WIN/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe')
            run=subprocess.run([str(bundle),'-X','utf8','-B',str(Path(__file__).with_name('extract_pdf.py')),str(f)],capture_output=True,text=True,encoding='utf-8')
            meta.update(snapshot_path=str(f.relative_to(ROOT)),snapshot_sha256=meta['response_sha256'],pdf_extract_exit_code=run.returncode,snapshot_limitation='Public issuer PDF research copy; no republication permission or human examination asserted.')
            tf=f.with_suffix('.txt')
            if tf.exists():meta.update(extracted_text_path=str(tf.relative_to(ROOT)),extracted_text_sha256=hashlib.sha256(tf.read_bytes()).hexdigest())
        elif r.ok and ('json' in meta['content_type'] or row.get('json')):
            f=directory/(key+'.json');f.write_bytes(r.content);meta.update(snapshot_path=str(f.relative_to(ROOT)),snapshot_sha256=meta['response_sha256'],snapshot_limitation='Public official API response; no human approval inferred.')
        else:meta['snapshot_limitation']='Failed/unsupported response retained as access metadata; no successful evidence claimed.'
    except Exception as e:meta.update(error_type=type(e).__name__,error=str(e))
    dest.write_text(json.dumps(meta,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return meta
def main():
    rows=json.loads((OUT/sys.argv[1]).read_text(encoding='utf-8'))
    with ThreadPoolExecutor(max_workers=5) as p:
        for r in p.map(fetch,rows):print(json.dumps({k:r.get(k) for k in ['key','http_status','bytes','error_type']},ensure_ascii=False),flush=True)
if __name__=='__main__':main()
