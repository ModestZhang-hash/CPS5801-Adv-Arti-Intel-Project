"""Read only raw answer after independent records/checkpoints were sealed."""
import json,hashlib,re,unicodedata
from pathlib import Path
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50/next150_20261008_r001'
RAW=ROOT/'CP0-04B_Local_Execution/CP0-04B_Codex_Handoff_Package/execution/raw/rgb'
def sha(b):return hashlib.sha256(b).hexdigest()
def norm(s):return re.sub(r'[^\w\s]','',unicodedata.normalize('NFKD',str(s)).casefold()).strip()
def flat(x):
 if isinstance(x,list):return [s for y in x for s in flat(y)]
 return [str(x)]
def date(s):
 s=str(s).replace(',','').replace('.','');s=re.sub(r'(\d)(st|nd|rd|th)',r'\1',s);s=' '.join(s.split())
 for fmt in ['%Y-%m-%d','%B %d %Y','%b %d %Y','%d %B %Y','%d %b %Y','%m/%d/%Y','%Y/%m/%d']:
  try:return datetime.strptime(s,fmt).date().isoformat()
  except ValueError:pass
 return None
def matches(a,b):
 # Only independently fixed whole propositions/aliases; never substring-snip a set.
 aa,bb=norm(a),norm(b)
 if aa==bb:return True
 if date(a) and date(a)==date(b):return True
 aliases={'kentucky':['kentucky wildcats','university of kentucky'],'lsu':['louisiana state university','lsu tigers'],'spain':['spanish national team'],'london':['london england','london united kingdom'],'athens':['athens greece'],'singapore':['singapore resorts world convention centre'],'joseph r biden jr':['joe biden','biden','joseph biden'],'the metropolitan museum of art new york city':['the metropolitan museum of art','metropolitan museum of art','new york city'],'facebook inc':['facebook','meta platforms inc'],'el on musk':[]}
 return bb in aliases.get(aa,[])
def main():
 ledger_path=OUT/'INDEPENDENT_COMPONENT_LEDGER.json';data=json.loads(ledger_path.read_text(encoding='utf8'));parents=json.loads((OUT/'PARENT_PROJECTION.json').read_text(encoding='utf8'));byrank={p['processing_rank']:p for p in parents};rows=data['components'];fix_time=data['created_utc']
 loaded={};preserved={};out=[]
 for row in rows:
  r=row['rank'];p=byrank[r]
  if row['assistant_disposition']!='FACT_VERIFIED':continue
  fn=p['source_file']
  if fn not in loaded:
   b=(RAW/fn).read_bytes();assert sha(b)==p['raw_file_sha256'];loaded[fn]=b.splitlines(keepends=True)
  line=loaded[fn][p['raw_position']-1];assert sha(line)==p['raw_line_sha256_including_delimiter']
  raw=json.loads(line);assert str(raw['id'])==str(p['raw_id']) and raw['query']==p['original_query']
  answer=raw['answer']  # No positive/negative/fake/evidence field leaves this parser.
  preserved[p['source_id']]={'raw_answer':answer,'raw_file':str((RAW/fn).relative_to(ROOT)),'raw_file_sha256':p['raw_file_sha256'],'raw_position':p['raw_position'],'raw_line_sha256':p['raw_line_sha256_including_delimiter']}
  k=row['ordinal'];n=len(p['component_ids']);a=row['truth_record']['independent_answer'];mapped=None;method=''
  if n==1:mapped=answer;method='single component; raw answer retained without relabeling alternatives versus sets'
  elif isinstance(answer,list) and len(answer)==n:mapped=answer[k-1];method='complete explicit parent component order, raw list length matches registered component count'
  elif r==77 and isinstance(answer,list) and len(answer)==6:
   mapped=answer[:3] if k==1 else answer[3:];method='two complete three-person prize sets in original chemistry/physics order; verified membership against independently fixed official award groups'
  else:method='raw parent answer cannot be uniquely mapped to this registered component'
  state='BENCHMARK_UNCLEAR';explanation='原始值已保留；没有可靠组件映射或别名／精度对应，不能据此改变题意、真值或资格。'
  if mapped is not None:
   vals=flat(mapped)
   if row['truth_record']['answer_type']=='SET':
    expected=[x.strip() for x in a.split(';')]
    if len(vals)==len(expected) and all(any(matches(e,v) for v in vals) for e in expected):state='BENCHMARK_MATCH';explanation='完整集合与独立真值一致；顺序差异不影响，未用子集替代集合。'
   elif any(matches(a,v) for v in vals):state='BENCHMARK_MATCH';explanation='原始值中有与独立真值等价的完整答案／日期形式。'
   # Missing scale/precision/context is kept unclear, not automatically wrong.
  item={'unit_id':row['unit_id'],'processing_rank':r,'raw_parent_answer':answer,'mapped_component_answer':mapped,'mapping_method':method,'comparison':state,'explanation':explanation,'independent_fix_utc':fix_time,'compared_utc':datetime.now(timezone.utc).isoformat(),'benchmark_affects_eligibility':False};out.append(item)
 with (OUT/'BENCHMARK_COMPARISON.json').open('x',encoding='utf8') as f:json.dump({'independent_ledger_sha256':sha(ledger_path.read_bytes()),'protected_raw_files_modified':False,'parent_answers':preserved,'components':out},f,ensure_ascii=False,indent=2)
 for i in out:
  if i['comparison']!='BENCHMARK_MATCH':print(i['processing_rank'],i['unit_id'],json.dumps(i['mapped_component_answer'],ensure_ascii=False),'vs',next(r for r in rows if r['unit_id']==i['unit_id'])['truth_record']['independent_answer'])
 print('COMPARED',len(out),'EXACT/ALIAS MATCH',sum(i['comparison']=='BENCHMARK_MATCH' for i in out))
if __name__=='__main__':main()
