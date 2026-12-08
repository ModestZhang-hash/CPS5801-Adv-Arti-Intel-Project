"""Adapt the N20 report to the retained Q16 external-limit failure and conservative cost."""
from pathlib import Path
HERE=Path(__file__).resolve().parent
prior=HERE.parent/'r002'
src=(prior/'build_checkpoint.py').read_text(encoding='utf-8').replace('natural_rgb_batch_03_20/r001-f2','natural_rgb_batch_03_20/r001-f3')
src=src.replace("failure=b.read(ex/'EXECUTION_FAILURE.json');assert b.similar_output_failure(failure,aa)","failure=b.read(ex/'EXECUTION_FAILURE.json');assert b.similar_output_failure(failure,aa) or b.retained_q016_failure(n,failure,b.read(b.OUT/'clusters'/f'q{n:03d}'/'CLUSTER_CROSSCHECK.json')['archive_sha256'])")
src=src.replace("assert summary['all_billing_confirmed'] and complete==state['N_execution_complete']",'''summary.update({'cost_definition':'Conservatively booked USD; includes one unverified Q16 HTTP403 charge at the frozen attempt upper bound.','confirmed_billed_all20_usd':str(sum(Decimal(a['charged_cost_usd']) for a in all_attempts if a['billing_status']=='CONFIRMED_BILLED')),'conservative_unverified_booked_usd':str(sum(Decimal(a['charged_cost_usd']) for a in all_attempts if a['billing_status']!='CONFIRMED_BILLED')),'unverified_attempt_count':sum(a['billing_status']!='CONFIRMED_BILLED' for a in all_attempts),'unsupported_agreement_completed_clusters':b.label_counts([{'false_consensus':x['unsupported_agreement']} for x in labels]),'majority_status_counts_completed':dict(Counter(r['majority'] for r in rows if r['execution_complete']))})
assert complete==state['N_execution_complete'] and summary['unverified_attempt_count']==1
''')
src=src.replace('这些题的输出校验在冻结的两次尝试内未通过，均已结算、核验并封包，没有替换或额外重试。','其中第16题为OpenRouter Key总额度导致的HTTP403失败，其余为冻结次数内输出校验未通过；均已记账、核验并封包，没有替换或额外重试。')
src=src.replace("第3–20题API费用为${batch_cost}；全部20题实验费用${experiment_cost}；包含此前其他调用的账本累计${summary['closing_cumulative_usd']}。失败输出也计费并计入统计。全部费用已确认，预留余额为0。", "第3–20题账本记账${batch_cost}；全部20题实验账本记账${experiment_cost}；包含此前其他调用的账本累计${summary['closing_cumulative_usd']}。其中全部20题已确认账单${summary['confirmed_billed_all20_usd']}，第16题HTTP403失败请求保守暂记${summary['conservative_unverified_booked_usd']}、实际账单未确认。预留余额为0。")
src=src.replace('r001-f2仅加入已授权的失败后推进，10项局部测试通过。首两题及第6题中断交付包完整保留。','r001-f2加入已授权的失败后推进；r001-f3在Key额度恢复后从第17题继续，11项局部测试通过。按用户要求未加入额外Key额度查询。首两题、第6题及第16题中断交付包完整保留。')
src=src.replace("'逐题API费用（包含失败题）'","'逐题账本金额（含一笔保守暂记费用）'")
src=src.replace("'all_costs_match_ledger':True","'all_booked_costs_match_ledger':True,'one_provider_bill_unverified':True")
src=src.replace("(REPORT/'README_START_HERE.md').write_text(body,encoding='utf-8')", """body+=f"\\nUnsupported-agreement标签：完成题中阳性{summary['unsupported_agreement_completed_clusters']['positive']}、阴性{summary['unsupported_agreement_completed_clusters']['negative']}、未决{summary['unsupported_agreement_completed_clusters']['unresolved']}。该标签与false-consensus不同，不能作为人工正确性的替代。\\n"
(REPORT/'README_START_HERE.md').write_text(body,encoding='utf-8')""")
(HERE/'build_checkpoint.py').write_text(src,encoding='utf-8')
src=(prior/'seal_checkpoint.py').read_text(encoding='utf-8').replace('natural_rgb_batch_03_20/r001-f2','natural_rgb_batch_03_20/r001-f3').replace('network_worker_r001f2','network_worker_r001f3')
src=src.replace("['r001','r001-f1','r001-f2']","['r001','r001-f1','r001-f2','r001-f3']")
src=src.replace("(stage/'prior_return').mkdir();shutil.copyfile(prior,stage/'prior_return'/prior.name)","""(stage/'prior_return').mkdir();shutil.copyfile(prior,stage/'prior_return'/prior.name)
prior16=out/'Natural_Only_RGB_Batch_03_20_External_Key_Limit_Q016_Return_To_Chat.zip'
shutil.copyfile(prior16,stage/'prior_return'/prior16.name)""")
src=src.replace("'all_costs_settled':True","'all_attempts_booked':True,'all_provider_billing_confirmed':False,'unverified_attempt_count':summary['unverified_attempt_count']")
(HERE/'seal_checkpoint.py').write_text(src,encoding='utf-8')
print('Final report scripts prepared; preserve Q16 conservative cost and both prior return packages.')
