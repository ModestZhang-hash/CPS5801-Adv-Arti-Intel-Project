"""One-time namespace/scope adaptation, retaining frozen computational functions."""
from pathlib import Path
H=Path(__file__).resolve().parent
p=H/'batch.py';s=p.read_text(encoding='utf-8')
s=s.replace('natural_rgb_batch_03_20/r001','natural_rgb_batch_21_30/r001')
s=s.replace("FIRST=PROJECT/", "PRIOR_BATCH=PROJECT/'execution/natural_rgb_batch_03_20/r001'\nPRIOR_OUT=PROJECT/'output/natural_rgb_batch_03_20/r001'\nFIRST=PROJECT/",1)
s=s.replace('3<=n<=20','21<=n<=30').replace('batch 3–20','batch 21–30')
s=s.replace("ex=root(n);proof=read(OUT/'clusters'/f'q{n:03d}'/'CLUSTER_CROSSCHECK.json');status=read(ex/'EXECUTION_STATUS.json')", "ex=root(n) if n>=21 else PRIOR_BATCH/'clusters'/f'q{n:03d}';out=OUT if n>=21 else PRIOR_OUT\n    proof=read(out/'clusters'/f'q{n:03d}'/'CLUSTER_CROSSCHECK.json');status=read(ex/'EXECUTION_STATUS.json')")
s=s.replace("archive=OUT/'clusters'", "archive=out/'clusters'")
s=s.replace('SOURCE_BINDING_R001F3.json','SOURCE_BINDING.json').replace('TEST_RESULTS_R001F3.json','TEST_RESULTS.json')
start=s.index('def initialize_batch():');end=s.index('def previous_roots',start)
s=s[:start]+"def initialize_batch():\n    from initialize import main\n    main()\n\n"+s[end:]
s=s.replace("def previous_roots(n):return [FIRST/'r003',SECOND]+[root(i) for i in range(3,n)]", "def previous_roots(n):return [FIRST/'r003',SECOND]+[PRIOR_BATCH/'clusters'/f'q{i:03d}' for i in range(3,21)]+[root(i) for i in range(21,n)]")
s=s.replace("'ordinal_ceiling':20","'ordinal_ceiling':30")
s=s.replace("    store.write_json('CONTINUATION_AUTHORIZATION_R001F2.json',read(BATCH/'CONTINUATION_AUTHORIZATION_R001F2.json'))\n",'')
s=s.replace("    store.write_json('CONTINUATION_AUTHORIZATION_R001F3.json',read(BATCH/'CONTINUATION_AUTHORIZATION_R001F3.json'))\n",'')
start=s.index('    protect_check();terminal_verified(16)',s.index('def execute_batch'))
end=s.index('    try:',start)
s=s[:start]+"    protect_check();terminal_verified(20)\n    store.write_json('BATCH_RUN_STARTED.json',{'timestamp_utc':now(),'range':[21,30],'external_key_checks_omitted_per_owner':True})\n"+s[end:]
s=s.replace('range(17,21)','range(21,31)').replace('previous_roots(20)+[root(20)]','previous_roots(30)+[root(30)]')
s=s.replace("        states=[read", "            if n==25:store.write_json('N25_PROGRESS_RECORD.json',{'N_locked':25,'decision':'CONTINUE_TO_FIXED_30_UNDER_OWNER_AMENDMENT','timestamp_utc':now()})\n        states=[read")
s=s.replace("'execution_complete':complete==20,'N_locked':20,'N_started':20", "'execution_complete':complete==30,'N_locked':30,'N_started':30")
s=s.replace("'N_execution_failed':20-complete,'new_clusters':18,'total_clusters':20,'question_21_selected':False", "'N_execution_failed':30-complete,'new_clusters':10,'total_clusters':30,'question_31_selected':False")
s=s.replace("'N20_checkpoint_reached':True,'decision':'PAUSE_FOR_PROTOCOL_REVIEW'", "'N30_hard_ceiling_reached':True,'decision':'MANDATORY_STOP_AT_30_REVIEW_REQUIRED'")
s=s.replace('BATCH_INTERRUPTION_R001F3.json','BATCH_INTERRUPTION.json').replace('NETWORK_STOP_R001F3.json','NETWORK_STOP.json')
p.write_text(s,encoding='utf-8')
p=H/'runner.py';s=p.read_text(encoding='utf-8').replace('natural_rgb_batch_03_20/r001','natural_rgb_batch_21_30/r001').replace("'NRGB_CLUSTER_ORDINAL', '3'","'NRGB_CLUSTER_ORDINAL', '21'").replace('question_21_executed','question_31_executed').replace('batch_03_20','batch_21_30').replace('Batch 3–20','Batch 21–30').replace('N=20','N=30');p.write_text(s,encoding='utf-8')
p=H/'audit.py';s=p.read_text(encoding='utf-8').replace('question_21_executed','question_31_executed');p.write_text(s,encoding='utf-8')
p=H/'network_worker.py';s=p.read_text(encoding='utf-8').replace('q003–q020','q021–q030').replace('network_worker_r001f3','network_worker').replace("auth['ordinal_min']!=3 or auth['ordinal_max']!=20 or auth['batch_attempt_limit']!=324", "auth['ordinal_min']!=21 or auth['ordinal_max']!=30 or auth['batch_attempt_limit']!=180").replace('324','180').replace('range(3,21)','range(21,31)').replace('range(17,21)','range(21,31)').replace('NETWORK_STOP_R001F3.json','NETWORK_STOP.json');p.write_text(s,encoding='utf-8')
