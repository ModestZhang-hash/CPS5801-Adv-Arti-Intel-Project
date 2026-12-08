"""Reuse the audited N20 report for fixed-N30 aggregation with explicit amendments."""
import re
from pathlib import Path
H=Path(__file__).resolve().parent;prior=H.parent/'r004'
s=(prior/'build_checkpoint.py').read_text(encoding='utf-8')
s=s.replace('natural_rgb_batch_03_20/r001-f3','natural_rgb_batch_21_30/r001').replace('checkpoint20_report','final30_report').replace('clusters/q021','clusters/q031')
start=s.index("roots=[");end=s.index('\nrows=',start);s=s[:start]+"roots=b.previous_roots(30)+[b.root(30)]"+s[end:]
s=s.replace("b.read(b.OUT/'clusters'/f'q{n:03d}'/'CLUSTER_CROSSCHECK.json')", "b.read((b.OUT if n>=21 else b.PRIOR_OUT)/'clusters'/f'q{n:03d}'/'CLUSTER_CROSSCHECK.json')")
s=s.replace('==60 and','==90 and').replace('rows[2:]','rows[20:]')
s=s.replace('all20','all30').replace('all_20','all_30').replace('20_successful','30_successful').replace('N20_CHECKPOINT','N30_HARD_STOP').replace('question_21_selected','question_31_selected')
start=s.index("title=");end=s.index("db=sqlite3.connect",start)
prefix=s[:start];tail=s[end:]
prefix=re.sub(r'\b20\b','30',prefix)
# New-batch cost includes only ordinals 21–30, not all old experimental calls.
prefix=prefix.replace('rows[30:]','rows[20:]')
prefix=prefix.replace("'checkpoint_decision':'PAUSE_FOR_PROTOCOL_REVIEW'","'checkpoint_decision':'MANDATORY_STOP_AT_30_REVIEW_REQUIRED'").replace("'unique_packages':60","'unique_packages':90").replace("'no_question_21':True","'no_question_31':True")
prefix=prefix.replace("'decision':'PAUSE_FOR_PROTOCOL_REVIEW'","'decision':'MANDATORY_STOP_AT_30_REVIEW_REQUIRED'")
prefix=prefix.replace("['STOP_AT_20','EXTEND_TO_25','PAUSE_FOR_PROTOCOL_REVIEW']","['REVIEW_AND_CLOSE_PREPILOT','DESIGN_SEPARATE_NEXT_PHASE']")
prefix=prefix.replace("save('SUMMARY.json',summary);",'''def applicable_counts(field):
    rr=[r for r in rows if r['execution_complete']]
    return {'positive':sum(r[field] is True for r in rr),'negative':sum(r[field] is False for r in rr),'unresolved':sum(r[field] is None and r['majority']!='NO_MAJORITY' for r in rr),'not_applicable_no_majority':sum(r[field] is None and r['majority']=='NO_MAJORITY' for r in rr),'null_total':sum(r[field] is None for r in rr),'determinate_denominator':sum(r[field] is not None for r in rr),'total':len(rr)}
for row in rows:
    if row['execution_complete'] and row['majority']=='NO_MAJORITY' and row['false_consensus'] is None:row['fc_display']='NOT_APPLICABLE_NO_MAJORITY'
summary['false_consensus_completed_clusters']=applicable_counts('false_consensus')
summary['unsupported_agreement_completed_clusters']=applicable_counts('unsupported_agreement')
summary['new_batch_ordinals']=[21,30]
summary['new_batch_complete']=sum(r['execution_complete'] for r in rows[20:])
summary['new_batch_failed']=sum(not r['execution_complete'] for r in rows[20:])
summary['scope_amendment_at_N20']='Owner fixed final N_locked=30 and deferred review; N25 progress-only, prior N20 pause preserved.'
summary['null_interpretation']='Pending/unresolved, no-majority/not-applicable and execution-failure/unavailable are separate; frozen labels unchanged.'
fc=summary['false_consensus_completed_clusters'];ua=summary['unsupported_agreement_completed_clusters']
save('SUMMARY.json',summary);''')
body='''title='Natural-only RGB：30题最终执行汇总'
body=f\'''# {title}

已到达30道独立锁定题的硬上限：{complete}题执行完成，{30-complete}题失败并保留封包。本次追加21–30题，其中{summary['new_batch_complete']}题完成、{summary['new_batch_failed']}题失败。第31题未选择，实验调用已停止。

这表示授权批次推进和封包完成，不表示所有题执行成功或人工科学标注完成。失败序号：{summary['failed_ordinals']}。第16题为已保留的外部Key总额度错误，其余失败为冻结次数内的输出校验失败；没有替换题目或追加超限重试。全部30题各自使用101/202/303重新检索，共90份独立package。

False-consensus：完成题中阳性{fc['positive']}、阴性{fc['negative']}、未决{fc['unresolved']}、无多数答案不适用{fc['not_applicable_no_majority']}；失败题另有{30-complete}题标签不可用。人工待判定{len(queue)}题。未决、不适用和失败不能记作阴性，不能据此宣称总体0%发生率。

Unsupported-agreement：完成题中阳性{ua['positive']}、阴性{ua['negative']}、未决{ua['unresolved']}、无多数答案不适用{ua['not_applicable_no_majority']}。它与false-consensus不同，不能替代正确性判定。有效support输出统计含失败簇已经产生的有效输出，详见SUPPORT_RUNS.json。

本次21–30题账本记账${batch_cost}；全部30题实验账本记账${experiment_cost}。其中已确认账单${summary['confirmed_billed_all30_usd']}，第16题HTTP403请求仍保守暂记${summary['conservative_unverified_booked_usd']}、实际账单未确认。含此前其他调用的账本累计${summary['closing_cumulative_usd']}，未释放预留为0。

最终N=30是在看到前20题之后由负责人明确决定。该修订将25题节点改为进度记录，并将审查和部分人工判定延后至30题；原20题checkpoint暂停记录及交付包完整保留。不能将本阶段描述为从研究开始即预注册的固定N=30设计，也不能声称执行了原先的20/25题适应性审查规则。

本阶段仅提供探索性pre-pilot证据。失败率、评价器可靠性、特征变化、标注负担和成本需要一起审查。人工耗时与IAA尚未测量。第20题原equivalence评价出现完整答案句与姓名被判为DIFFERENT的现象，已作为审查事项保留，未静默修改。

沿用冻结selector、模型、r004路由、prompt、parser、标签算法和每逻辑调用最多2次attempt；未增加Key额度查询或compatibility smoke。新批次仅调整隔离命名空间、序号范围和累计统计。当前执行决定：MANDATORY_STOP_AT_30_REVIEW_REQUIRED。后续先完成统一审查和明确的人工判定；本授权不允许再扩大题数。
\'''
(REPORT/'README_START_HERE.md').write_text(body,encoding='utf-8')
'''
tail=tail.replace('20道','30道').replace('20题','30题')
(H/'build_report30.py').write_text(prefix+body+tail,encoding='utf-8')
s=(prior/'seal_checkpoint.py').read_text(encoding='utf-8').replace('natural_rgb_batch_03_20/r001-f3','natural_rgb_batch_21_30/r001').replace('network_worker_r001f3','network_worker').replace('checkpoint20_report','final30_report').replace('checkpoint20_return_payload','final30_return_payload').replace('clusters/q021','clusters/q031').replace('range(1,21)','range(1,31)')
s=s.replace("assert summary['N_locked']==20", "assert summary['N_locked']==30")
s=s.replace("else:archive=out/'clusters'/f'q{n:03d}'/f'Natural_Only_RGB_Cluster_{n:03d}_Return_To_Chat.zip';ex=b.root(n)","else:archive=(out if n>=21 else b.PRIOR_OUT)/'clusters'/f'q{n:03d}'/f'Natural_Only_RGB_Cluster_{n:03d}_Return_To_Chat.zip';ex=b.root(n) if n>=21 else b.PRIOR_BATCH/'clusters'/f'q{n:03d}'")
start=s.index("for rev in ['r001'");end=s.index("(stage/'CLUSTER_INDEX.json')",start)
s=s[:start]+'''shutil.copytree(b.HERE,stage/'implementation',ignore=shutil.ignore_patterns('__pycache__'))
shutil.copytree(HERE,stage/'reporting_implementation',ignore=shutil.ignore_patterns('__pycache__'))
shutil.copyfile(b.LEDGER,stage/'FINAL_BUDGET_LEDGER.jsonl')
prior=b.PRIOR_OUT/'Natural_Only_RGB_Batch_03_20_N20_Checkpoint_Return_To_Chat.zip'
(stage/'prior_return').mkdir();shutil.copyfile(prior,stage/'prior_return'/prior.name)
'''+s[end:]
s=s.replace('Natural_Only_RGB_Batch_03_20_N20_Checkpoint_Return_To_Chat.zip','Natural_Only_RGB_All_30_Final_Return_To_Chat.zip')
# Restore the prior-package source name after changing only the final output name.
s=s.replace("prior=b.PRIOR_OUT/'Natural_Only_RGB_All_30_Final_Return_To_Chat.zip'","prior=b.PRIOR_OUT/'Natural_Only_RGB_Batch_03_20_N20_Checkpoint_Return_To_Chat.zip'")
s=s.replace('N_locked=20','N_locked=30').replace("'nested_cluster_archives_verified':20","'nested_cluster_archives_verified':30").replace("'N_locked':20","'N_locked':30").replace('question_21_selected','question_31_selected').replace('all_20_clusters','all_30_clusters').replace('PAUSE_FOR_PROTOCOL_REVIEW','MANDATORY_STOP_AT_30_REVIEW_REQUIRED').replace('N20_RETURN_VERIFICATION.json','FINAL30_RETURN_VERIFICATION.json')
(H/'seal_report30.py').write_text(s,encoding='utf-8')
print('N30 report and archive adaptation ready; original N20 deliverable preserved.')
