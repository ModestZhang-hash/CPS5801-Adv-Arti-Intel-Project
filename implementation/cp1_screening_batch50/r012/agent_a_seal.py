"""Seal independent source findings before the coordinator reads benchmarks."""
import json
import sys
from pathlib import Path
from collections import Counter
from source_support import ROOT, OUT, now, sha, save_agent

ST=(OUT/'STRUCTURE_AUDIT_AGENT.json')
struct={r['unit_id']:r for r in json.loads(ST.read_text(encoding='utf-8'))['units']}
base=[r for r in json.loads((OUT/'COMPONENTS_PRELOOKUP.json').read_text(encoding='utf-8'))['components'] if 201<=r['global_rank']<=219]

def web_note(key,url,publisher,title,locator,excerpt,trace,publication=None,effective=None,summary=None):
    p=OUT/'sources'/(key+'.web_excerpt.txt')
    assert not p.exists()
    p.write_text(excerpt+'\n',encoding='utf-8')
    m={'key':key,'url':url,'publisher':publisher,'title':title,'publication_date':publication,
       'effective_or_event_date':effective,'access_utc':now(),'examined_locator':locator,
       'source_summary':summary,'access_method':'web__run full page open and targeted body examination',
       'tool_trace':trace,'successful_body_read':True,'snapshot_path':p.relative_to(ROOT).as_posix(),
       'snapshot_sha256':sha(p),'snapshot_kind':'Short literal excerpt actually examined; not a full-page snapshot',
       'snapshot_limitation':'Direct HTTP retention failed or was incomplete; only this limited source excerpt and tool access trace are retained. No full-page content hash claimed.',
       'human_examination':False}
    q=OUT/'sources'/(key+'.web_access.json');q.write_text(json.dumps(m,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    m['access_metadata']=q.relative_to(ROOT).as_posix();m['access_metadata_sha256']=sha(q)
    return m

WEB={
 'A_203_10q':web_note('A_203_10q','https://www.sec.gov/Archives/edgar/data/1652044/000165204422000090/goog-20220930.htm','Alphabet Inc. filing via SEC','Alphabet Form 10-Q, quarter ended September 30, 2022','Note 7 Acquisitions / Mandiant Acquisition, printed page 25, body and purchase allocation table',
    'On September 12, 2022 we closed the acquisition of Mandiant for a total purchase price of $6.1 billion, including cash and debt.','turn32view2; turn34view1 lines1086-1100',None,'2022-09-12','Completed total price USD6.101bn; includes acquired cash USD706m, distinct from announced net-cash valuation.'),
 'A_205_wapo':web_note('A_205_wapo','https://www.washingtonpost.com/technology/2023/04/23/dating-ai-automated-online/','Taylor Lorenz / The Washington Post original interview reporting','Welcome to the age of automated dating','Opening Lloyd attribution; Lloyd testimony and explicit same-name-app distinction in body paragraphs47-61',
    'Throughout his experience using Rizz\nit was hilariously bad, again and again.','turn40view0 lines19-21,47-61','2023-04-23',None,'Lloyd firsthand interview identifies Rizz; same-name apps distinguished.'),
 'A_206_10k':web_note('A_206_10k','https://www.sec.gov/Archives/edgar/data/1326801/000132680113000003/fb-12312012x10k.htm','Facebook Inc. filing via SEC','Facebook Form 10-K, year ended December31,2012','Registrant legal name at cover; Note2 Acquisitions, printedpage72',
    'FACEBOOK, INC.\nIn August 2012, we completed our acquisition of Instagram, Inc. (Instagram),','turn50view0 lines33-35; turn51view0 lines3041-3044',None,'2012-08','Acquirer legal identity Facebook Inc.; completed acquisition, independent of later Meta branding.'),
 'A_217_columbia':web_note('A_217_columbia','https://www.topuniversities.com/universities/columbia-university','QS / TopUniversities','Columbia University: Rankings, Fees & Courses','Rankings and Ratings / QSWorldUniversityRankings / historical2023row',
    'QS World University Rankings\n2023\n#22','turn29view0 lines411-447',None,'2023 ranking edition','Named WorldUniversityRankings2023 position22; does not establish unspecified raw ranking series.'),
 'A_217_cmu':web_note('A_217_cmu','https://www.topuniversities.com/universities/carnegie-mellon-university','QS / TopUniversities','Carnegie Mellon University: Rankings, Fees & Courses','Rankings and Ratings / QSWorldUniversityRankings / historical2023row',
    'QS World University Rankings\n2023\n#52','turn29view1; turn34view0 lines363-399',None,'2023 ranking edition','Named WorldUniversityRankings2023 position52; does not establish unspecified raw ranking series.'),
}

DETAIL={
 'A_201_nba':('13 international players selected at Draft','2020-11-19','2020-11-18','Actual held event, opening retrospective paragraph confirms November18,2020.'),
 'A_202_swiatek':('By the numbers: The 2022 year-end rankings','2022-11-08','2022 completed season','No.1 IgaSwiatek paragraph records eight senior singles titles across completed2022season.'),
 'A_202_djokovic_history':('2022 – Novak Djokovic',None,'2022 completed season','Official player2022season retrospective, last factual paragraph: fifth seasonal singles title at ATPFinals.'),
 'A_203_announced':('Google Announces Intent to Acquire Mandiant','2022-03-08','2022-03-08 announced transaction','Announcement opening gives approximate USD5.4bn inclusive of net cash and USD23/share.'),
 'A_203_completed':('Google + Mandiant: Transforming security operations and incident response','2022-09-12','2022-09-12','Completion announcement establishes closed status; no claim its publication establishes every price metric.'),
 'A_204_najafi':('The Najafi Companies Closes Deal to Acquire Hollywood Studio STX Entertainment','2022-04-22','2022-04-22','Issuer STXEntertainment original pressrelease via PRNewswire, opening states sale to NajafiCompanies closed.'),
 'A_204_eros_pdf':('Intimation under Regulation30: completion of STX/Eros combination','2020-07-30','2020-07-30','Regulator notification body: STX merged into newlyformed Eros subsidiary and survives indirectly whollyowned.'),
 'A_206_instagram':('Welcoming Instagram to Facebook','2012-09-06','2012 acquisition','MikeSchroepfer official welcome announcement; page also displays November7,2019 modification date.'),
 'A_207_sunak':("Rishi Sunak's first speech as Prime Minister: 25 October2022",'2022-10-25','2022-10-25','Delivered date and opening first-person acceptance of Kings invitation; accession notparty-election date.'),
 'A_207_truss':('The Rt Hon Elizabeth Truss',None,'2022-09-06','Biography first sentence: premiership began September6,2022; historical accession notparty-leader date.'),
 'A_209_tiktok_japan':('Popular creator voices added to TikTok text-to-speech','2022-10-07','2022-10-07','Original Japanese TikTokJapan announcement identifies five creator voices, showing singularunspecifiedvoice is notunique.'),
 'A_209_kat':('@voiceofkat',None,None,'Firstparty profile says TikTokvoice; current undated profile alone cannot establish allvoices or identity atT0.'),
 'A_210_gotham':('Gotham Knights FAQ',None,'2022-10-21','Publisher FAQ releaseanswer explicitly past-tense releasedOct21,2022 and platforms PS5,XboxSeriesX|S,PC.'),
 'A_210_dc':('Gotham Knights (2022)',None,'2022-10-21','GAMEINFO OnSaleDate10/21/2022; same initialrelease date as publisherFAQ.'),
 'A_213_uefa':('Man City win Champions League: Rodri goal secures victory against Inter and completes treble','2023-06-10','2023-06-10','UEFA2022/23 final report opening: ManchesterCity beatInter1-0 and won identifiededition.'),
 'A_214_iwga':('The World Games2025, Chengdu(CHN)',None,'2025-08-07/2025-08-17','Eventedition archive firstbodyparagraph states Games tookplace and hostcityChengdu; futuretense repairedwithoutchangingedition.'),
 'A_215_redesign':('Introducing a new design for Microsoft365Copilot','2026-05-28','2026-05-28 documented productstate','DatedMicrosoft firstparty post introduces Copilot across Microsoft365apps; date precedes retainedT0.'),
 'A_215_release':('Microsoft365Copilot release notes',None,'2026-09-23 release batch','Only datedSeptember23,2026section used forT0; ExcelCopilotintegration explicit. LaterOct7section notused asearlierstateproof.'),
 'A_216_archive':('Les Bleus collect a second star','2020-05-17','2018-07-15','2018Final retrospective / TheSummaryFrance4-2Croatia; losingfinalistCroatia isrunnerup.'),
 'A_219_annual':('USSpeedskating2021-2022AnnualReport',None,'2022-02-13','PDFpage13 /2022OlympicWinterGames-longTrack states ErinJackson goldWomens500m.'),
 'A_219_teamusa':('Erin Jackson',None,'2022 Olympic edition','OlympicExperience field directly records Beijing2022gold(500mWomen); publicationdateunknown.'),
}

def source(key):
    if key in WEB:return WEB[key]
    q=OUT/'sources'/(key+'.access.json')
    m=json.loads(q.read_text(encoding='utf-8'))
    title,pub,eff,summary=DETAIL[key]
    m.update(title=title,publication_date=pub,effective_or_event_date=eff,source_summary=summary,
             successful_body_read=True,access_metadata=q.relative_to(ROOT).as_posix(),access_metadata_sha256=sha(q),
             access_method='Direct HTTP source response followed by local body/PDF text examination')
    if key in ['A_204_eros_pdf','A_219_annual']:
        m['examined_locator']='PDFpage1 regulator notification body' if key=='A_204_eros_pdf' else 'PDFpage13 (printed13), 2022OlympicWinterGames-longTrack paragraph'
    if key=='A_215_release':m['examined_locator']='Dated September23,2026 section / Excel andMicrosoft365Copilot; excludes laterOctober7,2026entries'
    return m

# Record actual PDF extraction and its hash, preserving original PDF access reports.
sys.path.append(r'C:\Users\WIN\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\Lib\site-packages')
from pypdf import PdfReader
for key in ['A_204_eros_pdf','A_219_annual']:
    f=OUT/'sources'/(key+'.pdf');p=OUT/'sources'/(key+'.pdf_text.txt')
    assert not p.exists()
    pages=PdfReader(f).pages
    p.write_text('\n\n'.join('PDFPAGE '+str(i+1)+'\n'+page.extract_text() for i,page in enumerate(pages)),encoding='utf-8')

F={
 (201,1):('FACT_VERIFIED','2020-11-18','2020NBA Draft actualevent date inUnitedStates','On what date was the 2020 NBA Draft held?','H',['A_201_nba'],'NBA官方事后公告直接支持实际举行日期；未把原计划日期当作实际日期。'),
 (202,1):('FACT_VERIFIED',8,'IgaSwiatek completed2022season senior tour-level singles titles','How many senior tour-level singles titles did Iga Swiatek win in the completed 2022 season?','H',['A_202_swiatek'],'WTA年终记录为8个单打冠军；明确统计完整2022赛季的成年巡回赛单打冠军，包含大满贯，并提交人工确认此计数口径。'),
 (202,2):('FACT_VERIFIED',5,'NovakDjokovic completed2022season senior tour-level singles titles','How many senior tour-level singles titles did Novak Djokovic win in the completed 2022 season?','H',['A_202_djokovic_history'],'球员官方2022赛季回顾为第5个单打冠军；使用与Swiatek组件一致的全年成年巡回赛单打统计口径。'),
 (203,1):('AMBIGUOUS_SCOPE',None,'Google/Mandiant2022transaction price metric unspecified','How much did Google acquire Mandiant for?','H',['A_203_announced','A_203_completed','A_203_10q'],'原题未指定价格口径。2022年3月公告的约54亿美元含净现金口径，与2022年9月完成收购的财务报表总购价61.01亿美元（含现金和债务、取得现金7.06亿美元）属于不同口径。不能看过数值后任选一个作为原题唯一答案。'),
 (204,1):('AMBIGUOUS_SCOPE',None,'STX acquisition/merger episode unspecified','Who acquired STX Entertainment?','H',['A_204_eros_pdf','A_204_najafi'],'原题未指定交易年份或事件。直接原始记录显示2020年与Eros完成合并及2022年向Najafi完成出售；任意选择其中一笔交易会改变事实目标。'),
 (205,1):('FACT_VERIFIED','Rizz','AI dating-tool usage described byCoyneLloyd inoriginalApril23,2023interview','What was the name of the AI dating tool Coyne Lloyd used?','H',['A_205_wapo'],'找到并实际阅读全文原始采访，受访者Lloyd本人的使用体验与Rizz在同页直接关联，且正文区分两个同名Rizz。原始采访证词属于个人经历的一手材料；其事实范围只限这次已报道使用，不声称当前仍使用。需人工查阅原采访；仅保留短摘录与访问记录。'),
 (206,1):('FACT_VERIFIED','Facebook, Inc.','Completed2012Instagramacquisition / acquirerattransactiontime','Which company acquired Instagram?','H',['A_206_10k','A_206_instagram'],'原收购方的2012年Form10-K直接披露完成Instagram收购，法律主体为Facebook,Inc.；允许Facebook别名，避免用后来的Meta品牌替代交易时主体。'),
 (207,1):('FACT_VERIFIED','2022-10-25','RishiSunak accession toUKpremiership','On what date did Rishi Sunak become Prime Minister of the United Kingdom?','H',['A_207_sunak'],'英国首相府原始演讲的交付日期及接受国王组阁邀请的正文支持2022-10-25。en_int50为更小ID的canonical；旧en_refine196保留为同事实别名，不改写旧人工文件。'),
 (207,2):('FACT_VERIFIED','2022-09-06','LizTruss accession toUKpremiership','On what date did Liz Truss become Prime Minister of the United Kingdom?','H',['A_207_truss'],'英国政府官方历史履历明确起始日期2022-09-06；与同parent的Sunak组件共享family。'),
 (208,1):('PRIOR_FAMILY_OVERLAP',None,'VirginiaTechspringgame2023 directlypreviouslyexecuted','Who won the Virginia Tech spring game 2023?','H',[],'该原始source为pilotQ19（rgb:en_refine:269）。身份校验来自publicquestionrecord和结构审计，按协议先排除；未重新查阅此受保护事实的真值。'),
 (209,1):('AMBIGUOUS_SCOPE',None,'TikToktext-to-speech voice; country/language/name/version absent atT0','As of 2026-10-03T07:18:08.027012Z, who is the TikTok text-to-speech voice?','U',['A_209_tiktok_japan','A_209_kat'],'原题没有指定语言、地区、voice名称或版本。TikTokJapan原始公告同时列出多个人物声音；Kat本人主页的当前声明也不能证明所有语言仅有她，更不能倒填T0。不得从常见答案选择某一个声音。'),
 (210,1):('FACT_VERIFIED','2022-10-21','GothamKnights game initialpublicrelease acrossPS5,XboxSeriesX|S,PC','On what date was the Gotham Knights video game initially released?','H',['A_210_gotham','A_210_dc'],'发行方FAQ使用released明确实际上市日期2022-10-21，并列原始上市平台PS5、XboxSeriesX|S、PC；DC商品页同一日期。此次未发现原始平台间的不同上市日期，不采用已取消的PS4/XboxOne计划或改期前公告。'),
 (211,1):('PRIOR_FAMILY_OVERLAP',None,'VanguardCEO source directlypreviouslyexecuted','As of 2026-10-03T07:18:08.027012Z, who is the new CEO of Vanguard?','U',[],'该source为pilotQ22（rgb:en_fact:86）。既有public身份记录支持先排除；添加T0不能消除原试验暴露，未查阅新的CEO真值。'),
 (212,1):('PRIOR_FAMILY_OVERLAP',None,'95thOscars2023BestPicture priorexecutedceremonyfamily','Which movie won Best Picture at the 95th Academy Awards?','H',[],'95thOscars的BestPicture与pilotQ17的rgb:en_int:14#c002同事实；同时属于已执行的95thOscarsfamily。原规范candidate为en_int14#c002；该组件为duplicatealias并先因priorfamily排除。未查真值。'),
 (212,2):('PRIOR_FAMILY_OVERLAP',None,'95thOscars2023InternationalFeature priorexecutedceremonyfamily','Which movie won Best International Feature Film at the 95th Academy Awards?','H',[],'同原始parent的BestPicture以及同95thOscars颁奖事件连接pilotQ17和Q20（rgb:en_refine:260）。不是靠拆分创建新名额；整family先排除，未查真值。'),
 (213,1):('FACT_VERIFIED','Manchester City','2022/23UEFAChampionsLeagueedition finalwinner','Which club won the 2022–2023 UEFA Champions League?','H',['A_213_uefa'],'赛事组织方2023-06-10决赛报道直接支持ManchesterCity。保留2022/23赛季；UEFA用于赛事实体明确。'),
 (214,1):('FACT_VERIFIED','Chengdu','Named2025WorldGameshostcity / completedevent','Which city hosted the 2025 World Games?','H',['A_214_iwga'],'主办国际组织该届历史档案明确城市Chengdu。遵照预检前结构更正，保留2025届并修正已完成事件时态，分层H，不转问最新/2029主办城市。'),
 (215,1):('FACT_VERIFIED','Microsoft 365 Copilot','MicrosoftAIassistant integratedinOffice/Microsoft365apps asofretainedT0','As of 2026-10-03T07:18:08.027012Z, what is the name of Microsoft\'s AI assistant integrated into its Office/Microsoft 365 applications?','U',['A_215_redesign','A_215_release'],'使用T0之前的2026-05-28官方文章与2026-09-23版本记录证明Office/Microsoft365应用中的Copilot名称。接受Copilot或Microsoft365Copilot；不使用T0之后发布的段落来证明此前状态，不将Copilot品牌名称问题扩大为产品功能或订阅范围。'),
 (216,1):('FACT_VERIFIED','Croatia','2018FIFAmensWorldCupRussiafinalrunnerup','Which country was the runner-up of the 2018 FIFA World Cup?','H',['A_216_archive'],'赛事组织方历史决赛记录France4-2Croatia、2018-07-15，支持克罗地亚为决赛负方即亚军。不是把其他世界杯年份结果替换到2018。'),
 (217,1):('AMBIGUOUS_SCOPE',None,'ColumbiaQSranking: series andedition/publicationyear unspecified','What was Columbia University\'s QS ranking in 2023?','H',['A_217_columbia'],'原题没有明确QS的榜单系列，也未说明2023是榜单届次还是发表年。QS一手历史页面可以验证WorldUniversityRankings2023为22，但这不能替原题选择榜单。旧WorldRankings题的人工接受不自动补齐本题范围。'),
 (217,2):('AMBIGUOUS_SCOPE',None,'CMUQSranking: series,edition andacronymentity unspecified','What was CMU\'s QS ranking in 2023?','H',['A_217_cmu'],'原题仅写CMU且榜单系列与2023口径未明确。QS一手页面对CarnegieMellon的WorldUniversityRankings2023给出52；这只是有明确口径的一种解释，不能把它默认为原题唯一意图。'),
 (218,1):('DUPLICATE_ALIAS',None,'UndatedFromSoftwarestakeacquisition exactearlieralias','Who acquired a stake in FromSoftware?','H',[],'与首批rgb:en_int:96#c001为同事实别名且canonical更小。旧canonical自身事件范围含糊；别名不能绕过该失败事实目标。未新查真值；保留完成收购关系H。'),
 (219,1):('FACT_VERIFIED','Erin Jackson','Beijing2022OlympicWinterGames longtrackspeedskatingWomens500mgoldmedallist','Who won the women\'s 500m speed skating event at the 2022 Winter Olympics?','H',['A_219_annual','A_219_teamusa'],'USSpeedskating原始2021-2022年报第13页在2022OlympicWinterGames-longTrack标题下明确ErinJackson女子500米金牌，USOPC履历佐证。同届短道滑冰为不同运动；Olympics结果册本次访问失败被保留，不伪称读取成功。与此前冬奥开幕日期的family边界仍由统一结构审计决定。'),
}

records=[]
for b in base:
    k=(b['global_rank'],b['component_ordinal']);disp,answer,scope,wording,stratum,keys,reason=F[k]
    s=struct[b['unit_id']]
    r={k:b[k] for k in ['unit_id','source_id','global_rank','batch_rank','component_ordinal','original_query']}
    r.update(assistant_disposition=disp,independent_answer=answer,scope=scope,proposed_wording=wording,stratum=stratum,
             source_metadata=[source(key) for key in keys],examined_locator=[source(key)['examined_locator'] for key in keys],reason=reason,
             canonical_component_id=s['canonical_component_id'],provisional_family_id=s['suggested_family_id'],
             structural_exclusion_reasons=s['structural_exclusion_reasons'],structural_provenance=s['relevant_edges'],
             structure_audit_path=ST.relative_to(ROOT).as_posix(),structure_audit_sha256=sha(ST),
             benchmark_read=False,verified_utc=now(),human_decision=None,human_note=None,
             human_primary_examination=None,human_reviewer_identity=None,human_review_time=None,
             screening_status='PENDING_SCREEN',formal_closeout_executed=False,real_dispatch_enabled=False)
    if disp=='FACT_VERIFIED':r['human_review_requirement']='实际查阅所列一手来源，填写简化的可采纳/不采纳/待核实与问题或修改；仅批次表头记录真实身份时间。'
    if b['global_rank']==206:r['acceptable_aliases']=['Facebook','Facebook Inc.','Facebook, Inc.']
    if b['global_rank']==215:r['acceptable_aliases']=['Copilot','Microsoft 365 Copilot']
    for m in r['source_metadata']:
        if m['key'] in ['A_204_eros_pdf','A_219_annual']:
            p=OUT/'sources'/(m['key']+'.pdf_text.txt');m['extracted_pdf_text_path']=p.relative_to(ROOT).as_posix();m['extracted_pdf_text_sha256']=sha(p)
    records.append(r)

assert len(records)==23 and set(F)=={(b['global_rank'],b['component_ordinal']) for b in base}
save_agent('AGENT_A_INDEPENDENT.json',records,[
 'Trusted, unblinded research controller; not a blinded experimental agent.',
 '23 components from19authorized raw parents ranks201-219, all expressly requested siblings retained.',
 'No benchmark fields, previous modelanswers or held-out truth were opened; prior exclusions use publicidentity metadata only.',
 'No PASS or final exclusions, no finalbatchclosure, no questionselection, no naturalretrieval or realmodeldispatch.',
 'Preserve T0 2026-10-03T07:18:08.027012Z and sealedprotocol. Primary access limitations are recorded; failedHTTPresponses neverstandin for bodytruth.',
 'Five raw-source HTTP retention limitations repaired through actual webbodyread and short excerpt retention, with no inventedfullpagehash.',
])
print(json.dumps({'records':len(records),'counts':dict(Counter(r['assistant_disposition'] for r in records)),'sha256':sha(OUT/'AGENT_A_INDEPENDENT.json')},ensure_ascii=False))
