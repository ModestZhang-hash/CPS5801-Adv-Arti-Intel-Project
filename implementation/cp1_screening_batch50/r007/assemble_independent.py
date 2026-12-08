"""Bind independent propositions, structural exclusions and recoverable checkpoints.
No benchmark read, sampling, dispatch or mutation of historical human material.
"""
import json,hashlib,re,sys
from pathlib import Path
from datetime import datetime,timezone
from collections import Counter
from independent_definitions import FACTS,AMBIG,SPECIAL_EXCLUDED,PENDING,SUPPORT
ROOT=Path(__file__).resolve().parents[3]
BASE=ROOT/'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50'
OUT=BASE/'next150_20261008_r001'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def now():return datetime.now(timezone.utc).isoformat()
def read(p):return json.loads(p.read_text(encoding='utf8'))
def save(n,d):
 with (OUT/n).open('x',encoding='utf8',newline='\n') as f:json.dump(d,f,ensure_ascii=False,indent=2);f.write('\n')
class UF:
 def __init__(self):self.p={}
 def find(self,x):
  self.p.setdefault(x,x)
  if self.p[x]!=x:self.p[x]=self.find(self.p[x])
  return self.p[x]
 def join(self,a,b):
  a,b=self.find(a),self.find(b)
  if a!=b:
   if a.encode('utf8')>b.encode('utf8'):a,b=b,a
   self.p[b]=a
def main():
 parents=read(OUT/'PARENT_PROJECTION.json');components=read(OUT/'COMPONENTS_PRELOOKUP.json')['components'];byrank={p['processing_rank']:p for p in parents};byuid={c['unit_id']:c for c in components}
 g=read(OUT/'STRUCTURAL_GROUPING_PRELOOKUP.json');old=read(BASE/'closeout_20261008_r001/FAMILY_AND_EXPOSURE_AUDIT.json');prior=read(BASE/'exclusion_register.json')
 family=UF();equiv=UF();edges=[]
 def link(a,b,kind,reason):
  family.join(a,b);edges.append({'left':a,'right':b,'type':kind,'basis':reason})
  if kind=='EQUIVALENT_FACT':equiv.join(a,b)
 def uid(r,k=1):return byrank[r]['component_ids'][k-1]
 for c in components:family.find(c['unit_id']);equiv.find(c['unit_id'])
 for e in old['confirmed_edges']:link(e['left'],e['right'],e['type'],e['basis'])
 for p in parents:
  for b in p['component_ids'][1:]:link(p['component_ids'][0],b,'SAME_SOURCE_PARENT','同一原始记录的全部明示组件，包括被排除的组件。')
 for event,ranks in g['events'].items():
  members=[uid(r) for r in ranks]+g['prior_anchors'].get(event,[])
  for b in members[1:]:link(members[0],b,'SAME_DECISIVE_EVENT',event+'；事件版次／父记录跨事件传递，不按答案相似合并。')
 for r,sid in g['direct_prior'].items():link(uid(int(r)),sid+'#c001','EQUIVALENT_FACT','原始ID即此前已执行pilot记录。')
 for r,k,rr,kk in [(63,1,87,1),(103,1,82,1),(120,1,82,2),(112,2,137,1),(145,1,177,1),(175,1,157,1),(185,1,92,1),(189,1,117,2),(194,1,67,1),(199,1,152,1),(200,1,162,1),(55,1,72,1),(169,1,72,2),(113,1,127,2),(182,1,127,2),(184,1,182,2),(197,1,182,2),(134,1,52,2),(100,1,180,1),(170,1,147,1)]:
  link(uid(r,k),uid(rr,kk),'EQUIVALENT_FACT','同一明确事实／同一版次，按UTF-8最小组件ID保留canonical；未使用benchmark。')
 for r,other in [(140,'rgb:en_int:16#c001'),(193,'rgb:en_int:77#c001'),(107,'rgb:en_refine:25#c001')]:link(uid(r),other,'EQUIVALENT_FACT','前50条已登记的等价事实；保留旧记录关闭状态并复用provenance。')
 link(uid(76),'rgb:en_fact:8#c001','SAME_DECISIVE_EVENT','US Open2021同一赛事版次；男／女冠军不是同一答案，但同属该赛事family。')
 # Apply one conservative episode boundary to the federal 2022 midterms,
 # before any benchmark or new state-election truth lookup.
 for r in [89,122]:link(uid(r),uid(147),'SAME_DECISIVE_EVENT','2022美国联邦国会中期选举版次；州参议员竞选与国会席位控制均连接到该选举episode，避免复用已执行国会2022 family。')
 prior_nodes=[x['source_id']+'#c001' for x in prior['prior_executed']]+[s+'#c001' for s in prior['reserved_ids']]
 for s in prior_nodes:family.find(s)
 overlapping={family.find(s) for s in prior_nodes}
 facts={}
 for line in FACTS.strip().splitlines():
  if not line.strip():continue
  rk,ans,scope,keys,loc=line.split('|');r,k=map(int,rk.split('.'));facts[(r,k)]={'independent_answer':ans,'scope':scope,'source_keys':keys.split(','),'examined_locator':loc,'answer_type':'DATE_OR_DATE_WINDOW' if re.match(r'^\d{4}-\d{2}-\d{2}',ans) else ('SET' if ';' in ans else 'ENTITY_OR_MEASURE'),'required_proposition':ans+'；'+scope,'aliases_and_precision':scope,'independent_verifier':'Codex trusted unblinded research controller','independent_verified_utc':now(),'benchmark_not_read_when_written':True}
 # Public source access metadata, including failed attempts. Only entries named
 # by a truth record are treated as supporting that proposition.
 catalog={p.stem.removesuffix('.access'):read(p) for p in (OUT/'http').glob('*.access.json')}
 for key,url,trace in [('WEB_NEAL','https://www.legacy.com/us/obituaries/nytimes/name/neal-lemlein-obituary?id=36161715','evidence_web/19.json'),('WEB_MONARCH','https://traceadkins.com/blogs/news/multi-platinum-country-music-star-trace-adkins-joins-cast-in-leading-role-on-fox-entertainment-s-highly-anticipated-midseason-drama-series-monarch','evidence_web/57.json')]:
  catalog[key]={'key':key,'url':url,'access_utc':read(OUT/trace)['captured_utc'],'web_trace':trace,'web_trace_sha256':sha(OUT/trace),'snapshot_limitation':'网页工具实际读取正文的文本记录；独立HTTP失败不隐瞒。不是原始HTML哈希、像素快照、T0网页快照或人工查阅证明。','human_access':False}
 previous=read(BASE/'assistant_pending_followup_20261004_r001/FOLLOWUP_RESULTS.json')['examined_primary_evidence']['diggins_medals_pdf']
 oldpdf=BASE/'assistant_pending_followup_20261004_r001'/previous['snapshot_path'];assert sha(oldpdf)==previous['snapshot_sha256']
 catalog['DIGGINS_REUSED']={**previous,'key':'DIGGINS_REUSED','url':previous['requested_url'],'reused_snapshot_path':str(oldpdf.relative_to(ROOT)),'assistant_reexamined_this_session':True,'human_access':False,'snapshot_limitation':'仅复用旧公开PDF并重新读取page1；不复制旧人工审核身份／结论到新组件。'}
 # Supplement prize recipient declaration with later confirmation.
 facts[(158,1)]['source_keys'].append('MARKTWAIN_LATER')
 facts[(158,1)]['examined_locator']+='；PBS2025-11-07人物表彰公告明确recipient of the2023 Mark Twain Prize。'
 revisions=[{'rank':144,'change':'U to H; remove unnecessary as-of suffix from title wording','reason':'已完成作品的固定名称属于H；按所请求事实类型修正，未读取benchmark／Agent输出或按配额调节。'},{'ranks':[89,122],'change':'Join federal midterm2022 episode before state-specific truth screening','reason':'州竞选与已执行国会控制问题涉及同一联邦选举版次；保守保留依赖关系。'},{'rank':114,'change':'U to H','reason':'原题asked acquired为完成的历史交易，依据题目事实类型；不改问T0当前所有者。'}]
 ledger=[];uncovered=[]
 for c in components:
  r,k=c['rank'],c['ordinal'];u=c['unit_id'];f=family.find(u);canonical=equiv.find(u);key=(r,k)
  row={**c,'canonical_component_id':canonical,'family_id':f,'development_exposed':True,'family_grouping_complete_for_registered_material':True,'full_500_frame_frozen':False,'human_primary_examination':None,'formal_status':'PENDING_SCREEN','human_decision':None,'human_note':None,'human_screener':None,'human_review_date':None,'assistant_completed_utc':now()}
  if r==144:row.update(stratum='H',proposed_wording='What is the name of the sequel to The Legend of Zelda: Breath of the Wild?')
  if r==114:row['stratum']='H'
  if f in overlapping:
   status='PRIOR_FAMILY_OVERLAP';reason='同family连接到已执行或已保留pilot；经父记录／事件／等价事实传递后整family排除，不能靠拆分换题。';keys=[]
  elif canonical!=u:
   status='DUPLICATE_ALIAS';reason='与canonical '+canonical+'请求同一事实，仅保留来源别名，不增加候选名额。';keys=[]
  elif r in AMBIG or key in SPECIAL_EXCLUDED:
   status='AMBIGUOUS_SCOPE';reason=SPECIAL_EXCLUDED.get(key,AMBIG.get(r));keys=SUPPORT.get(r,[])
  elif key in facts:
   status='FACT_VERIFIED';reason='已完成助手独立来源核验；待真实人工查阅来源和确认采纳。';keys=facts[key]['source_keys'];row['truth_record']={**facts[key],'confirmed_wording':row['proposed_wording'],'confirmed_wording_sha256':hashlib.sha256(row['proposed_wording'].encode()).hexdigest()}
  elif key in PENDING:
   keys_text,reason=PENDING[key];keys=keys_text.split(',');status='SOURCE_UNRESOLVED'
  else:
   uncovered.append((key,u));status='UNHANDLED';reason='Uncovered';keys=[]
  row.update(assistant_disposition=status,assistant_explanation=reason,evidence_keys=keys,assistant_recommendation='待人工审核' if status=='FACT_VERIFIED' else ('建议待核实；现有证据不足以采纳' if status=='SOURCE_UNRESOLVED' else '建议不采纳'),assistant_processing_complete=True)
  if status in ['PRIOR_FAMILY_OVERLAP','DUPLICATE_ALIAS','AMBIGUOUS_SCOPE']:row['formal_status']='EXCLUDED_PRE_RUN'
  # Partial sources never turn into an independent answer by automated flag.
  row['verified_primary_evidence']=[]
  for sk in keys:
   assert sk in catalog,(key,sk)
   meta=catalog[sk]
   if status=='FACT_VERIFIED':
    assert meta.get('extracted_text_path') or meta.get('snapshot_path') or meta.get('web_trace') or meta.get('reused_snapshot_path') or (sk=='WIMBLEDON2019' and meta.get('matches')),(key,sk,'No supporting body')
    row['verified_primary_evidence'].append({**meta,'truth_examined_by_assistant':True,'examined_locator':facts[key]['examined_locator'],'human_examination':False,'access_time_is_not_effective_time':True})
  ledger.append(row)
 assert not uncovered,uncovered
 # Write sealed independent evidence before raw benchmark access.
 save('SOURCE_CATALOG.json',catalog);save('FAMILY_AND_EXPOSURE_REGISTER.json',{'created_utc':now(),'edges':edges,'components':[{k:r[k] for k in ['unit_id','canonical_component_id','family_id','development_exposed','assistant_disposition']} for r in ledger],'prior_family_ids':sorted(overlapping),'full_500_frame_frozen':False,'event_boundary_notes':'明确版次事件及多问题父记录传递；所有本次及相联family均为development-exposed。不同世界杯比赛episode不自动合并；并非宣称抽样独立。','other_300_truth_screened':False})
 save('REGISTRY_REVISION.json',{'created_utc':now(),'before_benchmark_read':True,'changes':revisions,'sealed_prelookup_retained':True})
 for stage in [1,2,3]:
  subset=[r for r in ledger if (r['rank']-51)//50+1==stage]
  checkpoint={'created_utc':now(),'stage':stage,'processing_ranks':[51+50*(stage-1),100+50*(stage-1)],'parents':50,'components':len(subset),'assistant_disposition_counts':dict(Counter(r['assistant_disposition'] for r in subset)),'independent_benchmark_read':False,'human_review_complete':False,'records':subset}
  save(f'CHECKPOINT_{stage:02d}_INDEPENDENT.json',checkpoint)
 save('INDEPENDENT_COMPONENT_LEDGER.json',{'created_utc':now(),'all_150_assistant_processing_complete':True,'before_benchmark_read':True,'components':ledger})
 print(json.dumps({'components':len(ledger),'dispositions':dict(Counter(r['assistant_disposition'] for r in ledger)),'checkpoint_files':3},ensure_ascii=False))
if __name__=='__main__':main()
