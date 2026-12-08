import json
from source_support import OUT, ROOT, sha, now

def meta(key,title,record_date,locator,description,body=True):
    p=OUT/'sources'/f'{key}.access.json'
    m=json.loads(p.read_text(encoding='utf-8'))
    m.update(title=title,record_date=record_date,publication_date=None,
             access_metadata=p.relative_to(ROOT).as_posix(),access_metadata_sha256=sha(p),
             successful_body_read=body,examined_locator=locator,
             evidence_description=description,human_examination=False)
    text=OUT/'sources'/f'{key}.extracted.txt'
    if text.exists():
        m.update(extracted_text_path=text.relative_to(ROOT).as_posix(),extracted_text_sha256=sha(text))
    return m

path=OUT/'B_225_SUPPLEMENT.json'
assert not path.exists()
sources=[
    meta('B_225_actual_augminutes','Douglas County Fair Board Minutes - August17 2023','2023-08-17',
         'All6pages read; p2Treasurer/Staffreport; p3FairReview; p4Rob comments firstweekend attendance; p5carnival sales.',
         '赛后记录直接证明2023活动已经举办，人员总结第一周末公众出席和实际销售，但没有具体写出7月28日开幕。'),
    meta('B_225_actual_septminutes','Douglas County Fair Board Minutes - September21 2023','2023-09-21',
         'All5pages read; p2-3committee review; p42023FairDebrief includingdrone showandweather emergency.',
         '活动后回顾包括已发生的无人机展示及天气应急，但未把这些事项绑定到具体开幕日期。'),
    meta('B_225_actual_septexec','Douglas County Fair Board Executive Committee Minutes - September14 2023','2023-09-14',
         'Both2pages read; firstpage2023FairandRodeoreview meeting; secondpagebudgets andfairreview articles.',
         '组织委员会为活动复盘安排会议，证实实际举办，不登记完整活动开始日期。'),
    meta('B_225_annual_web','County 2023 annual report URL attempt',None,'Attemptedannualreport path HTTP404',
         '推测年度报告地址不存在；未取得支持正文。',False)
]
calendar=json.loads((OUT/'sources/B_225_county.access.json').read_text(encoding='utf-8'))
calendar.update(publication_date='2023-07-18',effective_date='2023-07-28',
                examined_locator='Subtitle full-eventJuly28–Aug6; kickoffconcertJuly28; separatePRCAAug3–6',
                evidence_description='仅作为主办方计划日期一手依据，不自动升级为实际日期证明。',
                access_metadata=(OUT/'sources/B_225_county.access.json').relative_to(ROOT).as_posix(),
                access_metadata_sha256=sha(OUT/'sources/B_225_county.access.json'))
sources.append(calendar)
data={
    'created_utc':now(),'unit_id':'rgb:en_refine:271#c001','global_rank':225,
    'original_query':'When does the 2023 Douglas County Fair & Rodeo start?',
    'assistant_disposition':'SOURCE_UNRESOLVED','independent_answer':None,
    'conditional_calendar_start':'2023-07-28',
    'scope':'Actual start of entire2023DouglasCountyFair&Rodeo inCastleRockColorado, not PRCArodeo-only.',
    'reason':'补查官方赛后会议记录确证活动实际举办，并确认第一周末活动及开幕期无人机展示等真实事项；但没有一手材料直接给出实际首日7月28日。不能把计划日期与活动整体确曾发生的事实拼接成精确首日的直接证明。现有证据仅可靠支持计划开始日2023-07-28。',
    'source_metadata':sources,
    'human_decision':None,'human_primary_examination':None,
    'benchmark_read':False,'screening_status':'PENDING_SCREEN','real_dispatch_enabled':False,
    'original_B_seal_changed':False,
    'original_B_seal_sha256':sha(OUT/'AGENT_B_INDEPENDENT.json'),
    'supplement_overrides_calendar_only_verification_for_actual_occurrence_target':True,
    'pdf_visual_review':[
        {'path':(OUT/'sources/B_225_aug_view-4.png').relative_to(ROOT).as_posix(),
         'sha256':sha(OUT/'sources/B_225_aug_view-4.png'),'verified':'p4firstweekendattendance passage visuallychecked'},
        {'path':(OUT/'sources/B_225_sep_view-4.png').relative_to(ROOT).as_posix(),
         'sha256':sha(OUT/'sources/B_225_sep_view-4.png'),'verified':'p42023FairDebrief visuallychecked; noeventstartdate'}
    ],
    'supplemental_search_scope':'19narrowprimarydiscoveryqueries acrosscounty,fairorganizer,andCDNboardminutes;4retainedaccessattempts;3completePDFbodyreads. Nootherparentquestionsorbenchmarkopened.',
    'query_log':[
        'site.douglasco.gov "2023" "Fair & Rodeo" "July 28" -countdown',
        'site.douglas.co.us "2023" "Fair & Rodeo" "July 28"',
        'site.douglasco.gov "2023" "Fair & Rodeo" "recap"',
        'site.douglasco.gov "2023" "Fair and Rodeo" "success"',
        'site.douglasco.gov "2023" "Fair & Rodeo" "September"',
        'site.douglasco.gov "County Manager" "August 2023" fair',
        'site.douglascountyfairandrodeo.com "2023" "recap"',
        'site.cdn.saffire.com "Douglas" "2023" "July 28" "MINUTES"',
        'site.cdn.saffire.com "Douglas" "2023" "Concert" "September"',
        'site.douglasco.gov "2023" "Randy Houser" "July 28"',
        'site.douglasco.gov "2023 Fair" "Annual Report"',
        'site.douglasco.gov "Fair" "July 28, 2023" -"countdown" -"Find everything"',
        'site.douglasco.gov "Fair & Rodeo" "2023" "held"',
        'site.douglasco.gov "county manager" "report" "2023" "Fair"',
        'site.douglascountyfairandrodeo.com "2023" "July 28" "attendance"',
        '"Douglas County" "Fair" "2023" "kicked off" "July 28"',
        '"Douglas County" "2023" "Fair" "opening day" site:douglasco.gov',
        '"Douglas County" "2023" "Randy Houser" site:youtube.com',
        '"Douglas County" "July 28" "2023" "Fair" site:facebook.com/douglas.co.us'
    ],
    'limitations':['PDF creation/modification not performed; retained primary research copies only.',
                   'No postevent calendar date is inferred from document filename or meeting date.',
                   'Protocol source search cannot prove absence of all other primary records; report is bounded toexaminedsources.']
}
path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'path':str(path),'disposition':data['assistant_disposition'],'sha256':sha(path),'Bsealunchanged':data['original_B_seal_sha256']=='bb44e9c777ef56cd217b4376cdc9d0082a00882523ebd67dd3705f1d98f0aebb'},ensure_ascii=False))
