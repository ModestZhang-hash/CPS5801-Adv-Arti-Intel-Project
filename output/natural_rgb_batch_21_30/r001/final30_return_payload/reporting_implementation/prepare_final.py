from pathlib import Path
H=Path(__file__).resolve().parent;prior=H.parent/'r007'
s=(prior/'build_final.py').read_text(encoding='utf-8').replace('natural_rgb_batch_21_30/r001-f1','natural_rgb_batch_21_30/r001-f2')
s=s.replace("summary['unverified_attempt_count']==2","summary['unverified_attempt_count']==3").replace("'unverified_provider_bills':2","'unverified_provider_bills':3")
s=s.replace('includes two unverified charges: Q16 HTTP403 and Q27 HTTP402','includes three unverified charges: Q16 HTTP403, Q27 HTTP402 and Q29 HTTP402')
s=s.replace('第27题为外部在途预算HTTP402错误','第27、29题为外部在途预算HTTP402错误').replace('第16题HTTP403和第27题HTTP402请求合计','第16题HTTP403及第27、29题HTTP402请求合计')
(H/'build_final.py').write_text(s,encoding='utf-8')
s=(prior/'seal_final.py').read_text(encoding='utf-8').replace('natural_rgb_batch_21_30/r001-f1','natural_rgb_batch_21_30/r001-f2').replace('network_worker_f1/STOPPED.json','network_worker_f2/STOPPED.json')
s=s.replace("shutil.copytree(b.HERE,stage/'implementation',ignore=shutil.ignore_patterns('__pycache__'))", "shutil.copytree(b.HERE,stage/'implementation',ignore=shutil.ignore_patterns('__pycache__'))\nshutil.copytree(b.HERE.parent/'r001-f1',stage/'prior_resume_implementation',ignore=shutil.ignore_patterns('__pycache__'))")
(H/'seal_final.py').write_text(s,encoding='utf-8')
print('Final reporting scripts prepared with Q16/Q27/Q29 unverified charges retained.')
