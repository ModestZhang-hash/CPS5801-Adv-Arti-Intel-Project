import argparse, datetime, hashlib, json, pathlib, urllib.request, urllib.error
from html.parser import HTMLParser
class Visible(HTMLParser):
    def __init__(self):
        super().__init__(); self.parts=[]; self.suppress=0
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style','noscript'): self.suppress+=1
        if tag in ('p','div','h1','h2','h3','h4','h5','li','br'): self.parts.append('\n')
    def handle_endtag(self,tag):
        if tag in ('script','style','noscript') and self.suppress: self.suppress-=1
    def handle_data(self,data):
        if not self.suppress: self.parts.append(data)
p=argparse.ArgumentParser();p.add_argument('key');p.add_argument('url');a=p.parse_args()
root=pathlib.Path(__file__).resolve().parent;dest=root/'sources';dest.mkdir(exist_ok=True)
meta={'key':a.key,'url':a.url,'access_start_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'human_examination':False,'body_download_is_not_human_review':True,'snapshot_limitation':'Research-access response bytes captured on access date; not a T0 snapshot; no claim of republication permission.'}
try:
    req=urllib.request.Request(a.url,headers={'User-Agent':'Mozilla/5.0'})
    try: response=urllib.request.urlopen(req,timeout=25)
    except urllib.error.HTTPError as err: response=err
    with response as r:
        raw=r.read(); meta.update(http_status=r.status,final_url=r.geturl(),headers=dict(r.headers.items()))
        charset=r.headers.get_content_charset() or 'utf-8'
    rawpath=dest/(a.key+'.response');rawpath.write_bytes(raw)
    meta.update(response_path=str(rawpath.relative_to(root)),response_sha256=hashlib.sha256(raw).hexdigest(),response_bytes=len(raw))
    decoded=raw.decode(charset,errors='replace');parser=Visible();parser.feed(decoded)
    text='\n'.join(line.strip() for line in ''.join(parser.parts).splitlines() if line.strip())+'\n'
    tp=dest/(a.key+'.txt');tp.write_text(text,encoding='utf-8')
    meta.update(text_path=str(tp.relative_to(root)),text_sha256=hashlib.sha256(tp.read_bytes()).hexdigest(),text_chars=len(text))
except Exception as e: meta.update(error_type=type(e).__name__,error=str(e))
meta['access_end_utc']=datetime.datetime.now(datetime.timezone.utc).isoformat()
mp=dest/(a.key+'.access.json');mp.write_text(json.dumps(meta,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps(meta,ensure_ascii=False,indent=2))

