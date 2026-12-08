"""Derive an honest N16 external-hard-stop report, keeping N20 tooling unexecuted."""
from pathlib import Path
here=Path(__file__).resolve().parent
dest=here.parent/'r003';dest.mkdir(exist_ok=False)
src=(here/'build_checkpoint.py').read_text(encoding='utf-8')
start=src.index("state=b.read(");end=src.index("b.protect_check();REPORT.mkdir",start)
src=src[:start]+"assert b.read(b.BATCH/'BATCH_INTERRUPTION_R001F2.json')\nassert not (b.BATCH/'clusters/q017').exists()\n"+src[end:]
src=src.replace("'checkpoint20_report'","'external_limit_report_q016'").replace('range(3,21)','range(3,17)')
src=src.replace("failure=b.read(ex/'EXECUTION_FAILURE.json');assert b.similar_output_failure(failure,aa)","failure=b.read(ex/'EXECUTION_FAILURE.json');assert b.similar_output_failure(failure,aa) or (n==16 and failure['detail']=='non_retryable_provider_error')")
src=src.replace("if n>=3:b.terminal_verified(n)","if 3<=n<16:b.terminal_verified(n)\n    if n==16:assert b.read(b.OUT/'clusters/q016/CLUSTER_CROSSCHECK.json')['passed']")
src=src.replace('==60 and len({r[\'question_id\'] for r in rows})==20','==48 and len({r[\'question_id\'] for r in rows})==16')
start=src.index("summary={'status':");end=src.index("save('SUMMARY.json'",start)
src=src[:start]+'''summary={'status':'EXTERNAL_API_KEY_TOTAL_LIMIT_BLOCK_AT_Q016','timestamp_utc':b.now(),'authorized_target':20,'N_locked':16,'N_started':16,'N_execution_complete':complete,'N_execution_failed':16-complete,'failed_ordinals':[f['ordinal'] for f in failures],'questions_17_20_not_started':4,'N20_checkpoint_reached':False,'batch_progression_and_sealing_pass':False,'false_consensus_completed_clusters':fc,'failed_cluster_FC_unavailable':16-complete,'manual_pending_complete_clusters':len(queue),'manual_seconds':None,'IAA':None,'support_labels_valid_outputs':dict(Counter(x['label'] for x in support_runs)),'support_outputs_from_failed_clusters':sum(not x['cluster_complete'] for x in support_runs),'valid_generator_runs':sum(r['valid_generator_runs'] for r in rows),'provider_attempts_all16':len(all_attempts),'provider_attempts_batch':len(settled),'retry_attempts_all16':sum(r['retry_attempts']>0 for r in rows),'retry_attempt_count':sum(r['retry_attempts'] for r in rows),'cost_batch_booked_usd':str(batch_cost),'cost_all16_experimental_booked_usd':str(experiment_cost),'closing_cumulative_booked_usd':b.read(b.root(16)/'COST_RECONCILIATION.json')['closing_cumulative_usd'],'confirmed_billed_all16_usd':str(sum(Decimal(a['charged_cost_usd']) for a in all_attempts if a['billing_status']=='CONFIRMED_BILLED')),'conservative_unverified_booked_usd':str(sum(Decimal(a['charged_cost_usd']) for a in all_attempts if a['billing_status']!='CONFIRMED_BILLED')),'unverified_attempt_count':sum(a['billing_status']!='CONFIRMED_BILLED' for a in all_attempts),'all_billing_confirmed':False,'outstanding_reservations_usd':'0','feature_stats_completed_clusters':{k:numeric_stats(k+'_overlap') for k in ['passage','document','source']},'codex_quota_caused_block':False,'external_key_limit_caused_block':True,'prepilot_inference':'EXPLORATORY_ONLY','manual_labels_inferred_from_chat_pass':False}
assert complete==12 and len(failures)==4 and summary['unverified_attempt_count']==1
''' +src[end:]
start=src.index("save('CHECKPOINT_DECISION.json'");end=src.index("(REPORT/'README_START_HERE.md')",start)
src=src[:start]+'''external=b.read(b.root(16)/'transport_bridge/results/generator_run_2_attempt_1.json')
assert external['error']['http_status']==403
assert 'Key limit exceeded (total limit)' in external['error']['sanitized_error_body']['error']['message']
save('EXTERNAL_BLOCK.json',{'http_status':403,'reason':'Key limit exceeded (total limit)','response_source':str(b.root(16)/'transport_bridge/results/generator_run_2_attempt_1.json'),'response_sha256':b.digest(b.root(16)/'transport_bridge/results/generator_run_2_attempt_1.json'),'external_action_needed':'Restore available total spending allowance for the authorized OpenRouter API key.','next_unselected_ordinal':17,'completed_or_failed_clusters_will_not_be_replayed':True,'interquestion_execution_authorization_remains_active':True,'key_limit_automatically_modified':False})
save('VALIDATION.json',{'passed':True,'scope':'honest partial report at external hard limit, not N20 completion','N_locked':16,'complete':complete,'failed':16-complete,'unique_packages':48,'booked_costs_match_ledger':True,'one_provider_bill_unverified':True,'nulls_not_negatives':True,'protected_sources_unchanged':True,'q017_not_selected':True})
title='Natural-only RGB：第16题外部Key限额阻断与汇总'
body=f\'''# {title}

已处理16道独立题：{complete}题执行完成，{16-complete}题失败并保留封包。第17–20题尚未选择；本任务尚未达到授权的20题终点。

第6、7、9题为两次输出校验失败；第16题先完成一个generator，随后OpenRouter返回403 “Key limit exceeded (total limit)”。这属于API Key总消费上限阻断，与Codex额度无关。按用户授权，同类输出失败后已经自动继续；外部硬限额不能靠继续发请求解决。未修改Key限额、替换Key或重复失败题。

完成题false-consensus：阳性{fc['positive']}、阴性{fc['negative']}、未决{fc['unresolved']}；另外4道失败题标签不可用。人工待判定{len(queue)}题。未决和缺失均不能记作阴性，尚不能报告总体发生率。人工耗时及IAA未测量。

第3–16题账本记入${batch_cost}；全部16題实验账本记入${experiment_cost}。其中已确认账单${summary['confirmed_billed_all16_usd']}，403失败请求保守暂记${summary['conservative_unverified_booked_usd']}，实际账单未确认。含此前其他调用的账本累计${summary['closing_cumulative_booked_usd']}。预留余额为0，不能把保守暂记金额称为全部实际消费。

每题均独立使用101/202/303检索，共48个独立package。失败簇中已经产生的有效输出保留在支持/调用统计中，最终科学标签仅从完成簇读取。逐题费用、标签与失败记录见配套CSV/JSON。

第7–20题自动推进授权继续有效。下一步是恢复当前OpenRouter Key的可用总额度，再从第17题继续；第16题保持失败，不替换、不重跑。达到20道已锁定题后再进行checkpoint；当前不是N20 checkpoint，也不是批次PASS。

冻结的prompt、parser、模型路由、selector和重试上限未改变。r001-f2仅按明确授权处理失败后推进。原始首两题、r001/r001-f1实现、第6题中断包及所有后续封包均保留。数据只作为探索性pre-pilot证据。
\'''
''' +src[end:]
src=src.replace("'20道已锁定题的封包与账本汇总'","'16道已锁定题的封包与账本汇总'").replace("'20题状态与费用'","'16题状态与账本记账'").replace("'逐题API费用（包含失败题）'","'逐题账本记账（含保守暂记金额）'")
(dest/'build_external_block.py').write_text(src,encoding='utf-8')

src=(here/'seal_checkpoint.py').read_text(encoding='utf-8')
src=src.replace("'checkpoint20_report'","'external_limit_report_q016'").replace("assert summary['N_locked']==20 and summary['batch_progression_and_sealing_pass']","assert summary['N_locked']==16 and not summary['N20_checkpoint_reached']")
src=src.replace("clusters/q021","clusters/q017").replace("'checkpoint20_return_payload'","'external_limit_return_payload_q016'").replace('range(1,21)','range(1,17)')
src=src.replace('Natural_Only_RGB_Batch_03_20_N20_Checkpoint_Return_To_Chat.zip','Natural_Only_RGB_Batch_03_20_External_Key_Limit_Q016_Return_To_Chat.zip')
src=src.replace('authorized progression to N_locked=20, settlement, archive integrity, honest complete/failed/pending reporting','external limit at N_locked=16; integrity and conservative bookkeeping verified; authorized N20 target not yet reached')
src=src.replace("'nested_cluster_archives_verified':20","'nested_cluster_archives_verified':16").replace("'N_locked':20","'N_locked':16").replace("'all_costs_settled':True","'all_attempts_booked':True,'all_provider_billing_confirmed':False")
src=src.replace("'all_20_clusters_execution_success':summary['all_20_clusters_execution_success'],'checkpoint_decision':'PAUSE_FOR_PROTOCOL_REVIEW'","'batch_target_complete':False,'question_17_selected':False,'next_action':'Restore external API key allowance, then continue at q017 under existing authority'")
src=src.replace("'N20_RETURN_VERIFICATION.json'","'EXTERNAL_LIMIT_Q016_RETURN_VERIFICATION.json'")
(dest/'seal_external_block.py').write_text(src,encoding='utf-8')
print('Created dedicated external-limit report scripts; N20 report remains unexecuted.')
