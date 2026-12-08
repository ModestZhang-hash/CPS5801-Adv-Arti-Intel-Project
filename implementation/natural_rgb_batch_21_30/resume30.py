from pathlib import Path
import ast,sys
sys.dont_write_bytecode=True
base=Path(__file__).resolve().parent;old=base/'r001-f1';new=base/'r001-f2';new.mkdir(exist_ok=False)
for name in ['batch.py','runner.py','audit.py','network_worker.py','SAMPLING_AND_BATCH_AUTHORIZATION.md']:(new/name).write_bytes((old/name).read_bytes())
p=new/'batch.py';s=p.read_text(encoding='utf-8')
needle="(n==27 and archive_sha=='e912e390d29fc7449d9c7afbda3c0d7df36a2376afaae8167cfc9e5a32046cf2')"
assert needle in s
s=s.replace(needle,needle+" or (n==29 and archive_sha=='f0a89fe014f1a346b94616138f7c45d2ac4be715a4887dcec1e35a74030aac03')")
s=s.replace('SOURCE_BINDING_F1','SOURCE_BINDING_F2').replace('TEST_RESULTS_F1','TEST_RESULTS_F2').replace('BATCH_RUN_RESUMED_F1','BATCH_RUN_RESUMED_F2').replace('BATCH_INTERRUPTION_F1','BATCH_INTERRUPTION_F2').replace('NETWORK_STOP_F1','NETWORK_STOP_F2')
s=s.replace('protect_check();terminal_verified(27)','protect_check();terminal_verified(29)').replace("'range':[28,30]","'range':[30,30]").replace('for n in range(28,31):','for n in range(30,31):')
p.write_text(s,encoding='utf-8')
p=new/'network_worker.py';s=p.read_text(encoding='utf-8').replace('network_worker_f1','network_worker_f2').replace('NETWORK_STOP_F1','NETWORK_STOP_F2').replace('    for n in range(28,31):','    for n in range(30,31):');p.write_text(s,encoding='utf-8')
(new/'RESUME_AUTHORIZATION.md').write_text('Owner instructed continuation after Codex allowance restoration. Resume only q030. Q029 remains a sealed HTTP402 external-budget failure, never replayed. No additional key queries. All frozen experiment algorithms and accounting rules are unchanged. Stop after q030; no q031.\n',encoding='utf-8')
sys.path.insert(0,str(new));import batch as b
original=b.read(b.BATCH/'SOURCE_BINDING_F1.json')
for x in original['files']:assert b.digest(Path(x['path']))==x['sha256'],x['path']
def funcs(p):return {n.name:ast.dump(n,include_attributes=False) for n in ast.parse(p.read_text(encoding='utf-8')).body if isinstance(n,ast.FunctionDef)}
assert funcs(old/'runner.py')==funcs(new/'runner.py')
sha='f0a89fe014f1a346b94616138f7c45d2ac4be715a4887dcec1e35a74030aac03'
assert b.retained_q016_failure(29,{'detail':'non_retryable_provider_error'},sha)
assert not b.retained_q016_failure(30,{'detail':'non_retryable_provider_error'},sha)
assert not b.root(30).exists()
store=b.AppendOnlyStore(b.BATCH)
store.write_json('RESUME_AUTHORIZATION_F2.json',{'timestamp_utc':b.now(),'owner_instruction':'Codex额度已经恢复，可以继续执行当前任务','ordinal':30,'q029_replayed':False,'new_key_queries':False})
store.write_json('TEST_RESULTS_F2.json',{'passed':True,'scope':'all runner functions identical; exact retained-q029 exception positive/wrong ordinal negative','implementation_sha256':{p.name:b.digest(p) for p in new.glob('*.py')}})
paths={Path(x['path']) for x in original['files']}|set(p for p in new.iterdir() if p.is_file())|{b.BATCH/'RESUME_AUTHORIZATION_F2.json'}
paths.update(p for p in b.OUT.rglob('*') if p.is_file())
store.write_json('SOURCE_BINDING_F2.json',{'files':[{'path':str(p),'sha256':b.digest(p),'bytes':p.stat().st_size} for p in sorted(paths)]})
b.protect_check();st,proof=b.terminal_verified(29)
store.append_jsonl('BATCH_PROGRESS.jsonl',{'ordinal':29,'question_id':st['question_id'],'status':st['terminal_status'],'cost':proof['charged_cost_usd'],'archive_sha256':proof['archive_sha256'],'timestamp_utc':b.now(),'retained_failure_no_replay':True})
print('Resume q030 prepared; prior evidence unchanged; frozen runner functions identical.')
