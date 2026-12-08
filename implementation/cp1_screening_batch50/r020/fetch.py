from session import *
import re
import requests,sys
from html.parser import HTMLParser
from concurrent.futures import ThreadPoolExecutor

class Text(HTMLParser):
    def __init__(self):super().__init__();self.bits=[];self.hidden=0
    def handle_starttag(self,t,a):
        if t in ('script','style'):self.hidden+=1
        if t in ('p','div','li','tr','h1','h2','h3','section','br'):self.bits.append('\n')
    def handle_endtag(self,t):
        if t in ('script','style'):self.hidden=max(0,self.hidden-1)
    def handle_data(self,s):
        if not self.hidden:self.bits.append(s)

def fetch(row):
    folder=OUT/'sources';folder.mkdir(exist_ok=True)
    dest=folder/(row['key']+'.access.json')
    if dest.exists():return read(dest)
    meta={**row,'access_utc':now(),'human_examination':False,'snapshot_limitation':'Research access/extracted text only; not a T0 snapshot or a claim of human review or republication permission.'}
    try:
        r=requests.get(row['url'],headers={'User-Agent':'Mozilla/5.0 research-source-verification'},timeout=25)
        meta.update(http_status=r.status_code,final_url=r.url,content_type=r.headers.get('Content-Type',''),response_sha256=hashlib.sha256(r.content).hexdigest(),bytes=len(r.content))
        if r.ok and 'html' in meta['content_type']:
            if r.encoding=='ISO-8859-1':r.encoding='utf-8'
            structured=re.findall(r'<script[^>]*type=[\"\']application/ld\+json[\"\'][^>]*>(.*?)</script>',r.text,re.S|re.I)
            if structured:
                sp=folder/(row['key']+'.jsonld.txt')
                with sp.open('x',encoding='utf-8',newline='\n') as f:f.write('\n'.join(structured))
                meta.update(structured_data_path=sp.relative_to(ROOT).as_posix(),structured_data_sha256=sha(sp))
            parser=Text();parser.feed(r.text)
            body='\n'.join(s.strip() for s in ''.join(parser.bits).splitlines() if s.strip())
            p=folder/(row['key']+'.txt')
            with p.open('x',encoding='utf-8',newline='\n') as f:f.write(body)
            meta.update(text_path=p.relative_to(ROOT).as_posix(),text_sha256=sha(p),extracted_chars=len(body))
        elif r.ok and r.content.startswith(b'%PDF'):
            p=folder/(row['key']+'.pdf')
            with p.open('xb') as f:f.write(r.content)
            meta.update(snapshot_path=p.relative_to(ROOT).as_posix(),snapshot_sha256=sha(p),pdf_text_extraction_pending=True)
        elif r.ok and ('json' in meta['content_type'] or 'text/plain' in meta['content_type']):
            p=folder/(row['key']+'.txt')
            with p.open('x',encoding='utf-8',newline='\n') as f:f.write(r.text)
            meta.update(text_path=p.relative_to(ROOT).as_posix(),text_sha256=sha(p),extracted_chars=len(r.text))
        else:meta['successful_body_read']=False
    except Exception as e:meta.update(error_type=type(e).__name__,error=str(e))
    save(dest,meta)
    return meta

if __name__=='__main__':
    rows=read(Path(__file__).with_name(sys.argv[1]))
    with ThreadPoolExecutor(max_workers=5) as pool:
        for meta in pool.map(fetch,rows):
            print(json.dumps({k:meta.get(k) for k in ['key','http_status','extracted_chars','error_type']},ensure_ascii=True),flush=True)
