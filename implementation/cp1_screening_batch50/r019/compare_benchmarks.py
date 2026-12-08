from workflow import *
from collections import Counter
b=read(OUT/'BENCHMARKS_AFTER_INDEPENDENT_SEAL.json');units=read(OUT/'INDEPENDENT_SCREENING.json')['components']
pair_index={
 '252.1':0,'252.2':1,'262.1':0,'262.2':1,'267.1':1,'267.2':0,
 '272.1':0,'272.2':1,'277.1':0,'287.1':1,'287.2':0,'302.1':0,'302.2':1,
 '307.2':1,'317.1':0,'322.1':1,'322.2':0,'327.1':0,'327.2':1,
 '332.1':0,'332.2':1,'347.1':0,'377.1':1,'377.2':0,'397.1':0,'397.2':1,
 '402.1':0,'402.2':1,'432.1':0,'432.2':1,'437.1':1,'437.2':0,
 '442.1':0,'442.2':1,'448.2':1,'457.2':1,'472.1':0,'472.2':1}
stale={
 '275.1':'RishiSunak是早期任职答案；既有T0前官方任职记录已变更，独立答案保持AndyBurnham。',
 '277.1':'Bard为旧产品品牌，Google官方2024年已更名Gemini，早于T0。',
 '425.1':'936172为2022-01-02保守快报；T0前2021年10K及2025官方历史表为最终936222，不把版本差异掩盖成相同数字。',
 '469.1':'BrentPry是2022历史任职答案；2025年11月已由JamesFranklin出任，2026履历支持既有T0。',
 '472.2':'JonathanAkeroyd为旧任；JoshuaSchulman官方任职日期2024-07-17，早于T0。'}
partial={'272.1','272.2','293.1','307.2','332.1','344.1','348.1','349.1','397.2','409.1','432.1','432.2','459.1','489.1'}
notes={
 '254.1':'Aces是LasVegasAces队名简称。','266.1':'Disney为TheWaltDisneyCompany简称，交易实体范围保持独立记录。',
 '267.1':'原始数组女／男顺序与原问男／女阅读顺序相反；按已封存的性别项目及来源对应，取第2项。',
 '267.2':'同上，女500米对应原始数组第1项，未以数组位置改写独立答案。',
 '271.1':'6.036billion按原标签两位小数四舍五入为6.04；独立真值保留精确金额，不修改执行精度规则。',
 '287.1':'原始数组女／男顺序相反，按封存的性别冠军映射第2项。','287.2':'按封存性别冠军映射第1项；重音符号为同一实体拼写。',
 '299.1':'原标签2024与独立来源Spring2024在年份精度相容；独立记录另说明春季及不同考试窗口。',
 '310.1':'SanDiego与所证家庭监禁城市一致，独立记录补充拘押类型。',
 '317.1':'只比较胜选者组件：Macron对应第1项；不将第2项自动视作全体候选人集合。',
 '322.1':'父数组女／男次序相反，男亚军取第2项。','322.2':'女亚军取第1项，重音拼写对应同一实体。',
 '327.1':'A15是A15Bionic的芯片型号简称。','327.2':'A16是A16Bionic型号简称。',
 '332.2':'BeverlyHills与所证场所所在地一致；不因此把执行真值精度降至任意城市。',
 '356.1':'10.389billion按标签一位小数为10.4；不据此修改精确真值或执行容差。',
 '357.1':'六家公司完整集合一致，顺序不影响；Alphabet不被自动替换为Meta。',
 '367.1':'两支总决赛球队完整集合一致。','370.1':'Meta为研发主体，MetaAI为其研究团队。',
 '377.1':'原数组女／男次序，男冠军对应第2项。','377.2':'女冠军及其两种重音拼写对应第1项。',
 '388.1':'19.739billion按标签一位小数为19.7；独立记录仍保留原财报精确值。',
 '397.1':'Dyersville,Iowa与独立来源球场地点一致；电影原钻石场与MLB球场仍区分。',
 '403.1':'225985145美元以整百万近似显示为226million；含股票授予价值的总薪酬口径保持。',
 '437.1':'原数组女／男顺序，男冠军取第2项。','437.2':'女冠军取第1项。',
 '451.1':'省略中间首字母P不改变实体；new不作为刚任命证明。',
 '457.2':'Copilot在原问题Office场景中为Microsoft365Copilot简称。',
 '468.1':'原始四人完整集合一致，省略中间首字母，顺序不影响。',
 '475.1':'Austin城市一致，独立来源补充Texas及主场馆。','480.1':'2.41million数值一致；独立记录明确全球付费会员净增单位。'}
out=[]
for r in b['component_records']:
    k=r['id'];parent=r['parent_benchmark_answer'];index=pair_index.get(k)
    mapped=parent[index] if index is not None else parent
    status='BENCHMARK_MATCH';why=notes.get(k,'同一事实的姓名／实体／数量或完整日期与独立来源相符；仅作benchmark对照，不产生人工批准。')
    if k in stale:status='BENCHMARK_STALE_OR_WRONG';why=stale[k]
    elif k in partial:status='BENCHMARK_UNCLEAR';why='父benchmark仅给月日，未给年份；月日与独立完整日期相容，但本批不补造benchmark未给的年份或降低真值精度。'
    elif k=='341.1':status='BENCHMARK_UNCLEAR';why='主来源只确认2015年，benchmark更细到December2015；未独立确认月份，不能以benchmark回填。'
    elif k=='485.1':status='BENCHMARK_UNCLEAR';why='MPC主文给G.Borisov，benchmark给GennadiyBorisov；当前主证未闭合全名转写对应，不能凭benchmark扩写名字。'
    out.append({**r,'status':status,'mapped_component_benchmark':mapped,'mapping':{'parent_index_zero_based':index,'method':'Explicit post-seal semantic role mapping; parent retained verbatim. Gender/event role can reverse array order.' if index is not None else 'Single target aliases or complete collection; parent retained.'},'comparison_explanation':why})
save(OUT/'BENCHMARK_COMPARISON.json',{'created_utc':now(),'independent_seal_sha256':sha(OUT/'INDEPENDENT_DECISION_SEAL.json'),'benchmark_access_sha256':sha(OUT/'BENCHMARKS_AFTER_INDEPENDENT_SEAL.json'),'records':out,'counts':dict(Counter(x['status'] for x in out)),'independent_truth_changed':False})
incidental=[u['unit_id'] for u in units if u['assistant_disposition']!='FACT_VERIFIED' and u['source_id'] in {r['source_id'] for r in out}]
save(OUT/'BENCHMARK_EXPOSURE_AUDIT.json',{'created_utc':now(),'only_parents_with_independently_verified_component_opened':True,'parent_answers_opened':b['parent_answers_opened'],'verified_components_compared':len(out),'ineligible_sibling_values_incidentally_visible_in_whole_parent_answers':incidental,'clarification':'The initial BENCHMARKS_AFTER_INDEPENDENT_SEAL protected_or_structurally_excluded_answers_opened=false flag meant no separately excluded parent was looked up. Literally it is overbroad: complete raw parent answers necessarily include these unverified sibling values. They were incidentally exposed only after the independent seal and were not used to infer their truth or resolve scope. This audit corrects that statement without overwriting the access record.','prior_executed_or_reserved_family_answers_opened':False,'non_answer_raw_evidence_exposed_to_model':False,'controller_blindness_claimed':False})
print(json.dumps({'counts':dict(Counter(x['status'] for x in out)),'parents':b['parent_answers_opened'],'incidental_siblings':len(incidental)}))
