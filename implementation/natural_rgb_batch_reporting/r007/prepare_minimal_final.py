from pathlib import Path
H=Path(__file__).resolve().parent;H.mkdir(exist_ok=True)
prior=H.parent/'r005'
s=(prior/'build_report30.py').read_text(encoding='utf-8').replace('natural_rgb_batch_21_30/r001','natural_rgb_batch_21_30/r001-f1')
s=s.replace("summary['unverified_attempt_count']==1","summary['unverified_attempt_count']==2")
s=s.replace('includes one unverified Q16 HTTP403 charge','includes two unverified charges: Q16 HTTP403 and Q27 HTTP402')
s=s.replace("'one_provider_bill_unverified':True","'unverified_provider_bills':2")
s=s.replace('第16题为已保留的外部Key总额度错误，其余失败为冻结次数内的输出校验失败','第16题为外部Key总额度错误，第27题为外部在途预算HTTP402错误，其余失败为冻结次数内的输出校验失败')
s=s.replace('第16题HTTP403请求仍保守暂记','第16题HTTP403和第27题HTTP402请求合计保守暂记')
s=s[:s.index('db=sqlite3.connect')]+"print(json.dumps(summary,ensure_ascii=True))\n"
(H/'build_final.py').write_text(s,encoding='utf-8')
s=(prior/'seal_report30.py').read_text(encoding='utf-8').replace('natural_rgb_batch_21_30/r001','natural_rgb_batch_21_30/r001-f1').replace('network_worker/STOPPED.json','network_worker_f1/STOPPED.json')
s=s.replace("prior=b.PRIOR_OUT/'Natural_Only_RGB_Batch_03_20_N20_Checkpoint_Return_To_Chat.zip'","prior=b.OUT/'Natural_Only_RGB_External_InFlight_Budget_Q027_Return_To_Chat.zip'")
(H/'seal_final.py').write_text(s,encoding='utf-8')
print('Minimal final summary and archive reuse prepared; both unverified bills retained.')
