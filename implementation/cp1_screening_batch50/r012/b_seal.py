"""Seal Agent B's independent source reading before any benchmark comparison."""
import json
from pathlib import Path
from source_support import OUT, ROOT, sha, now, save_agent

PRE=json.loads((OUT/'COMPONENTS_PRELOOKUP.json').read_text(encoding='utf-8'))
ROWS={(r['global_rank'],r['component_ordinal']):r for r in PRE['components'] if 221<=r['global_rank']<=240}
RECORDS=[]

def source(key,pub=None,effective=None,locator=None,paraphrase=None,body_read=True,limitation=None):
    path=OUT/'sources'/f'{key}.access.json'
    m=json.loads(path.read_text(encoding='utf-8'))
    m.update(access_metadata=path.relative_to(ROOT).as_posix(),access_metadata_sha256=sha(path),
             publication_date=pub,effective_date=effective,successful_body_read=body_read,
             assistant_primary_examination=True if body_read else False,
             human_examination=False)
    if locator:m['examined_locator']=locator
    if paraphrase:m['evidence_description']=paraphrase
    if limitation:m['examination_limitation']=limitation
    return m

def record(rank,ordinal,disposition,answer,scope,reason,sources=None,wording=None,alternatives=None,limitations=None):
    row=ROWS[(rank,ordinal)]
    r={
        'unit_id':row['unit_id'],'source_id':row['source_id'],'global_rank':rank,
        'component_ordinal':ordinal,'original_query':row['original_query'],
        'assistant_disposition':disposition,'independent_answer':answer,
        'scope':scope,'proposed_wording':wording or row['proposed_wording'],
        'stratum':row['stratum'],'source_metadata':sources or [],
        'examined_locator':[s.get('examined_locator') for s in (sources or [])],
        'reason':reason,'benchmark_read':False,'verified_utc':now(),
        'assistant_source_work_complete':True,'human_decision':None,
        'human_primary_examination':None,'screening_status':'PENDING_SCREEN',
        'real_dispatch_enabled':False,
    }
    if alternatives:r['scope_alternatives']=alternatives
    if limitations:r['limitations']=limitations
    RECORDS.append(r)

record(221,1,'AMBIGUOUS_SCOPE',None,
       'God of War (2018) identifies the game; the original query does not identify original PS4 versus subsequent PC release.',
       '游戏年份标识没有限定发行平台。发行方直接将PC移植也称为God of War (2018)，两种平台发行日期不同；不能依据benchmark选择平台或自动将原题改为首次发行。',[
           source('B_221_ps',None,'2018-04-20','Game header: Released 04/20/2018; PS4 product identity','发行方PS4页面登记2018-04-20。'),
           source('B_221_release','2018-05-03','2018-04-20','Opening paragraph: first three days April20–22, PS4 exclusive','发行后销售公告核对PS4实际首发。'),
           source('B_221_pc','2021-10-20','2022-01-14','Title and opening PC launch paragraph','发行方另列同名2018游戏PC移植的计划发行日期。')],
       alternatives={'original_PS4_release':'2018-04-20','announced_PC_port_release':'2022-01-14'},
       limitations=['PC source is a prelaunch announcement; its planned date is not claimed as independently confirmed actual PC launch.'])

record(222,1,'FACT_VERIFIED','2023-05-18',
       'Official ChatGPT iOS app initial public launch, beginning in the United States; not later international rollouts.',
       'OpenAI发布当日的正文说明iOS应用开始上线，并明确先在美国推出；该日期对应首次上线，后续地区扩展不构成首发日期冲突。',[
           source('B_222_ios','2023-05-18','2023-05-18','Date heading; first body paragraph; US rollout paragraph','首发当天声明及首发地区均在正文。')],
       wording='When was the official ChatGPT app for iOS first launched?',
       limitations=['Human review remains pending. Equivalent prior screened en_refine292 is a provenance alias under lower-ID canonical en_int89; prior human file is unchanged.'])

record(222,2,'FACT_VERIFIED','2023-03-01',
       'The product historically named ChatGPT API, identified by the issuer as GPT-3.5 Turbo API; not the original general OpenAI/GPT API.',
       'OpenAI的当日公告宣布ChatGPT API已可使用。官方博客现明确说明ChatGPT API这一历史名称指GPT-3.5 Turbo API，所以不应误解成原始OpenAI API的首次推出。',[
           source('B_222_staff','2023-03-01','2023-03-01','Original announcement post1 by logankilpatrick, March1 2023 6:18pm; first paragraph','OpenAI开发者社区官方发布帖明确当日可用，并链接相应博客。'),
           source('B_222_api',None,'2023-03-01','April24 2024 update naming clarification; GPT-3.5 API model and new endpoint paragraphs','更新说明定义历史名称，正文说明gpt-3.5-turbo和新聊天端点上线。',
                  limitation='Current blog header shows update 2024-04-24; original launch date is established with the retained contemporary issuer announcement, not inferred from current header.')],
       wording='When was the API originally called the ChatGPT API launched?',
       limitations=['Preserves original ChatGPT API relation; original general OpenAI API launch is a different factual target.'])

record(223,1,'FACT_VERIFIED','The MLB ballpark adjacent to the Field of Dreams movie site in Dyersville, Iowa, USA',
       '2022 MLB at Field of Dreams regular-season game, Cubs versus Reds, August11 2022; distinguish the MLB event ballpark from the movie diamond.',
       'MLB赛事公告明确在Dyersville、Iowa电影场地旁的专建球场举办；赛后回顾在同一地点描述实际比赛，且区分比赛球场和电影球场。',[
           source('B_223_mlb','2022-08-08','2022-08-11','Opening event paragraph and MLB ballpark adjacent to movie-site paragraph','主办方直接登记2022赛事举办球场和城市州。'),
           source('B_223_actual','2022-08-12','2022-08-11','Opening DYERSVILLE Iowa paragraph; baseball diamond behind cornfield; manager pre-game photo paragraph','主办方赛后回顾证实实际比赛地点。')],
       wording='Where was the 2022 MLB Field of Dreams Game held?')

record(224,1,'DUPLICATE_ALIAS',None,'Same 2022 Wimbledon men singles winner atomic fact as prior screened en_int22.',
       '预检结构核对已经确认与前批en_int22男单组件相同；保留原始记录为别名，不开展不必要真值检索。',
       limitations=['Structural final canonical/family basis is supplied separately by root audit.'])

record(225,1,'FACT_VERIFIED','2023-07-28',
       'Start of the entire named 2023 Douglas County Fair & Rodeo in Castle Rock, Colorado, according to the organizer calendar; not PRCA rodeo-only start.',
       '县政府同期公告明确整届活动7月28日至8月6日；开幕音乐会为7月28日；PRCA rodeo部分另为8月3日至6日。题目完整活动名称对应整届活动，不能替换为单项竞技的开始日。',[
           source('B_225_county','2023-07-18','2023-07-28','Article subtitle runsJuly28–Aug6; kickoffconcert paragraph; PRCA Rodeo Aug3–6 paragraph','主办方计划日历明确完整活动与子活动不同日期。')],
       wording='What was the start date of the 2023 Douglas County Fair & Rodeo in Castle Rock, Colorado?',
       alternatives={'whole_event_announced_start':'2023-07-28','PRCA_rodeo_announced_start':'2023-08-03'},
       limitations=['Retained primary evidence is the organizer pre-event calendar announcement. An independent retrospective statement of actual first-day occurrence was not located. The review must preserve this calendar scope; if actual-occurrence proof is required, keep SOURCE_UNRESOLVED rather than treating the schedule as proof of performance.','Colorado disambiguation is from the complete named event and issuer, not benchmark.'])

record(226,1,'AMBIGUOUS_SCOPE',None,
       'Unqualified Microsoft AR-headset name as of fixed T0; brand/family versus generation/model/edition is unspecified.',
       '微软一手材料区分HoloLens产品系列、HoloLens2型号和多个版本；原题只问name，不能判断要求品牌还是具体型号，也不能用基准答案补题意。',[
           source('B_226_brand',None,None,'Opening MicrosoftHoloLens paragraph; HoloLens2 options','微软明确同时使用HoloLens系列名称和HoloLens2。'),
           source('B_226_model','2025-02-27',None,'Overview and HoloLens2 editions market table; discontinued note','型号含标准、工业、开发版本且已经停止制造。')],
       alternatives={'family':'Microsoft HoloLens','generation':'HoloLens 2','editions':['HoloLens 2','HoloLens 2 Industrial Edition','HoloLens 2 Development Edition']},
       limitations=['No unique target was frozen; current accessible page is not a historical T0 snapshot.'])

record(227,1,'PRIOR_FAMILY_OVERLAP',None,'2022 Super Bowl LVI connected event family with prior exposed atomic fact.',
       '结构审计已发现同届超级碗family包含此前执行问题的重叠成员；日期组件通过共同原始记录与场地组件连接，不能作为新实验题回收。',
       limitations=['No new truth lookup; final family chain is supplied by structural audit.'])
record(227,2,'PRIOR_FAMILY_OVERLAP',None,'2022 Super Bowl LVI event venue, equivalent to en_int2#c001 and linked prior exposed event family.',
       '场地组件既是同届场地事实的等价表示，也属于此前执行事件family。按优先级采用family重叠排除并保留重复别名依据。',
       limitations=['No new truth lookup; final family chain is supplied by structural audit.'])

record(228,1,'AMBIGUOUS_SCOPE',None,'The original Bernard Shaw name has no occupation, birth/death year, affiliation or other identifier.',
       '同名可以指CNN记者BernardShaw，也可指剧作家GeorgeBernardShaw，且一手材料显示不同死亡事件。不能仅因某个新闻结果或benchmark而选择记者；CNN正文中的家庭声明只能支持明确记者身份的题目。',[
           source('B_228_cnn','2022-09-08','2022-09-07','Opening obituary paragraph and CNNCEO ChrisLicht statement; family statement paragraph','CNN直接刊载其同事去世消息，首段将死因归于家庭声明，明确无关Covid19的肺炎。'),
           source('B_228_writer',None,'1950-11','Objectsfromaneventfullife opening paragraph','遗产管理机构将另一位BernardShaw明确为1950年11月去世的剧作家。')],
       alternatives={'CNN_journalist_family_report':'pneumonia unrelated to COVID-19','playwright':'Distinct person and death episode; cause not independently examined in this task.'},
       limitations=['CNN employer/family-reported source is directly read but original query identity remains unresolved.'])

record(229,1,'AMBIGUOUS_SCOPE',None,'House of the Dragon episode6 without specified season or overall numbering convention.',
       'HBO一手节目记录分别列出第一季第六集和第二季第六集，标题不同。原题没有季号或全剧连续编号规则，不能自动补第一季。',[
           source('B_229_s1',None,None,'Original HBO season1 episode6 URL attempt',body_read=False,limitation='HTTP404; not a supporting body.'),
           source('B_229_press','2022-10-13',None,'Synopsis title; Season1-Episode6','发行方新闻资料确认第一季第六集标题。'),
           source('B_229_s2',None,None,'HouseoftheDragon Season2 Episode6 heading andtitle','HBO官网确认第二季第六集另一标题。')],
       alternatives={'Season1_episode6':'The Princess and the Queen','Season2_episode6':'Smallfolk'},
       limitations=['Season1 release date is not inferred from press-synopsis publication date.'])

record(230,1,'FACT_VERIFIED','USD 100 per reserved chairback seat for the 2022 season',
       'Georgia Tech softball 2022 season ticket; reserved chairback season seat, not single-game ticket.',
       '球队2022年同期公告的2022SOFTBALLTICKETS段落直接给出季票每座100美元，并另列单场票价，季票事实与单场价格没有混淆。',[
           source('B_230_gt','2022-02-21','2022 season','2022 SOFTBALL TICKETS section, first paragraph','2022季票位于MewbornField保留靠背座位区，100美元/座。')],
       wording='How much did Georgia Tech softball season tickets cost per seat for the 2022 season?')

record(231,1,'FACT_VERIFIED','Tim Cook','Apple CEO throughout calendar year2021; historical as-of state, not T0 CEO.',
       'Apple2022年代理声明说明Cook自2011年8月起一直任CEO，并回顾2021年十周年领导任期；文件在2021年结束后发表，可直接覆盖2021全年。保持历史状态U，不更新到T0。',[
           source('B_231_proxy','2022-01-06','2021-01-01 through 2021-12-31','2022 Proxy Statement p24 TimCook directorbio; compensation section tenthanniversary sentence','公司代理声明登记持续CEO任期，且单列2021年任期和薪酬。')],
       wording='Who was the CEO of Apple throughout 2021?')

record(232,1,'FACT_VERIFIED',['Ben S. Bernanke','Douglas W. Diamond','Philip H. Dybvig'],
       'All laureates of the 2022 Sveriges Riksbank Prize in Economic Sciences in Memory of Alfred Nobel.',
       '颁奖机构官方新闻稿在开头列出三位获奖人，三人共同构成完整答案；不能只登记其中一个。',[
           source('B_232_econ','2022-10-10','2022 award edition','10October2022 openingawardlist; prizeamountshared-equally sentence','科学院将本届奖共同授予三位，份额相同。')],
       wording='Who won the 2022 Nobel Prize in Economic Sciences?',
       limitations=['Same annual Nobel2022 episode family with literature and other same-ceremony awards; source verification does not establish a separate selection family.'])
record(232,2,'FACT_VERIFIED','Annie Ernaux','2022 Nobel Prize in Literature recipient.',
       '瑞典学院2022年10月6日官方新闻稿明确将该年文学奖授予AnnieErnaux。',[
           source('B_232_lit','2022-10-06','2022 award edition','Pressrelease date; recipient heading andawardparagraph','本届文学奖获奖人单独且明确。')],
       limitations=['Same annual Nobel2022 episode family; grouping supplied separately.'])

record(233,1,'FACT_VERIFIED','2022-09-21','Actual initial CBS airdate for The Amazing Race season34 episode1 in the United States.',
       'CBS节目页明确34季首播集和AirDate，Paramount新闻集目表独立列为34季第1集2022年9月21日。使用实际播出记录，未沿用更早计划9月28日。',[
           source('B_233_episode',None,'2022-09-21','S34E1 heading; premiere synopsis; AirDate','CBS实际剧集目录标示首播。'),
           source('B_233_press',None,'2022-09-21','ManyFirstsButDontBeLast; Season34 Episode1; Airdate09/21/2022','发行方集目表相同日期。'),
           source('B_233_cbs','2022-09-18','2022-09-21','For more info schedulebullet near end','临近播出时CBS新闻栏目也列出更新首播日。')],
       wording='When did The Amazing Race Season 34 premiere on CBS?')

record(234,1,'AMBIGUOUS_SCOPE',None,'Overwatch2 unspecified release phase: first early-access public launch versus release following earlyaccess or other platform release.',
       '发行方正文明确2022年10月4日上线属于earlyaccess。原题未限定抢先体验、正式结束抢先体验或发行平台，不能把抢先体验日期直接认定成唯一未限定发行答案。',[
           source('B_234_early',None,'2022-10-04','Openinglaunchparagraph and followingearlyaccessparagraph','公开上线安排特指抢先体验PvP版本。')],
       alternatives={'announced_first_early_access_launch':'2022-10-04'},
       limitations=['Later end-of-earlyaccess/fullrelease date is not independently established from a directly read issuer record here; third-party discovery was not adopted as truth.'])

record(235,1,'FACT_VERIFIED','Richard Childress Racing (RCR)','Completed 2023 KyleBusch joining relation in NASCAR Cup Series; not latest current team atT0.',
       '2022公告将2023加盟队指定为RichardChildressRacing；该队2023年赛后记录和NASCAR年终回顾证明加盟确已完成。是已识别加盟事件的固定历史事实H。',[
           source('B_235_nascar','2022-09-13','2023 NASCAR Cup Series','Openingteamannouncement; Buschstatement; drivingNo8beginning2023paragraph','公告说明将在2023驾RCR的8号车。'),
           source('B_235_rcr','2023-02-26','2023-02-26','OpeningfirstwinforRCR; newchapterwithRCR paragraph','实际所属车队自己回顾其首胜。'),
           source('B_235_season','2023-12-12','2023 season','Seasoninreview car/teamline; How2023endedparagraph','赛事组织年终回顾直接写明2023加盟RCR。')],
       wording='Which team did Kyle Busch join in 2023?')

record(236,1,'FACT_VERIFIED','2019-09-20','Initial public retail release of iPhone11, including US and first-wave markets; not announcement or preorder.',
       'Apple实际开售日图文公告明确2019年9月20日当地上午8点开始销售；此前新闻稿将9月10日宣布、9月13日预订和9月20日供货分开，首批零售发行日期没有混淆。',[
           source('B_236_apple','2019-09-10','2019-09-20','PricingandAvailability secondbullet; opening availabilityparagraph','官方明确首批地区预订与供货日期。'),
           source('B_236_actual','2019-09-20','2019-09-20','Dateheading; openingwentonsaleparagraph','厂商当日确认iPhone11已实际开售。')],
       wording='When was the iPhone 11 first released for retail sale?',
       limitations=['Clarifies ordinary release relation as initial retail sale; does not assert all countries released on the same date. Human can reject this scope.'])

for ordinal,period in [(1,'month'),(2,'year')]:
    record(237,ordinal,'AMBIGUOUS_SCOPE',None,
           f'Microsoft365Basic subscription price per{period} at fixedT0; original query has no market/currency/tax/promotion definition.',
           '原题未指定地区、币种、税费或优惠范围。已直接读取微软美国和英国方案页，价格分别用USD和GBP，证实不能不加限定地给一个通用金额；而本次网页读取也不是T0价格快照。',[
               source('B_237_final_us',None,None,'Microsoft365Basic yearly andmonthly planblocks',body_read=False,limitation='Direct requests returned automated-client blocked body despiteHTTP200. Web tool separately directly read actual pricing body; recorded below.'),
               source('B_237_final_uk',None,None,'Microsoft365Basic yearly andmonthly planblocks',body_read=False,limitation='Direct requests returned automated-client blocked body despiteHTTP200. Web tool separately directly read actual pricing body; recorded below.')],
           alternatives={'access_day_US_standard':'USD1.99/month or USD19.99/year','access_day_UK_standard':'GBP1.99/month or GBP19.99/year'},
           limitations=['Webprimarybodyexamined2026-10-14: https://www.microsoft.com/en-us/microsoft-365/explore-microsoft-365-for-individuals lines84–90 and277–283; https://www.microsoft.com/en-gb/microsoft-365/explore-microsoft-365-for-individuals lines85–91 and276–282. No hash is fabricated for web-tool view.','The raw source may not be rewritten to US USD using benchmark.','An access-day quote is not evidence of unchanged T0 pricing.'])

record(238,1,'SOURCE_UNRESOLVED',None,
       'JackieEvancho albumCarouselofTime release date; not singletrack publication.',
       'Apple美国iTunes完整专辑记录直接登记2022-09-09，专辑名、歌手及MelodyPlace版权均吻合；但艺人和厂牌网站当前404，尚未找到可直接查阅的艺人/厂牌发布声明。保留分销目录候选日期，不能将目录或新闻搜索摘要自动当作已完成严格一手审核。',[
           source('B_238_catalog',None,'2022-09-09','results[0]:collectionId1632268900,collectionName,artistName,copyright,releaseDate','完整iTunes分销目录明确专辑发布日期。',limitation='Distributor catalog is directly read and retained; acceptance as authority for label release requires explicit protocol adjudication.'),
           source('B_238_artist',None,None,'Officialartist homepageattempt',body_read=False,limitation='HTTP404; no supporting artist body.'),
           source('B_238_label',None,None,'Label homepageattempt',body_read=False,limitation='HTTP404; no supporting label body.'),
           source('B_238_music',None,None,'AppleMusic album URL',body_read=False,limitation='Request redirected toCNnewmusic homepage; retained body is not the requested album.')],
       alternatives={'direct_distributor_catalog_releaseDate':'2022-09-09T07:00:00Z'},
       limitations=['Web tool directly opened USAppleMusic album record showing same2022-09-09 andMelodyPlacecopyright, but own request redirected; not claimed as an artist/label announcement.'])

record(239,1,'PRIOR_FAMILY_OVERLAP',None,'94thAcademyAwards/2022Oscars connected decisiveeventfamily alreadyprior-exposed.',
       '前置结构审计识别同一届奥斯卡颁奖事件family重叠；不因换成最佳影片获奖者而重新纳入。未另查真值。')

record(240,1,'FACT_VERIFIED','Defensive coordinator','JasonSemore role at ValdostaState in2021 before returning toGeorgiaTech in2022.',
       'ValdostaState本人官方教练档案标示AssistantFootballCoach–DefensiveCoordinator，并说明2021年夏到任；GeorgiaTech2022年同期报道明确他在VSU2021任防守协调员后返回GT。',[
           source('B_240_vsu',None,'2021 season','Title; opening2021arrival anddefensivecoordinatorparagraph','任职机构自己登记正式职称及年份。'),
           source('B_240_gt','2022-09-29','2021 VSU season;2022 GT return','Caption after hometownbackground describing2021VSU and2022GT','接收机构同步说明既往任职和返校年份。')],
       wording='What position did Jason Semore hold at Valdosta State before returning to Georgia Tech in 2022?')

assert len(RECORDS)==len(ROWS)==24
assert {r['unit_id'] for r in RECORDS}=={r['unit_id'] for r in ROWS.values()}
assert all(r['benchmark_read'] is False for r in RECORDS)
save_agent('AGENT_B_INDEPENDENT.json',RECORDS,notes=[
    'Trusted unblinded research controller only. Actual preflight/gate prerequisite satisfied by root session before assignment.',
    'No raw benchmark, prior assistant-answer files, natural retrieval, model calls, selection or closure was performed by AgentB.',
    'Sources remain outside runtime capsule and frozen corpus. HTTP200 blocks/redirectedwrongpages are explicitly not valid evidence.',
    'FACT_VERIFIED means assistant factual/source review only; no humanPASS is fabricated. Parent must apply structural audit and later benchmark comparison.',
    'B_225 calendar scope andB_236 initialretailscope are explicitly qualified; root must preserve limitations before review.'
])
print(json.dumps({'records':len(RECORDS),'counts':{s:sum(r['assistant_disposition']==s for r in RECORDS) for s in sorted({r['assistant_disposition'] for r in RECORDS})},'path':str(OUT/'AGENT_B_INDEPENDENT.json')},ensure_ascii=False))
