from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
import hashlib, json, re, sys, urllib.request, urllib.error

OUT = Path(__file__).resolve().parent
SOURCES = {
    'DISNEY_OPENING': 'https://thewaltdisneycompany.com/news/20th-century-studios-and-lightstorm-entertainments-avatar-the-way-of-water-debuts-at-no-1-with-441-6-million-worldwide/',
    'MOJO_RELEASE': 'https://www.boxofficemojo.com/release/rl3372254721/',
    'MOJO_GLOSSARY': 'https://help.imdb.com/article/imdbpro/industry-research/box-office-by-imdbpro-glossary/GN8HA87MT4597FSW',
    'CNSA_NAMING': 'https://www.cnsa.gov.cn/n6758824/n6759009/n6760412/n6760413/c6840433/content.html',
    'CNSA_SURFACE': 'https://www.cnsa.gov.cn/n6758824/n6759009/n6760412/n6760413/c6840376/content.html',
    'CAS_2026': 'https://www.cas.cn/syky/202604/t20260401_5105652.shtml',
    'IGG_2026': 'https://www.igg.cas.cn/xwzx/yjcg/202601/t20260108_8098880.html',
}

class Extract(HTMLParser):
    def __init__(self): super().__init__(); self.parts=[]; self.skip=0
    def handle_starttag(self,t,a):
        if t in ('script','style'): self.skip+=1
    def handle_endtag(self,t):
        if t in ('script','style'): self.skip=max(0,self.skip-1)
    def handle_data(self,d):
        if not self.skip and d.strip(): self.parts.append(d.strip())

def fetch(item):
    key,url=item
    meta={'key':key,'url':url,'started_utc':datetime.now(timezone.utc).isoformat(),'human_examination':False}
    try:
        req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0 (compatible; CP1 academic source verification)'})
        with urllib.request.urlopen(req, timeout=25) as r:
            data=r.read(); meta.update(http_status=r.status,final_url=r.url,content_type=r.headers.get('Content-Type'),response_sha256=hashlib.sha256(data).hexdigest(),response_bytes=len(data))
            charset=r.headers.get_content_charset() or 'utf-8'
        text=data.decode(charset,errors='replace'); parser=Extract();parser.feed(text)
        body='\n'.join(parser.parts)
        # Preserve an access-extraction record separately from any claim that
        # the source was valid, contemporaneous, or examined by a human.
        with (OUT/(key+'.extracted.txt')).open('x',encoding='utf-8',newline='\n') as f:f.write(body+'\n')
        meta.update(extracted_path=key+'.extracted.txt',extracted_sha256=hashlib.sha256((body+'\n').encode()).hexdigest(),extracted_characters=len(body),access_extraction_not_T0_snapshot=True)
        windows=[]
        for pattern in ['estimated','441.6','Domestic refers','2026','祝融号','134,100']:
            match=re.search(re.escape(pattern),body,re.I)
            if match: windows.append(body[max(0,match.start()-120):match.end()+280])
        meta['inspection_windows']=windows[:5]
    except Exception as exc:
        meta.update(error_type=type(exc).__name__,error=str(exc),successful_body_read=False)
        if isinstance(exc,urllib.error.HTTPError):meta['http_status']=exc.code
    meta['ended_utc']=datetime.now(timezone.utc).isoformat()
    with (OUT/(key+'.access.json')).open('x',encoding='utf-8',newline='\n') as f:json.dump(meta,f,ensure_ascii=False,indent=2);f.write('\n')
    return meta

if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    with ThreadPoolExecutor(max_workers=7) as pool:
        for result in pool.map(fetch,SOURCES.items()):print(json.dumps(result,ensure_ascii=False))
