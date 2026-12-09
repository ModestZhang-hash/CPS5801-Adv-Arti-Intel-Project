from pathlib import Path
from datetime import datetime,timezone
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from html.parser import HTMLParser
import hashlib,json,sys
class Parser(HTMLParser):
 def __init__(self):super().__init__();self.text=[];self.links=[];self.skip=0
 def handle_starttag(self,t,a):
  attrs=dict(a)
  if t in ['script','style','noscript']:self.skip+=1
  if t=='a' and attrs.get('href'):self.links.append(attrs['href'])
 def handle_endtag(self,t):
  if t in ['script','style','noscript'] and self.skip:self.skip-=1
 def handle_data(self,d):
  if not self.skip and d.strip():self.text.append(d.strip())
def capture(key,url):
 out=Path(__file__).parent;start=datetime.now(timezone.utc).isoformat()
 meta={'requested_url':url,'access_started_utc':start,'method':'PublicHTTPS GET','http_status':None}
 body=None
 try:
  req=Request(url,headers={'User-Agent':'Mozilla/5.0'})
  try:r=urlopen(req,timeout=25)
  except HTTPError as e:r=e
  with r:
   body=r.read();meta.update({'http_status':r.status,'final_url':r.url,'headers':dict(r.headers)})
 except Exception as e:meta.update({'error':str(e),'error_type':type(e).__name__})
 if body is not None:
  (out/(key+'.body')).open('xb').write(body)
  meta.update({'response_sha256':hashlib.sha256(body).hexdigest(),'bytes':len(body)})
  parser=Parser();parser.feed(body.decode('utf-8',errors='replace'))
  text='\n'.join(parser.text)
  with (out/(key+'.txt')).open('x',encoding='utf-8',newline='\n') as f:f.write(text)
  meta.update({'text_sha256':hashlib.sha256(text.encode()).hexdigest(),'links':parser.links})
 meta['access_ended_utc']=datetime.now(timezone.utc).isoformat()
 with (out/(key+'.meta.json')).open('x',encoding='utf-8',newline='\n') as f:json.dump(meta,f,ensure_ascii=False,indent=2)
 print(json.dumps({k:v for k,v in meta.items() if k not in ['headers','links']},ensure_ascii=False))
if __name__=='__main__':capture(sys.argv[1],sys.argv[2])

