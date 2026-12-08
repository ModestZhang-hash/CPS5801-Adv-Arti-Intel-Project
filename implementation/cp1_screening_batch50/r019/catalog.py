from workflow import *

def catalog():
    cat={}
    for p in sorted((OUT/'sources').glob('*.access.json')):
        m=read(p);key=m['key'];m['access_metadata']=p.relative_to(ROOT).as_posix();m['access_metadata_sha256']=sha(p)
        m['publication_date']=None;m['effective_or_event_date']=None
        tp=m.get('text_path')
        if tp and (ROOT/tp).exists():m['title']=(ROOT/tp).read_text(encoding='utf8').splitlines()[0] if (ROOT/tp).stat().st_size else key
        else:m['title']=key
        ep=OUT/'sources'/(key+'.pdf_extraction.json')
        if ep.exists():
            e=read(ep);m.update(pdf_extraction=ep.relative_to(ROOT).as_posix(),pdf_extraction_sha256=sha(ep),pdf_text_path=str(Path(e['text_path']).relative_to(ROOT)).replace('\\','/'),pdf_text_sha256=e['text_sha256'])
        sp=m.get('structured_data_path')
        if sp:
            t=(ROOT/sp).read_text(encoding='utf8');d=re.search(r'"datePublished"\s*:\s*"([^"]+)"',t)
            if d:m['publication_date']=d.group(1)
        m['body_download_is_not_human_review']=True
        cat[key]=m
    for x in read(OUT/'REUSE_CANDIDATES.json'):
        for s in x['sources']:
            key=s['key']
            if key in cat:continue
            cat[key]={**s,'retained_prior_source':True,'prior_truth_is_not_new_approval':True,'new_source_examination_utc':now()}
    caches=[
      ('CACHE_USOPEN2019','https://www.usopen.org/en_US/visit/history/wschamps.html','USTA','List of Past US Open Champions','web_002.txt',None),
      ('CACHE_SILENT_PRESSKIT','https://medias.unifrance.org/medias/157/134/34461/presse/silent-hill-presskit-french.pdf','Metropolitan Filmexport / Davis Films via Unifrance','Silent Hill 2006 distributor production presskit','web_063.txt',None),
      ('CACHE_PICHAI_PROXY','https://www.sec.gov/Archives/edgar/data/1652044/000130817923000736/lgoog2023_def14a.pdf','Alphabet SEC issuer filing','2023 Proxy / 2022 Summary Compensation Table','web_025.txt',None),
      ('CACHE_LALALAND_SHOP','https://shop.lionsgate.com/products/la-la-land-br','Lionsgate','La La Land BR / Product Description','web_061.txt',None),
      ('CACHE_HASBRO2026','https://investor.hasbro.com/news-releases/news-release-details/hasbro-reports-fourth-quarter-and-full-year-2025-financial','Hasbro','Hasbro Reports Fourth Quarter and Full Year 2025 Financial Results','web_048.txt','2026-02-10'),
      ('CACHE_BURBERRY2026','https://www.burberryplc.com/company/leadership-team','Burberry','Leadership Team / Joshua Schulman','web_073.txt',None),
      ('CACHE_TEACHER2021','https://newsroom.ccsd.net/juliana-urtubey-named-the-2021-national-teacher-of-the-year/','Clark County School District','Juliana Urtubey named the 2021 National Teacher of the Year','web_020.txt','2021-05-12'),
      ('CACHE_LEONARD_DOJ','https://www.justice.gov/usao-sdca/pr/fugitive-leonard-francis-back-san-diego-appears-federal-court','US Department of Justice','Fugitive Leonard Francis Back in San Diego; Appears in Federal Court','web_053.txt','2024-01-04'),
      ('CACHE_MIDJOURNEY_FOUNDER','https://www.midjourney.com/medical/faq','Midjourney','Company FAQ / question 38 founder identity only','web_064.txt','2026-09-15'),
      ('CACHE_FIFA2014','https://www.youtube.com/watch?v=ffAYByv2pLc','FIFA official channel','2014 WORLD CUP FINAL: Germany 1-0 Argentina (AET) / official text description','web_032.txt','2018-04-28'),
      ('CACHE_OLMSTED2026','https://olmsted.org/blog/2026/09/30/friends-of-olmsted-beil-house-host-on-partners-on-special-guided-tour/','Olmsted Network event organizer','Friends of Olmsted-Beil-House Host ON Partners on Special Guided Tour','web_073.txt','2026-09-30'),
      ('CACHE_LOSTARK_STEAM','https://store.steampowered.com/app/1599340/Lost_Ark/','Amazon Game Studios / Valve Steam','Lost Ark / publisher supplied product release fields','web_074.txt',None),
      ('CACHE_RTX_UNLAUNCH','https://www.nvidia.com/en-us/geforce/news/12gb-4080-unlaunch/','NVIDIA','Unlaunching The 12GB 4080','web_052.txt','2022-10-14'),
    ]
    for key,url,pub,title,fn,pd in caches:
        p=OUT/fn;assert p.exists()
        cat[key]={'key':key,'url':url,'publisher':pub,'title':title,'publication_date':pd,'effective_or_event_date':None,'access_utc':None,'trace_registered_utc':now(),'web_trace':p.relative_to(ROOT).as_posix(),'web_trace_sha256':sha(p),'access_method':'Web tool returned primary-source body/table/description text; retained complete tool response','human_examination':False,'assistant_primary_body_examination':True,'snapshot_limitation':'Hash is of the retained web-tool response, NOT an original HTML/PDF hash or a T0 snapshot. Exact per-URL access timestamp is not exposed in this trace. Direct HTTP failures, where present, are retained separately. Human must examine original source; cached body is not a search snippet or human PASS.'}
    return cat

if __name__=='__main__':
    c=catalog();save(OUT/'SOURCE_CATALOG.json',c);print(json.dumps({'sources_and_attempts':len(c)}))
