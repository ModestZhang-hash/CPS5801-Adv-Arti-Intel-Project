"""Apply documented QA corrections without altering the pre-benchmark seal."""
import copy
import json
from source_support import ROOT,OUT,sha,now

def read(name):return json.loads((OUT/name).read_text(encoding='utf-8'))
def save(name,value):
    path=OUT/name
    assert not path.exists(),name
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

def main():
    form=OUT/'CP1_batch50_screening.md'
    before_sha=sha(form)
    text=form.read_text(encoding='utf-8')
    sealed=read('INDEPENDENT_COMPONENT_LEDGER.json')
    delivered=copy.deepcopy(sealed)
    old_scope=delivered['components'][-1]['truth_record']['scope']
    new_scope="Date of Meta's official initial public BlenderBot 3 project release announcement; day precision. This does not establish the exact demo/API opening time or independently date every model/code artifact."
    uid=delivered['components'][-1]['unit_id']
    for key in ('scope','required_proposition','aliases_and_precision'):
        delivered['components'][-1]['truth_record'][key]=new_scope
    old_row='| 事实范围及精度 | '+old_scope+' |'
    new_row='| 事实范围及精度 | '+new_scope+' |'
    assert text.count(old_row)==1
    text=text.replace(old_row,new_row)
    blank='拟定审核题目：\n'
    assert text.count(blank)==1
    text=text.replace(blank,'拟定审核题目：原题范围未闭合，未冻结题目。\n')
    url='https://music.apple.com/us/album/carousel-of-time/1632268900'
    lines=text.splitlines()
    candidates=[i for i,line in enumerate(lines) if line.startswith('- [') and ']('+url+')' in line]
    assert len(candidates)==1
    i=candidates[0]
    original_label=lines[i].split('](',1)[0][3:]
    lines[i]='- [Apple Music分销页面访问尝试（重定向，未取得专辑正文）]('+url+')'+lines[i].split(']('+url+')',1)[1]
    text='\n'.join(lines)+('\n' if text.endswith('\n') else '')
    corrections={
        'created_utc':now(),'source_qa':'REVIEW_FORM_QA_AGENT.json',
        'pre_benchmark_seal_unchanged':True,
        'recorded_after_benchmark_comparison':True,
        'benchmark_driven':False,
        'reason':'Independent source QA identified a scope sentence broader than its already documented release-day evidence; two other corrections improve readable presentation.',
        'initial_independent_ledger_sha256':sha(OUT/'INDEPENDENT_COMPONENT_LEDGER.json'),
        'review_form_before_corrections_sha256':before_sha,
        'changes':[
            {'unit_id':uid,'fields':['truth_record.scope','truth_record.required_proposition','truth_record.aliases_and_precision'],'before':old_scope,'after':new_scope,
             'evidence':['ROOT_QA_RESOLUTION.json','C_BLENDER_TIMESTAMP_PROOF.json'],
             'answer_wording_sources_and_eligibility_unchanged':True},
            {'global_rank':249,'display_only':True,'change':'Display explicit unfrozen-scope placeholder; underlying proposed_wording remains null.'},
            {'global_rank':238,'display_only':True,'before_label':original_label,'change':'Readable failed-access label; URL, failure disclosure and sealed original source metadata retained.'}
        ]}
    delivered['delivery_revision']={
        'created_utc':corrections['created_utc'],
        'supersedes_for_delivery_only':'INDEPENDENT_COMPONENT_LEDGER.json',
        'initial_independent_ledger_sha256':corrections['initial_independent_ledger_sha256'],
        'correction_record':'DELIVERY_CORRECTIONS.json',
        'recorded_after_benchmark_comparison':True,'benchmark_driven':False,
        'truth_values_sources_and_dispositions_unchanged':True}
    save('DELIVERY_CORRECTIONS.json',corrections)
    save('DELIVERED_COMPONENT_LEDGER.json',delivered)
    form.write_text(text,encoding='utf-8')
    parents=read('PARENT_SCREENING_LEDGER.json')
    umap={u['unit_id']:u for u in delivered['components']}
    for p in parents:p['components']=[umap[x] for x in p['component_ids']]
    save('DELIVERED_PARENT_SCREENING_LEDGER.json',parents)
    print(json.dumps({'corrected_review_sha256':sha(form),'changes':3,'sealed_ledger_unchanged':True}))

if __name__=='__main__':main()
