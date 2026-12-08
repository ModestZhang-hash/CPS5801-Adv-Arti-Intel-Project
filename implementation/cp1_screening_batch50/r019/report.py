from workflow import *
from collections import Counter

data=read(OUT/'COMPONENT_LEDGER.json');u=data['components'];s=read(OUT/'TASK_STATUS.json');v=read(OUT/'DELIVERY_VALIDATION.json');assert v['passed']
fresh=ROOT/'outputs/cp1_isolation/r001/checks/20261018T153614103486Z/ISOLATION_PREFLIGHT.json';pf=read(fresh);assert pf['passed'] and pf['model_dispatch_count']==0 and pf['T0_utc']==T0
gate={'screening_boundary_verified':True,'real_dispatch_enabled':False,'T0_utc':T0,'preflight_report':str(ROOT/'outputs/cp1_isolation/r001/checks/20261003T132207000341Z/ISOLATION_PREFLIGHT.json')}
save(OUT/'ISOLATION_SESSION_VERIFICATION.json',{'recorded_utc':now(),'start_actual_preflight':read(OUT/'AUTHORIZATION.json')['start_actual_preflight'],'start_actual_preflight_sha256':read(OUT/'AUTHORIZATION.json')['start_actual_preflight_sha256'],'delivery_actual_preflight':fresh.relative_to(ROOT).as_posix(),'delivery_actual_preflight_sha256':sha(fresh),'delivery_preflight_passed':pf['passed'],'delivery_preflight_created_utc':pf['created_utc'],'gate_command':'python -B implementation/cp1_isolation/r001/gate.py','gate_exit_code_observed':0,'gate_stdout_json_observed':gate,'gate_baseline_reference_note':'gate.py intentionally references ACTIVE_BOUNDARY sealed 2026-10-03 evidence. The fresh actual AppContainer run is separately bound above; ACTIVE_BOUNDARY and FROZEN_BASELINE were not refreshed.','protocol_sha256':pf['protocol_sha256'],'T0_utc':T0,'real_dispatch_count':0,'future_experiment_isolation_claimed':False})

def link(p,t):return f'[{t}](<{Path(p).as_posix()}>)'
c=s['assistant_dispositions'];lines=['# CP1 总序251–500处理报告','',
'已完成本次授权范围内全部250条原始记录的助手初审与人工审核材料交付，形成300个组件。人工审核尚未开始，本批正式PASS为0。','',
'人工填写文件：'+link(OUT/'CP1_batch250_screening.md','CP1_batch250_screening.md')+'。沿用指定精简表，每个组件只有“审核结论”和“问题或修改”两项；审核人和实际日期在表头按真实审核批次填写一次。所有人工字段初始为空。','',
'| 助手处理结果 | 组件数 |','| --- | ---: |',f'| 已建立主来源参考答案，待本人查源与裁定 | {c["FACT_VERIFIED"]} |',f'| 既往执行／保留题族重叠，建议不采纳 | {c["PRIOR_FAMILY_OVERLAP"]} |',f'| 重复别名，建议不采纳 | {c["DUPLICATE_ALIAS"]} |',f'| 原始范围／目标不唯一，建议不采纳 | {c["AMBIGUOUS_SCOPE"]} |',f'| 来源证据未闭合，建议待核实 | {c["SOURCE_UNRESOLVED"]} |','| 合计 | 300 |','',
'122个已建立参考答案的组件中，关系分类为U12、H110。这不是新增独立题族容量：包含与既有筛选目标相同的规范身份及同父／同事件连通组，且尚无人工作出采纳裁定。不得把这些组件直接累加为可选题族、降低40U/20H要求或据此宣告真实实验可运行。','',
'233条来源与访问尝试（含历史主来源复查、缓存正文及失败）已登记。来源定位、发表日未知状态、访问记录和快照限制保留；479个已声明来源工件哈希验证一致。PDF关键页已作文本和图像核对，包括财报列、Netflix净增、NATAS频道与集团计数和赛事最终结果。错误或无关PDF、超时、403/404及空页均保留，未视作证据闭合。','',
'独立研究登记与更正先封存，再读取106个含已核实组件的原始父benchmark并比较122个组件：MATCH101，STALE_OR_WRONG5，UNCLEAR16。比较不改变独立答案，也不决定抽样优先级。月日缺年份、来源只到年份而标签精确到月份、姓名缩写的全名未闭合等按UNCLEAR说明；数字四舍五入与统计版本差异分别记录。','',
'完整父benchmark包含6个尚未核实／范围不明的同父组件值，其偶然暴露在专门审计中披露，未用于回填真值。早期访问记录中“未打开结构性排除答案”表述过宽，已追加更正说明；未覆盖原记录。所有既往执行／保留题族均未单独打开其受保护真值或证据。','',
'研究阶段更正均留有旧版本：总序395在查源前补全原题明确要求的第二家商店组件，使299组件初稿更正为300；总序304与332日期组件的等价边是查源期间补记，不能追称为查源前已登记；494的历史首次命名关系在benchmark前更正为H，继承的时间锚字符串遗漏在交付时单独更正。无独立答案在benchmark读取后被修改。','',
'## 尚未闭合的来源项目','', '| 总序／组件 | 原始单事实问题 |','| --- | --- |']
for x in u:
    if x['assistant_disposition']=='SOURCE_UNRESOLVED':lines.append(f'| [{x["global_rank"]}.{x["component_ordinal"]}](<{(OUT/"CP1_batch250_screening.md").as_posix()}#record-{x["batch_rank"]:03d}>) | {x["proposed_wording"].replace("|","\\|")} |')
lines += ['','这些项目已完成现有证据下的初审，具体检索失败或命题缺口逐条列明；不能将“处理完成”理解为它们已核验通过。人工可不采纳，或在实际查到同一命题的主来源后提出修改。正式收口时仍无权威真值的组件不能进入合格框。','',
'## 交付检查与隔离边界','',
'既定总序251–500、250父记录、300唯一组件及父子链接完全对齐；原问题逐字保留。精简表由上一批只读解析器检查，300组均恰有两项且全为空。初始材料上下文哈希另存，收到人工审核时应新建接收版本。','',
f'1434个受保护历史文件与控制工件的哈希未变，协议SHA256仍为`{pf["protocol_sha256"]}`，T0仍为`{T0}`。未重跑旧表生成器、覆盖历史审核／收口记录、刷新封存基线或改变自然语料。','',
'交付后实际AppContainer preflight通过：'+link(fresh,'本次ISOLATION_PREFLIGHT.json')+f'（`{pf["created_utc"]}`）。3个隔离slot各实际拒绝2061次保护文件读取、6次目录访问、6次写入，并拒绝网络；12项合成测试通过。冻结自然语料15424条及索引／矩阵身份通过验证，真实检索及模型dispatch均为0。','',
'实际gate.py随后通过，screening_boundary_verified=true，real_dispatch_enabled=false。gate指向既有ACTIVE_BOUNDARY的2026-10-03封存报告是其原有行为；本次实际运行报告另行绑定，不为让gate显示新日期而改写控制文件。','',
'这些结果只验证当前step1筛选边界和合成执行检查，不证明所有未来实验均已隔离。该聊天是可信、非盲的真值筛选控制器，不能复用为盲实验Agent。全部新材料位于可信筛选输出区，未放入runtime/cp1_isolation/r001_container或冻结检索材料。真实dispatch保持锁定；本次未进行正式收口、最终全框冻结、代表选择、随机排序、真实检索、实验模型调用或其他聊天消息发送。','',
'## 可追溯台账','',
'- '+link(OUT/'PARENT_LEDGER.json','250条父记录台账')+'；'+link(OUT/'COMPONENT_LEDGER.json','300组件初审台账')+'。',
'- '+link(OUT/'ASSISTANT_TRUTH_RECORDS.json','助手真值建议')+'；'+link(OUT/'SOURCE_CATALOG.json','来源与失败记录')+'。',
'- '+link(OUT/'INDEPENDENT_DECISION_SEAL.json','独立判断封存')+'；'+link(OUT/'BENCHMARK_COMPARISON.json','benchmark比较')+'；'+link(OUT/'BENCHMARK_EXPOSURE_AUDIT.json','完整父答案偶然暴露及表述更正')+'。',
'- '+link(OUT/'FAMILY_AND_EXPOSURE_REGISTER.json','题族与暴露登记')+'；'+link(OUT/'STRUCTURAL_CORRECTIONS_PREBENCHMARK.json','研究阶段结构更正')+'；'+link(OUT/'POSTSEAL_METADATA_CORRECTIONS.json','封存后元数据更正')+'。',
'- '+link(OUT/'DELIVERY_VALIDATION.json','交付验证')+'；'+link(OUT/'ISOLATION_SESSION_VERIFICATION.json','本次preflight／gate绑定')+'；'+link(OUT/'TASK_STATUS.json','本批状态')+'。','']
report=OUT/'PROCESSING_REPORT.md'
with report.open('x',encoding='utf8',newline='\n') as f:f.write('\n'.join(lines))
print(json.dumps({'report':str(report),'preflight':str(fresh),'gate_verified':True,'historical_changed':len(v['checks']['historical_protected_changed'])}))
