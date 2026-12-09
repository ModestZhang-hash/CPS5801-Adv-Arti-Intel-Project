"""Fetch public primary-source pages into this task's trusted sports_events directory only."""
from pathlib import Path
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
import json, hashlib, urllib.request, urllib.error, socket
HERE=Path(__file__).resolve().parent
class Text(HTMLParser):
    def __init__(self): super().__init__(); self.skip=0; self.parts=[]; self.links=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag in ('script','style','noscript'): self.skip+=1
        if tag=='a' and a.get('href'): self.links.append(a['href'])
    def handle_endtag(self,tag):
        if tag in ('script','style','noscript') and self.skip: self.skip-=1
    def handle_data(self,data):
        if not self.skip and data.strip(): self.parts.append(data.strip())
def fetch(job):
    key=job['key']; url=job['url']
    meta={'key':key,'requested_url':url,'access_started_utc':datetime.now(timezone.utc).isoformat(),'method':'direct public HTTPS GET via urllib; no account login; no T0 snapshot'}
    request=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0 (compatible; research source verification)','Accept':'text/html,application/pdf;q=0.9,*/*;q=0.8'})
    try:
        try:
            response=urllib.request.urlopen(request,timeout=22)
        except urllib.error.HTTPError as e:
            response=e
        with response:
            body=response.read()
            meta.update({'http_status':response.status,'final_url':response.url,'headers':dict(response.headers),'byte_count':len(body),'response_sha256':hashlib.sha256(body).hexdigest()})
            (HERE/(key+'.response.bin')).write_bytes(body)
            meta['body_path']=key+'.response.bin'
            ct=response.headers.get('Content-Type','')
            if 'html' in ct or body.lstrip().lower().startswith((b'<!doctype html',b'<html')):
                parser=Text()
                decoded=body.decode(response.headers.get_content_charset() or 'utf-8',errors='replace')
                parser.feed(decoded)
                txt='\n'.join(parser.parts)
                (HERE/(key+'.extracted.txt')).write_text(txt,encoding='utf-8',newline='\n')
                meta.update({'extracted_text_path':key+'.extracted.txt','extracted_text_sha256':hashlib.sha256(txt.encode('utf-8')).hexdigest(),'extracted_chars':len(txt),'links':parser.links})
            meta['success_http_does_not_establish_relevant_body']=True
    except Exception as e: meta.update({'error_type':type(e).__name__,'error':str(e),'response_sha256':None,'byte_count':None})
    meta['access_completed_utc']=datetime.now(timezone.utc).isoformat()
    (HERE/(key+'.access.json')).write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf-8',newline='\n')
    return {k:v for k,v in meta.items() if k not in ('headers','links')}
import sys
job_file=sys.argv[1] if len(sys.argv)>1 else 'HTTP_JOBS.json'
summary_file=sys.argv[2] if len(sys.argv)>2 else 'HTTP_ACCESS_SUMMARY.json'
jobs=json.loads((HERE/job_file).read_text(encoding='utf-8'))
with ThreadPoolExecutor(max_workers=5) as pool: results=list(pool.map(fetch,jobs))
(HERE/summary_file).write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8',newline='\n')
print(json.dumps(results,ensure_ascii=True,indent=2))

