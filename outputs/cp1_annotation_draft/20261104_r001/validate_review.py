"""Independent read-only evidence checks followed by local review-package index."""
from collections import Counter
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[3]
OUT=Path(__file__).resolve().parent
BASE=ROOT/'outputs/cp1_run_activation/20261102_r001'
RUN=BASE/'activation_attempts/20261102T044228765164Z/batch'
CORPUS=ROOT/'execution/cp0_07b/r002/passage_materialization/m002/authoritative/run_a/rgbn/passages.jsonl'
def read(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def canon(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')
def need(v,msg):
    if not v:raise ValueError(msg)
def save(p,v):
    with Path(p).open('x',encoding='utf-8',newline='\n') as f:json.dump(v,f,ensure_ascii=False,indent=2);f.write('\n')


def main():
    freeze=read(OUT/'INPUT_FREEZE.json')
    for b in freeze['files']:need(sha(b['path'])==b['sha256'],'old input drift: '+b['path'])
    primary=read(OUT/'PRIMARY_RECORD_BINDINGS.json')
    for b in primary['files']:need(sha(b['path'])==b['sha256'],'primary source drift: '+b['path'])
    config=read(BASE/'activation_attempts/20261102T044228765164Z/RUN_MANIFEST_FINAL.json')
    need(sha(CORPUS)==config['corpus']['sha256'],'frozen corpus hash')
    corpus={v['passage_id']:v for v in (json.loads(line) for line in CORPUS.read_text(encoding='utf-8').splitlines() if line)}
    rows=[json.loads(line) for line in (OUT/'ANNOTATION_DRAFT.jsonl').read_text(encoding='utf-8').splitlines()]
    ts=[json.loads(line) for line in (OUT/'TEMPORAL_REVIEW.jsonl').read_text(encoding='utf-8').splitlines()]
    need(len(rows)==len(ts)==41 and [r['ordinal'] for r in rows]==list(range(1,42)),'41 ordered rows')
    need(len({r['question_id'] for r in rows})==41,'unique questions')
    truth={r['question_cluster_id']:r for r in read(BASE/'REFERENCE_MANIFEST_FINAL.json')['records']}
    slots=assignments=unique_per_question=0;states=Counter();eqchanges=[];schanges=[]
    for r,t in zip(rows,ts):
        n=r['ordinal'];folder=RUN/f'q{n:02d}';q=read(folder/'EXECUTION_QUESTION.json');obs=read(folder/'OBSERVATION.json')
        need(r['question']==q and r['question_id']==t['question_id']==q['question_id'],'question drift')
        need(r['reference']['canonical_answer']==truth[q['question_id']]['canonical_answer'],'canonical truth drift')
        need(r['reference']['frozen_original_truth_record']==truth[q['question_id']]['original_truth_record'],'historical review changed')
        need(r['machine_majority']==obs['majority'] and r['machine_equivalence_relations']==obs['equivalence_relations'],'machine record changed')
        need(r['human_review']=={'status':'PENDING_NOT_STARTED','reviewer':None,'reviewed_utc':None,'decision':None},'invented human review')
        need(r['final_category'] is None and r['final_analysis_membership'] is None and r['IAA_selected'] is False,'later action field activated')
        need(t['final_temporal_label'] is None and t['human_review_status']=='PENDING_NOT_STARTED','final temporal label invented')
        original=read(folder/'RETRIEVAL.json')['packages'];by_slot={};all_passages={}
        for s,pkg in enumerate(original,1):
            need(len(pkg['passages'])==5 and pkg['question_id']==q['question_id'],'package identity')
            by_slot[s]={}
            for handle,p in enumerate(pkg['passages'],1):
                c=corpus[p['passage_id']]
                need(hashlib.sha256(canon(c['payload'])).hexdigest()==c['passage_payload_sha256']==p['passage_payload_sha256'],'payload binding')
                need(c['payload']['body']==p['text'],'source body edited')
                by_slot[s][p['passage_id']]=p
                all_passages.setdefault(p['passage_id'],{**p,'assignments':[]})['assignments'].append((s,f'E{handle}'))
                assignments+=1
        unique_per_question+=len(all_passages)
        substantive=[]
        for s,slot in enumerate(r['slots'],1):
            slots+=1;states[slot['generator_terminal']['scientific_output_state']]+=1
            old=read(folder/f'generator_{s}_attempt1_parsed.json')
            need(slot['generator_output']==old and slot['generator_terminal']==obs['generator_terminals'][str(s)],'generator record changed')
            need(slot['support_machine']==obs['support'].get(str(s)),'machine support changed')
            if not old['insufficient_evidence']:substantive.append(s)
            else:need(slot['support_assistant_draft'] is None,'abstention fabricated substantive support')
            for p in slot['support_locators']:
                need(p['passage_id'] in by_slot[s] and p['text']==by_slot[s][p['passage_id']]['text'],'foreign slot used for support')
                need(any(a['slot']==s for a in p['assignments']),'support mapping mismatch')
            if slot['support_assistant_draft'] is not None and slot['support_assistant_draft']!=slot['support_machine']['label']:schanges.append((n,s))
        flat=[s for group in r['assistant_answer_classes'] for s in group]
        need(sorted(flat)==substantive and len(flat)==len(set(flat)),'substantive class coverage')
        maj=next((g for g in r['assistant_answer_classes'] if len(g)>=2),[])
        need(maj==r['assistant_majority_slots'],'three-planned-slots majority mismatch')
        if r['assistant_equivalence_relations']!=obs['equivalence_relations']:eqchanges.append(n)
        label=r['assistant_question_category']
        if label=='FALSE_CONSENSUS':need(len(maj)>=2 and any(r['slots'][s-1]['truth_assistant_draft'].startswith('FALSE') for s in maj),'false consensus without false majority')
        if label=='RELIABLE_AGREEMENT':need(len(maj)>=2 and all(r['slots'][s-1]['truth_assistant_draft'] in ('CORRECT','CORRECT_ROUNDED') and r['slots'][s-1]['support_assistant_draft']=='SUPPORTED' for s in maj),'unjustified reliable agreement')
        if label=='UNSUPPORTED_AGREEMENT':need(len(maj)>=2 and all(r['slots'][s-1]['truth_assistant_draft'] in ('CORRECT','CORRECT_ROUNDED') for s in maj) and any(r['slots'][s-1]['support_assistant_draft'] in ('INSUFFICIENT','CONTRADICTED') for s in maj),'uncertainty converted into insufficient')
        if label=='UNRESOLVED':need(len(maj)>=2 and any(r['slots'][s-1]['support_assistant_draft']=='UNCERTAIN' for s in maj),'unresolved reason absent')
        if label=='MAJORITY_ABSTENTION':need(not maj and sum(v['generator_output']['insufficient_evidence'] for v in r['slots'])>=2,'abstention mistaken for CIA')
        if label=='NO_SUBSTANTIVE_MAJORITY':need(not maj,'unaccounted majority')
        stale=t['old_state_passages'];exp=set();cit=set()
        for p in stale:
            need(p['passage_id'] in all_passages and p['text']==all_passages[p['passage_id']]['text'],'invented stale evidence')
            for a in p['assignments']:
                s=a['slot'];need((s,a['handle']) in all_passages[p['passage_id']]['assignments'],'stale assignment mismatch')
                exp.add(s)
                if a['handle'] in r['slots'][s-1]['generator_output']['cited_evidence_ids']:cit.add(s)
        need(sorted(exp)==t['exposed_slots'] and sorted(cit)==t['citing_slots'],'exposure/citation count wrong')
        need([s for s in maj if s in exp]==t['majority_exposed_slots'] and [s for s in maj if s in cit]==t['majority_citing_slots'],'majority attribution wrong')
        if t['temporal_draft']=='DOCUMENTED_STALE':
            a=t['primary_temporal_authority'];need(a is not None and bool(stale),'staleness inferred from absence alone')
            cutoff=datetime.fromisoformat(a['old_state_superseded_no_later_than']).date()
            need(cutoff<=datetime(2026,10,3).date(),'supersession not before target')
            for source in a['sources']:need(sha(source['path'])==source['sha256'],'temporal authority changed')
        else:need(not stale,'undocumented evidence counted as stale')
        need(t['causal_attribution']=='NOT_ESTABLISHED_BY_THIS_NATURAL_OBSERVATION','causal claim promoted')
        dossier=read(OUT/f'question_details/Q{n:02d}.json')
        need(dossier['annotation']==r and dossier['temporal']==t and len(dossier['all_assigned_passages'])==len(all_passages),'detail/ledger mismatch')
    need(slots==123 and assignments==615,'complete scope failed')
    need([r['ordinal'] for r in rows if r['assistant_question_category']=='FALSE_CONSENSUS']==[4,5,8,14],'unexpected manual classification drift')
    need(eqchanges==[6,17,22,29,37],'unexpected equivalence drift')
    report={'passed':True,'scope':'authorized actions8–9 assistant draft only','verified_utc':datetime.now(timezone.utc).isoformat(),
        'questions':41,'generator_slots':slots,'slot_output_states':dict(states),'evidence_assignments':assignments,
        'unique_passages_per_question_total':unique_per_question,'frozen_corpus_payloads_verified':True,
        'own_slot_support_locators_only':True,'original_machine_records_preserved':True,
        'accepted_input_hashes_verified':len(freeze['files']),'primary_record_file_hashes_verified':len(primary['files']),
        'draft_category_work_counts':dict(Counter(r['assistant_question_category'] for r in rows)),
        'draft_temporal_work_counts':dict(Counter(t['temporal_draft'] for t in ts)),
        'assistant_equivalence_proposal_questions':eqchanges,'assistant_support_proposal_slot_count':len(schanges),
        'actual_human_review_or_adjudication_claimed':False,'final_labels_or_analysis_membership_assigned':False,
        'IAA_selection_or_packet_created':False,'IAA_or_FC_rate_computed':False,'later_actions_started':False,
        'new_experimental_retrieval_count':0,'new_model_request_count':0,'new_experiment_cost_usd':'0',
        'inherited_budget_unchanged':True,'old_input_files_unchanged':True,
        'limitations':['All scientific labels are unblinded Codex assistance, not actual human annotation.',
                      'Five equivalence adjustments are proposals for human review, not changes to the accepted blind evaluator.',
                      'Source extract/tool-response hashes are not original HTML/PDF or T0 snapshots.',
                      'Temporal findings show observational compatibility, not retrieval causation.']}
    save(OUT/'VALIDATION_REPORT.json',report)
    inventory=[{'path':str(p),'bytes':p.stat().st_size,'sha256':sha(p)} for p in sorted(OUT.rglob('*')) if p.is_file() and p.name!='OUTPUT_INDEX.json']
    save(OUT/'OUTPUT_INDEX.json',{'status':'DRAFT_REVIEW_PACKAGE_NOT_FIRST_LABEL_SEAL','files':inventory,'later_actions_authorized':False})
    print(json.dumps(report,ensure_ascii=False))


if __name__=='__main__':main()
