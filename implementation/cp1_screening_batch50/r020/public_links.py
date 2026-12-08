from session import *
import requests,re,json
jobs=[('EDF_SITEMAP_XML','https://www.elizabethdolefoundation.org/sitemap.xml'),('YUGA_PUBLIC_HOME','https://www.yuga.com/'),('MOTOR_PUBLIC_HOME','https://www.motorcitycasino.com/Schedules.aspx?np=true')]
for key,url in jobs:
    p=OUT/'sources'/f'{key}.raw.txt'
    if not p.exists():
        r=requests.get(url,timeout=20);p.write_text(r.text,encoding='utf8')
        save(p.with_suffix('.access.json'),{'url':url,'access_utc':now(),'http_status':r.status_code,'response_sha256':hashlib.sha256(r.content).hexdigest(),'raw_text_sha256':sha(p),'bytes':len(r.content)})
    body=p.read_text(encoding='utf8')
    links=re.findall(r'<loc>(.*?)</loc>|(?:href|src)=[\"\']([^\"\']+)',body)
    hits=[''.join(x) for x in links if any(y in ''.join(x).lower() for y in ['savannah','guthrie','2022','hanks','history','script','press','sitemap','news','js'])]
    print(key,json.dumps(hits,ensure_ascii=True))
