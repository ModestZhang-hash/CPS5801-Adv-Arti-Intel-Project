from workflow import *
from structure import build
from collections import Counter

order=read(BASE/'processing_order.json')['all_500_in_order']
def uid(rank,n=1):return f'{order[rank-1]}#c{n:03d}'
edges=[]
def eq(a,b):
    def node(x):return uid(*x) if isinstance(x,tuple) else uid(x) if isinstance(x,int) else x
    edges.append({'left':node(a),'right':node(b),'type':'EQUIVALENT_FACT','basis':'Manual question-only comparison: same entity, factual relation, event edition and time scope; not answer equality.'})
def group(ranks,anchor,basis):
    for r in ranks:
        for u in units:
            if u['global_rank']==r:edges.append({'left':u['unit_id'],'right':anchor,'type':'SAME_DECISIVE_EVENT','basis':basis})

data=read(OUT/'COMPONENTS_PRELOOKUP.json');units=data['components']
# The verbatim repeated two-store query must also retain both explicit targets.
store=next(u for u in units if u['global_rank']==395)
store['proposed_wording']=SPLITS[262][0]
second={**store,'unit_id':uid(395,2),'component_ordinal':2,'proposed_wording':SPLITS[262][1]}
units.insert(units.index(store)+1,second)
for u in units:
    if u['global_rank'] in {313,327,347,419,430,455}:u['stratum']='H';u['temporal_anchor']='Fixed historical fact/product specification, not a current holder/latest relation.'
    if u['global_rank']==387 and u['component_ordinal']==2:u['stratum']='H'
save(OUT/'COMPONENTS_PRELOOKUP_CORRECTED.json',{**data,'created_utc':now(),'components':units,'previous_registration_sha256':sha(OUT/'COMPONENTS_PRELOOKUP.json'),'correction':'Before any source/benchmark lookup: preserve both stores in the repeated rank395 query, and classify founders/product specifications/first historical milestone as H. Prior299-component registration retained unchanged.'})
# structure.build reads the original by design; inject a parameter-free temporary
# loader mapping only for the corrected NEW input, never modify the original file.
import structure
original_read=structure.read
structure.read=lambda p:read(OUT/'COMPONENTS_PRELOOKUP_CORRECTED.json') if Path(p)==OUT/'COMPONENTS_PRELOOKUP.json' else original_read(p)

for a,b in [
(253,(292,1)),((257,1),'rgb:en_refine:259#c001'),((257,2),'rgb:en_int:80#c001'),
(263,'rgb:en_int:14#c002'),((267,2),'rgb:en_refine:23#c001'),(268,'rgb:en_int:67#c001'),(269,'rgb:en_int:40#c001'),
((272,2),'rgb:en_int:75#c002'),(273,'rgb:en_int:20#c002'),(274,(302,1)),(279,'rgb:en_int:5#c001'),
(285,'rgb:en_int:54#c001'),((287,1),'rgb:en_refine:58#c001'),((287,2),'rgb:en_refine:55#c001'),
(288,(437,2)),(289,'rgb:en_int:45#c001'),(290,'rgb:en_int:68#c001'),
((307,1),'rgb:en_refine:78#c001'),((312,1),'rgb:en_refine:140#c001'),
(315,'rgb:en_int:7#c001'),(318,'rgb:en_int:13#c001'),(323,'rgb:en_int:74#c002'),
(329,(282,1)),(330,(477,1)),(333,(322,2)),(334,'rgb:en_int:24#c001'),(335,'rgb:en_int:26#c001'),
(352,'rgb:en_int:7#c001'),(354,'rgb:en_int:62#c001'),(358,(272,1)),(359,'rgb:en_refine:185#c001'),
(360,(402,2)),(364,(407,2)),((362,1),'rgb:en_refine:159#c001'),((362,2),'rgb:en_refine:160#c001'),
(367,'rgb:en_refine:80#c001'),(369,'rgb:en_int:59#c001'),(373,'rgb:en_int:0#c002'),
(374,(252,1)),((377,2),'rgb:en_refine:61#c001'),(380,'rgb:en_int:22#c002'),(383,'rgb:en_int:55#c001'),
(385,'rgb:en_int:6#c002'),((395,1),(262,1)),((395,2),(262,2)),
((397,1),'rgb:en_refine:96#c001'),(404,'rgb:en_int:44#c002'),(405,(277,1)),
((407,1),'rgb:en_int:78#c002'),((427,1),(407,2)),((427,2),'rgb:en_int:14#c002'),
(424,'rgb:en_int:43#c002'),(429,'rgb:en_int:52#c001'),(439,(317,1)),
((442,1),'rgb:en_refine:31#c001'),(444,(482,1)),(449,(407,1)),(454,(377,1)),
(455,(327,1)),((457,2),'rgb:en_refine:290#c001'),(460,(447,1)),(465,(402,1)),
((472,1),'rgb:en_refine:265#c001'),(473,'rgb:en_int:6#c001'),(476,351),
(478,'rgb:en_int:39#c001'),(483,'rgb:en_int:74#c001'),(484,'rgb:en_int:4#c002'),
(488,'rgb:en_int:90#c001'),(493,'rgb:en_int:39#c002'),(497,'rgb:en_int:13#c001'),(500,(387,1)),
(394,'rgb:en_int:61#c001'),((462,1),'rgb:en_refine:230#c001')
]:eq(a,b)

for ranks,anchor,basis in [
([257,263,364,372,407,427,449],'rgb:en_int:14#c002','Same95th/2023AcademyAwards ceremony; prior executed family.'),
([282,329],'rgb:en_int:3#c001','Same79thGoldenGlobes edition; prior executed family.'),
([264,444,482],'rgb:en_int:25#c001','Same2022USOpen edition; prior executed family.'),
([447,460],'rgb:en_int:17#c001','Same2022AustralianOpen edition; prior executed family.'),
([324,392,413,423,467,487],'rgb:en_int:32#c001','Same2022FIFAWorldCup edition; inherited whole-edition family and prior executed overlap.'),
([258,267,484],'rgb:en_int:99#c001','Same2022WinterOlympics edition; retain previously documented whole-edition grouping.'),
([308,315,352,404],'rgb:en_int:44#c001','Same2022NobelStockholm prize edition/ceremony; retain existing grouping, noNobelPeaceOslo merge.'),
([362],'rgb:en_refine:160#c001','SameQueenElizabethIIstatefuneral episode; prior executed family.'),
([393,492],'rgb:en_int:34#c001','SameQueenElizabethIIdeath episode; prior executed family.'),
([433],'rgb:en_refine:254#c001','SameAmazon/iRobot proposed acquisition episode; announced deal price and status linked to prior executed family.'),
([385,473],'rgb:en_int:8#c001','SameSuperBowlLVI/2022 event; retained source-parent links propagate exposure.'),
([363,378,417],'rgb:en_int:92#c002','SameSuperBowlLVII/2023event; inherited multi-year parent links retained.'),
([273,322,333],'rgb:en_int:20#c001','Same2023FrenchOpen edition.'),
([287],'rgb:en_refine:55#c001','Same2022FrenchOpen edition.'),
([288,437],'rgb:en_refine:54#c001','Same2023AustralianOpen edition.'),
([377,454],'rgb:en_int:23#c001','Same2023Wimbledon edition.'),
([306,326],'rgb:en_fact:36#c001','Same2014FIFAWorldCup edition, distinct from other years.'),
([321],'rgb:en_fact:37#c001','Same2010FIFAWorldCup edition.'),
([466],'rgb:en_fact:67#c001','Same2018FIFAWorldCup edition.'),
([304,332],uid(332),'Same2023/80thGoldenGlobes ceremony, distinct from79th.'),
([442],'rgb:en_refine:31#c001','Same2022CMAAwards edition.'),
([424],'rgb:en_int:43#c001','SameShinzoAbe assassination episode; statefuneral separately registered.'),
]:group(ranks,anchor,basis)

exclusions={
'255':'原题未指明男子或女子全能；2022年美国体操全国赛有不同组别冠军，不能从benchmark选择性别。',
'260':'未限定国家、货币、厂商型号及售价类型；RTX4090现价与上市建议价不是同一事实，不能擅自改为上市价。',
'278':'Meta Connect是重复举办的活动，原题未给年份或届次。',
'295':'Google存在不同时期AR设备项目，原题未指明项目或发布事件；不能用benchmark选定代号。',
'296':'Amazon的AI助手与office场景未指明具体产品或版本，不能替换为Microsoft产品。',
'297':'未明确名义/实际GDP口径及统计版本，不能自行选定某次初值或修订值。',
'298':'未标识具体Seinfeld衍生节目或集数，项目名称与某集标题不能互换。',
'300':'未标识Meta具体AI计算系统或发布事件，不能从答案反向选定历史项目。',
'303':'未说明国家、就业统计系列或统计版本，不能自行补成美国非农新增就业。',
'309':'Lullaby有不同年份的同名电影，原题未给年份或制作信息。',
'313':'未标明颁奖机构、奖项或年份；不能自行补成某届Emmy奖。',
'316':'Titanic存在不同年份的同名电影，不能仅凭知名度选择1997年版本。',
'317.2':'未区分首轮全部候选人与第二轮候选人；不得选择性省略原题要求的候选范围。',
'319':'未给事故日期或可唯一识别的事件标记，不能从benchmark补全事件身份。',
'320':'未指明产品类别或具体发布事件；同一秋季可有多个新品。',
'325':'未给总部设置事件或时间范围；计划选址、区域办公室与实际运营总部不能直接互换。',
'330':'Sweetwater存在不同年份的同名影片，不能自行补成2023年篮球电影。',
'350':'未标明具体工会养老金计划、拨款或救助事件，单一金额没有唯一对象。',
'353':'未限定国家、订阅套餐或计费条件；不能把历史新闻中的涨价当作T0现行统一价格。',
'355':'未指定可判定的类型分类体系；多种genre标签不足以形成唯一事实答案。',
'365':'原题缺少关键谓词，无法确定问的是芯片公布、发布、上市还是其他事件。',
'366':'原题所称NFL president未明确对应职位，不能擅自改问commissioner或某球队主席。',
'368':'未限定国家、买断/订阅、适用车辆或版本；不能把某次历史涨价当作统一现价。',
'384':'Wine OFF the Fox为重复举办的活动，原题未指定年份或场次。',
'387':'未标识哪一代Google折叠手机；不能借benchmark补成2023年Pixel Fold，也不能将后继产品换成原题。',
'389':'首播平台/市场未定，Channel4播出与Netflix上线属于不同事件。',
'394':'原题没有世界杯年份；不能因Argentina或历史benchmark擅定赛事届次。',
'400':'未指明赛季或首季，计划开赛与实际开赛不能互换。',
'401':'Mulan有动画与真人同名电影，原题未给年份或形式。',
'408':'未给碰撞日期、飞机或事件编号，地点不足以唯一指定事故。',
'418':'未指明Doctor版本、季度或具体换角事件，“new companion”缺少唯一指代。',
'422':'未限定国家、货币和计费条件；历史Netflix Basic套餐不能直接当作T0通用价格。',
'426':'首播可指AMC+提前上线或AMC线性播出，原题未限定平台/市场。',
'435':'未指明Nope中具体马匹或场景，不能把某一匹马的名字当作所有指代。',
'450':'未明确司法辖区和学年；法案下每生金额随年度拨款变化，不能沿用历史新闻数字。',
'452':'August没有年份，不能擅自补成2022年或选择某次修订数据。',
'458':'同一CEO存在不止一次国会听证，原题未给委员会或届次。',
'462.1':'原题要求U.S.，常见domestic票房含加拿大；估计值与最终值也需区分，不能直接冒充纯美国实际票房。',
'470':'未指定国家、设备型号和租赁条件；不能默认采用美国某年7天工具箱价格。',
'477':'Sweetwater的同名影片身份未定，发行日与导演两个组件均不能反向选定年份。',
'486':'The Avengers有1998年与2012年等同名电影，不能仅凭benchmark选定Marvel版本。',
'495':'“new AI company”未指明成立事件；不能把T0锚定变成任意历史新闻事件或最新产品名。',
}
result=build(edges,exclusions)
save(OUT/'STRUCTURE_BEFORE_SOURCE_LOOKUP.json',result)
save(OUT/'STRUCTURAL_DECISION_SEAL.json',{'created_utc':now(),'files':[{'path':str(OUT/n),'sha256':sha(OUT/n)} for n in ['COMPONENTS_PRELOOKUP.json','COMPONENTS_PRELOOKUP_CORRECTED.json','STRUCTURE_BEFORE_SOURCE_LOOKUP.json']],'raw_benchmarks_read':False,'source_lookup_started':False})
print(dict(Counter(u['assistant_disposition'] for u in result['components'])))
for u in result['components']:
    if u['assistant_disposition']=='NEEDS_SOURCE_RESEARCH':print(f"{u['global_rank']}.{u['component_ordinal']}|{u['unit_id']}|{u['proposed_wording']}")
