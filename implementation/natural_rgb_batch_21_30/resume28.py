from pathlib import Path
import subprocess,sys,ast
sys.dont_write_bytecode=True
base=Path(__file__).resolve().parent;old=base/'r001';new=base/'r001-f1';new.mkdir(exist_ok=False)
for name in ['batch.py','runner.py','audit.py','network_worker.py','SAMPLING_AND_BATCH_AUTHORIZATION.md']:(new/name).write_bytes((old/name).read_bytes())
p=new/'batch.py';s=p.read_text(encoding='utf-8')
s=s.replace("return n==16 and failure.get('detail')=='non_retryable_provider_error' and archive_sha=='04cd538f11c8c3b63faba20dea48d2573416a142b293712936f79783df89158b'", "return failure.get('detail')=='non_retryable_provider_error' and ((n==16 and archive_sha=='04cd538f11c8c3b63faba20dea48d2573416a142b293712936f79783df89158b') or (n==27 and archive_sha=='e912e390d29fc7449d9c7afbda3c0d7df36a2376afaae8167cfc9e5a32046cf2'))")
s=s.replace("BATCH/'SOURCE_BINDING.json'","BATCH/'SOURCE_BINDING_F1.json'").replace("BATCH/'TEST_RESULTS.json'","BATCH/'TEST_RESULTS_F1.json'")
s=s.replace('protect_check();terminal_verified(20)','protect_check();terminal_verified(27)').replace('BATCH_RUN_STARTED.json','BATCH_RUN_RESUMED_F1.json').replace("'range':[21,30]","'range':[28,30]").replace('for n in range(21,31):','for n in range(28,31):')
s=s.replace('BATCH_INTERRUPTION.json','BATCH_INTERRUPTION_F1.json').replace('NETWORK_STOP.json','NETWORK_STOP_F1.json')
p.write_text(s,encoding='utf-8')
p=new/'network_worker.py';s=p.read_text(encoding='utf-8').replace("BATCH/'network_worker'","BATCH/'network_worker_f1'").replace('NETWORK_STOP.json','NETWORK_STOP_F1.json').replace('    for n in range(21,31):','    for n in range(28,31):');p.write_text(s,encoding='utf-8')
(new/'RESUME_AUTHORIZATION.md').write_text('Owner explicitly authorizes continuation at question 28, prioritizing the final three questions, settlement and necessary packaging. Q27 remains the sealed 402 failure, no replay or replacement. Existing automatic schema-failure progression and stop-at-30 scope remain. No extra key queries. Prior scientific labels and unverified bills remain unchanged.\n',encoding='utf-8')
sys.path.insert(0,str(new));import batch as b
original=b.read(b.BATCH/'SOURCE_BINDING.json')
for x in original['files']:assert b.digest(Path(x['path']))==x['sha256'],x['path']
def funcs(p):return {n.name:ast.dump(n,include_attributes=False) for n in ast.parse(p.read_text(encoding='utf-8')).body if isinstance(n,ast.FunctionDef)}
assert funcs(old/'runner.py')==funcs(new/'runner.py')
assert b.retained_q016_failure(27,{'detail':'non_retryable_provider_error'},'e912e390d29fc7449d9c7afbda3c0d7df36a2376afaae8167cfc9e5a32046cf2')
assert not b.retained_q016_failure(28,{'detail':'non_retryable_provider_error'},'e912e390d29fc7449d9c7afbda3c0d7df36a2376afaae8167cfc9e5a32046cf2')
store=b.AppendOnlyStore(b.BATCH)
store.write_json('RESUME_AUTHORIZATION_F1.json',{'timestamp_utc':b.now(),'owner_instruction':'我现在正式明确续跑实验并优先完成这3题、结算和必要封包','ordinals':[28,29,30],'q027_replayed':False,'new_key_queries':False})
store.write_json('TEST_RESULTS_F1.json',{'passed':True,'scope':'all runner functions identical; exact retained-q027 exception positive and wrong-ordinal negative verified','implementation_sha256':{p.name:b.digest(p) for p in new.glob('*.py')}})
paths={Path(x['path']) for x in original['files']}|set(p for p in new.iterdir() if p.is_file())|{b.BATCH/'RESUME_AUTHORIZATION_F1.json'}
paths.update(p for p in b.OUT.rglob('*') if p.is_file())
store.write_json('SOURCE_BINDING_F1.json',{'files':[{'path':str(p),'sha256':b.digest(p),'bytes':p.stat().st_size} for p in sorted(paths)]})
b.protect_check();st,proof=b.terminal_verified(27)
store.append_jsonl('BATCH_PROGRESS.jsonl',{'ordinal':27,'question_id':st['question_id'],'status':st['terminal_status'],'cost':proof['charged_cost_usd'],'archive_sha256':proof['archive_sha256'],'timestamp_utc':b.now(),'retained_failure_no_replay':True})
print('Resume prepared; q27 preserved; unchanged runner verified; next q28.')
