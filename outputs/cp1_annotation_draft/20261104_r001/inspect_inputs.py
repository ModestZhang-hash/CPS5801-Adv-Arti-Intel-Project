"""Read-only trusted reviewer view over the already completed batch."""
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[3]
BASE=ROOT/'outputs/cp1_run_activation/20261102_r001'
RUN=BASE/'activation_attempts/20261102T044228765164Z/batch'
def read(p):return json.loads(p.read_text(encoding='utf-8'))
REF={r['question_cluster_id']:r for r in read(BASE/'REFERENCE_MANIFEST_FINAL.json')['records']}

def record(n):
    p=RUN/f'q{n:02d}';q=read(p/'EXECUTION_QUESTION.json');o=read(p/'OBSERVATION.json');r=REF[q['question_id']]
    generators={s:read(p/f'generator_{s}_attempt1_parsed.json') for s in (1,2,3)}
    passages={};packages=read(p/'RETRIEVAL.json')['packages']
    for slot,package in enumerate(packages,1):
        for i,item in enumerate(package['passages'],1):
            pid=item['passage_id']
            if pid not in passages:passages[pid]={**item,'assignments':[]}
            passages[pid]['assignments'].append({'slot':slot,'handle':f'E{i}','cited':f'E{i}' in generators[slot]['cited_evidence_ids']})
    return p,q,o,r,generators,passages

if __name__=='__main__':
    if sys.argv[1]=='summary':
        for n in range(1,42):
            p,q,o,r,g,ps=record(n)
            print(json.dumps({'q':n,'text':q['question_text'],'stratum':r['stratum'],'reference':r['canonical_answer'],
                'required':r['required_proposition'],'answers':{s:g[s]['final_answer'] or '[ABSTAIN]' for s in g},
                'machine_majority':o['majority']['majority_status'],'machine_support':{s:v['label'] for s,v in o['support'].items()}},ensure_ascii=False))
    else:
        for n in range(int(sys.argv[1]),int(sys.argv[2])+1):
            p,q,o,r,g,ps=record(n)
            print(f'Q{n:02d} '+q['question_text'])
            print('REFERENCE '+json.dumps({k:r[k] for k in ('canonical_answer','required_proposition','aliases_and_precision')},ensure_ascii=False))
            print('PRIMARY '+r['pre_run_recheck']['primary_locator']+'; '+r['pre_run_recheck']['assessment'])
            for s,value in g.items():print('G'+str(s)+' '+json.dumps(value,ensure_ascii=False))
            print('MACHINE '+json.dumps({'support':o['support'],'majority':o['majority']['majority_status'],'relations':o['equivalence_relations']},ensure_ascii=False))
            for i,item in enumerate(ps.values(),1):
                loc=','.join(str(a['slot'])+a['handle']+('*' if a['cited'] else '') for a in item['assignments'])
                print(f'P{i} [{loc}] '+item['text'])
