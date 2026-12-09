from pathlib import Path
from html.parser import HTMLParser
import argparse,datetime,hashlib,json,urllib.request,urllib.error
class Visible(HTMLParser):
    def __init__(self):super().__init__();self.parts=[];self.suppress=0;self.links=[]
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style','noscript'):self.suppress+=1
        if tag in ('p','div','h1','h2','h3','li','br'):self.parts.append('\n')
        for k,v in attrs:
            if k=='href' and v:self.links.append(v)
    def handle_endtag(self,tag):
        if tag in ('script','style','noscript') and self.suppress:self.suppress-=1
    def handle_data(self,data):
        if not self.suppress:self.parts.append(data)
p=argparse.ArgumentParser();p.add_argument('key');p.add_argument('url');a=p.parse_args()
r=Path(__file__).resolve().parent
m={'key':a.key,'requested_url':a.url,'access_started_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'method':'Direct HTTPS GET; no credentials','request_headers':{'User-Agent':'Mozilla/5.0'},'human_examination':False,'snapshot_limitation':'Current research access; archived capture time is not publication/access time or proof of T0 state.'}
try:
    req=urllib.request.Request(a.url,headers=m['request_headers'])
    try:resp=urllib.request.urlopen(req,timeout=18)
    except urllib.error.HTTPError as e:resp=e
    with resp as x:
        b=x.read();m.update(http_status=x.status,final_url=x.geturl(),response_headers=dict(x.headers.items()));charset=x.headers.get_content_charset() or 'utf-8'
    bp=r/(a.key+'.response.bin');bp.write_bytes(b);m.update(response_path=bp.name,response_bytes=len(b),response_sha256=hashlib.sha256(b).hexdigest())
    decoded=b.decode(charset,errors='replace')
    if 'json' in m['response_headers'].get('Content-Type','').lower() or a.key.startswith('CDX'):
        text=decoded
    else:
        v=Visible();v.feed(decoded);text='\n'.join(x.strip() for x in ''.join(v.parts).splitlines() if x.strip())+'\n';m['links']=v.links
    tp=r/(a.key+'.extracted.txt');tp.write_text(text,encoding='utf-8');m.update(text_path=tp.name,text_sha256=hashlib.sha256(tp.read_bytes()).hexdigest(),extracted_chars=len(text))
except Exception as e:m.update(error_type=type(e).__name__,error=str(e))
m['access_ended_utc']=datetime.datetime.now(datetime.timezone.utc).isoformat()
(r/(a.key+'.access.json')).write_text(json.dumps(m,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({k:v for k,v in m.items() if k not in ['links','response_headers']},ensure_ascii=False))

