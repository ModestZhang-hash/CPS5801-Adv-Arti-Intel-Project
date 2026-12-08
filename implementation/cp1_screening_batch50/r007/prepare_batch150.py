"""Authorized ranks 51-200 only. Persist complete decomposition before lookup.
No benchmark field is read and no historical builder is run.
"""
import json, hashlib
from pathlib import Path
from datetime import datetime, timezone
ROOT=Path(__file__).resolve().parents[3]
BASE=ROOT/'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50'
OUT=BASE/'next150_20261008_r001'
T0='2026-10-03T07:18:08.027012Z'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def now():return datetime.now(timezone.utc).isoformat()
def save(n,x):
    with (OUT/n).open('x',encoding='utf-8',newline='\n') as f:json.dump(x,f,ensure_ascii=False,indent=2);f.write('\n')
# Every explicitly requested component, in original reading order.
SPLITS={
52:['When was the 95th Academy Awards ceremony held?','When was the 94th Academy Awards ceremony held?'],
57:['Who played Adrianna Tomaz in Black Adam?','Who played Ishmael Gregor in Black Adam?'],
62:["Who designed Naomi Biden’s wedding dress?","When was Naomi Biden’s wedding held?"],
67:['Who won the 2022 Citrus Bowl?','Who won the 2023 Citrus Bowl?'],
72:['Who won the 2022 FIFA World Cup final?','Who was the runner-up of the 2022 FIFA World Cup?'],
77:['Who were the winners of the 2022 Nobel Prize in Chemistry?','Who were the winners of the 2022 Nobel Prize in Physics?'],
82:['What was the Nintendo Switch release date of Pikmin 4?','What was the Nintendo Switch release date of Splatoon 3?'],
87:['Who played Billy Batson in Shazam! Fury of the Gods?','Who played Hespera in Shazam! Fury of the Gods?'],
92:['Who directed Polite Society?','What was the release date of Polite Society?'],
97:["What was Tesla’s revenue in Q1 2022?","What was Tesla’s revenue in Q2 2022?"],
102:['Who played Barbie in Barbie?','Who played Ken in Barbie?'],
112:['When did the 2022 Paralympic Winter Games start?','When did the 2022 Olympic Winter Games start?'],
117:['Where did EMNLP 2023 take place?','When did EMNLP 2023 take place?'],
122:['Who won the 2022 U.S. Senate election in Nevada?','Who won the 2022 U.S. Senate election in Florida?'],
127:['Which team won the 2022 Peach Bowl?','Which team won the 2022 Super Bowl?'],
132:['Who voices Batman in Batwheels?','Who voices Redbird in Batwheels?'],
137:['When did the 2022 Olympic Winter Games start?','When did the 2022 Olympic Winter Games end?'],
142:['When was the 2023 NBA Draft?','When was the 2022 NBA Draft?'],
147:['Which party controlled the U.S. House following the 2022 midterm elections?','Which party controlled the U.S. Senate following the 2022 midterm elections?'],
152:['Where was the 2023 CAA World Congress of Sports?','When was the 2023 CAA World Congress of Sports?'],
157:["Who was the men’s year-end No. 1 in tennis in 2022?","Who was the women’s year-end No. 1 in tennis in 2022?"],
162:['Who killed Shinzo Abe?','When was Shinzo Abe killed?'],
167:['Where was the 2022 Super Bowl held?','Where was the 2023 Super Bowl held?'],
172:['What was the unemployment rate in November 2022?','What was the inflation rate in November 2022?'],
177:["Who won the men’s singles title at the 2023 French Open?","Who won the women’s singles title at the 2023 French Open?"],
182:['Who won the 2022 Super Bowl?','Who was the MVP of the 2022 Super Bowl?'],
187:['When was Google I/O 2022 scheduled?','Where was Google I/O 2022 scheduled?'],
192:['Who directed Carole King & James Taylor: Just Call Out My Name?','When did Carole King & James Taylor: Just Call Out My Name premiere?'],
195:['Who was the chairman of Toulouse as of '+T0+'?','Under whose ownership was Toulouse as of '+T0+'?'],
197:['Who was the MVP of the 2022 Super Bowl?','Who was the MVP of the 2023 Super Bowl?']}
REWORD={60:'When did Rishi Sunak become Prime Minister of the United Kingdom?',65:'Who won Male Vocalist of the Year at the 2022 CMA Awards?',69:'When did Russia invade Ukraine?',71:"Who was the women’s year-end No. 1 in tennis in 2020?",81:'Who was the president of FIFA as of '+T0+'?',86:'Who was the CEO of Nintendo throughout 2021?',101:'Who was the CEO of Tesla throughout 2021?',106:'Which city hosted the 2004 Olympic Games?',111:'Who acquired WhatsApp?',125:'How many teams were to be included in the expanded College Football Playoff?',126:'Which city hosted the 2012 Olympic Games?',130:'What was the weight of the original Surface Laptop SE?',140:'Which album won Album of the Year at the 2022 GRAMMY Awards?',144:'What was the name of the sequel to The Legend of Zelda: Breath of the Wild as of '+T0+'?',150:'Which teams played in the 2021–22 NBA Finals?',159:'Who was the new CEO of CNN?',175:"Who was the men’s year-end No. 1 in tennis in 2022?",183:'What was the U.S. inflation rate in August 2022?',193:'Which organization trained the original LLaMA?',200:'Who killed Shinzo Abe?'}
AMBIG={54:'“new head coach”未指明任命事件；不能静默改问T0现任教练。',56:'“released”可能指论文公开、API测试或商业开放；须查证后保留不同定义，不能任选日期。',59:'“debut weekend at U.S.”须区别北美统计与美国、估计与最终票房。',68:'收购报价／已完成交易价值及宣布／完成状态未指定。',69:'未限定2014年入侵还是2022年全面入侵，不能用benchmark补题意。',74:'未定义主角或完整演员范围；不能任取几名演员作完整答案。',75:'Maven实体未唯一识别，不能从benchmark反推公司。',84:'“technology”接受粒度未定义；GPT版本、模型家族与产品名并非同一答案。',88:'未限定项目版本或任命事件；拟议导演与实际完成作品须区分。',92:'电影上映组件未指定地区或电影节／院线／流媒体。',104:'“new president”任命事件未限定，不能静默替换为T0现任。',105:'Sports Star奖项主办方／地点不唯一，2022可指举办年或表彰年度。',108:'Georgia国家／美国州、选举年份和职位均未指定。',114:'收购对象名称及交易事件须唯一识别，不从benchmark推断。',115:'舞台剧不同演出版本的主角不唯一，未限定制作／地点／演出期。',118:'QS排名未限定全球综合、学科或其他榜单。',124:'未指定艾美奖届次，不能任选年度。',125:'expanded未限定扩军方案／赛季，不能任选12队方案。',129:'职称及其T0适用状态需要原始机构材料。',138:'未区别宣布估值与实际成交对价、单位和统计口径。',139:'未指定开售地区，不能静默采用美国或另一市场。',149:'“last match”须区分单打与双打，不能由benchmark选择。',155:'原计划上线还是实际上线、地区和公开测试阶段未指定。',159:'“new CEO”未指明CNN任命事件，不能静默改问T0现任。',164:'须区分和解款、律师费及总支出，不能以新闻金额代替协议。',172:'未指定国家；通胀还未指定指数、同比／环比或季调口径。',174:'“new sporting director”未指定任命事件，不能静默改问T0现任。',178:'“new venture”未指定宣布事件，不能以熟知项目补题意。',179:'2022 Met Gala场馆具有明确事件范围，须原始机构核验。',183:'未指定同比／环比、指数及是否季调。',188:'Monarch角色可明确，但须辨认电视版本与官方演员表。',192:'首播组件须区分首播电视网络与其他发行窗口。',195:'Toulouse俱乐部实体及chairman／president职称须原始记录确认，不能任选人名。',198:'BioShock作品／筹备版本与导演任命阶段未指明。'}
# Event grouping is structural, not based on answers or truth.
EVENTS={
'OSCARS94':[52,134],'OSCARS95':[52,109],'OSCARS93':[171],
'WORLD_CUP_2022_FINAL':[55,72,169],'WORLD_CUP_2022_GROUP_DRAW':[143],
'QUEEN_DEATH':[53],'QUEEN_FUNERAL':[100,180],
'SUPERBOWL_2022':[113,127,167,182,184,197],'SUPERBOWL_2023':[167,197],'PEACHBOWL2022':[98,127],
'CITRUSBOWL2022':[67,194],'CITRUSBOWL2023':[67],
'GRAMMY2023':[99],'GRAMMY2022':[140],
'USOPEN2021':[76],'AO2022':[154],'AO2023':[85],'RG2022':[79,119],'RG2023':[145,177],
'TENNNIS_YEAR_END2022':[157,175],'BARBIE':[102],'BLACKADAM':[57],
'SHAZAM2':[63,87],'POLITESOCIETY':[92,185],'EMNLP2023':[117,189],
'CAA2023':[152,199],'ABE_ASSASSINATION':[162,200],'BEIJING2022':[107,112,137],
'PIKMIN4':[82,103],'SPLATOON3':[82,120],'ZELDA_TOTK':[70,144],
'USMIDTERM_CHAMBER2022':[147,170],'B ATWHEELS':[132],
'CITRUSBOWL2022':[67,194]}
PRIOR={'OSCARS94':['rgb:en_int:14#c001'],'OSCARS95':['rgb:en_int:14#c002','rgb:en_refine:260#c001'],'OSCARS93':['rgb:en_fact:63#c001'],'WORLD_CUP_2022_FINAL':['rgb:en_int:32#c001'],'WORLD_CUP_2022_GROUP_DRAW':['rgb:en_int:56#c001'],'QUEEN_DEATH':['rgb:en_int:34#c001'],'QUEEN_FUNERAL':['rgb:en_refine:160#c001'],'PEACHBOWL2022':['rgb:en_refine:234#c001'],'GRAMMY2023':['rgb:en_int:71#c001'],'AO2022':['rgb:en_int:17#c001'],'USMIDTERM_CHAMBER2022':['rgb:en_int:53#c001'],'B ATWHEELS':['rgb:en_refine:194#c001']}
DIRECT_PRIOR={78:'rgb:en_refine:254',95:'rgb:en_refine:85',136:'rgb:en_fact:97',156:'rgb:en_fact:33',165:'rgb:en_refine:289'}
def main():
    OUT.mkdir(parents=True,exist_ok=True)
    if (OUT/'COMPONENTS_PRELOOKUP.json').exists():raise RuntimeError('Already registered; retain sealed decomposition')
    order=json.loads((BASE/'processing_order.json').read_text(encoding='utf-8'))['all_500_in_order']
    frame={r['source_id']:r for r in map(json.loads,(BASE/'parent_frame_500.jsonl').read_text(encoding='utf-8').splitlines())}
    prior=json.loads((BASE/'exclusion_register.json').read_text(encoding='utf-8'))
    protected=[BASE/'CP1_batch50_screening.md',BASE/'scope_correction_20261008_r003/CURRENT_STATE.json',BASE/'closeout_20261008_r001/CLOSEOUT_RESULT.md',ROOT/'docs/CP1_formal_question_selection_and_annotation_protocol_v2.5_2026-09-28.md',BASE/'processing_order.json']
    save('AUTHORIZATION.json',{'user_request':'我现在正式确认授权你开始下阶段的150条原始记录的处理工作','recorded_utc':now(),'scope':'Only ranks 51-200; source/truth assistance and one simplified Markdown human review form; three internal 50-parent checkpoints','T0_utc':T0,'protocol_sha256':sha(protected[3]),'selection_authorized':False,'real_dispatch_enabled':False,'human_reviews_blank':True,'starting_preflight':'outputs/cp1_isolation/r001/checks/20261008T132104881461Z/ISOLATION_PREFLIGHT.json'})
    save('PRESERVATION_BASELINE.json',[{'path':str(p.relative_to(ROOT)),'sha256':sha(p)} for p in protected])
    parents=[];components=[]
    for rank,sid in enumerate(order[50:200],51):
        r=frame[sid];qs=SPLITS.get(rank,[REWORD.get(rank,r['original_query'])]);ids=[]
        for k,q in enumerate(qs,1):
            uid=f'{sid}#c{k:03d}';ids.append(uid)
            components.append({'unit_id':uid,'source_id':sid,'rank':rank,'ordinal':k,'original_query':r['original_query'],'proposed_wording':q,'transformation_rationale':'全部明示组件按原顺序登记；仅语法／明确时间锚定，不以答案选组件。','stratum':'U' if rank in [54,68,75,81,86,101,104,114,125,129,144,147,159,170,174,195] else 'H','scope_note':AMBIG.get(rank,'保留原题明确的事件／年份；具体适用范围随独立原始来源记录。'),'screening_status':'PENDING_SCREEN','human_decision':None,'human_note':None,'human_screener':None,'human_review_date':None})
        parents.append({**r,'processing_rank':rank,'batch_local_rank':rank-50,'component_ids':ids,'internal_checkpoint':(rank-51)//50+1,'scope_registered_utc':now()})
    save('PARENT_PROJECTION.json',parents)
    save('COMPONENTS_PRELOOKUP.json',{'created_utc':now(),'before_truth_lookup':True,'before_benchmark_read':True,'parents':150,'components':components})
    save('STRUCTURAL_GROUPING_PRELOOKUP.json',{'events':EVENTS,'prior_anchors':PRIOR,'direct_prior':DIRECT_PRIOR,'previous50_edges_sha256':sha(BASE/'closeout_20261008_r001/FAMILY_AND_EXPOSURE_AUDIT.json'),'same_parent_links':'All siblings are linked; event edges can join unrelated event episodes through multi-part parents, as required by v2.5.','full_frame_frozen':False})
    save('TASK_STATUS.json',{'stage':'DECOMPOSITION_REGISTERED_BEFORE_LOOKUP','parents_registered':150,'source_truth_lookup_started':False,'assistant_processing_complete':False,'human_review_complete':False,'selection_authorized':False,'real_dispatch_enabled':False})
    print(json.dumps({'output':str(OUT),'parents':len(parents),'components':len(components),'first_rank':51,'last_rank':200},ensure_ascii=False))
if __name__=='__main__':main()
