"""Trusted remaining-250 screening controller. Never imports a model/run transport."""
from pathlib import Path
from datetime import datetime, timezone
import json, hashlib, re, unicodedata

ROOT=Path(__file__).resolve().parents[3]
BASE=ROOT/'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50'
OUT=BASE/'next250_20261018_r001'
T0='2026-10-03T07:18:08.027012Z'
PREFLIGHT=ROOT/'outputs/cp1_isolation/r001/checks/20261018T145735071838Z/ISOLATION_PREFLIGHT.json'
def now(): return datetime.now(timezone.utc).isoformat()
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p): return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def save(p,obj):
    p=Path(p)
    with p.open('x',encoding='utf-8',newline='\n') as f:
        json.dump(obj,f,ensure_ascii=False,indent=2,allow_nan=False);f.write('\n')

# All expressly requested targets, in original reading order, registered before
# primary-source lookup and before opening any of this batch's raw answers.
SPLITS={
252:['Who won The Voice Season 23?','Who won The Voice Season 22?'],
257:['Who won Best Director at the 95th Academy Awards?','Who won Best Actor at the 95th Academy Awards?'],
262:["In which Indian city did Apple's first retail store open?","In which Indian city did Apple's second retail store open?"],
267:["Who won the men's 500m speed skating at the 2022 Winter Olympics?","Who won the women's 500m speed skating at the 2022 Winter Olympics?"],
272:['When was Elden Ring released?','When was Splatoon 3 released?'],
277:["What is Google's new AI chatbot called?","What is Baidu's new AI chatbot called?"],
282:['Which film won Best Motion Picture, Drama at the 79th Golden Globes?','Which film won Best Motion Picture, Musical or Comedy at the 79th Golden Globes?'],
287:["Who won the men's singles at the 2022 French Open?","Who won the women's singles at the 2022 French Open?"],
292:['Who won the 2023 U.S. Open golf tournament?','Who won the 2023 Open Championship?'],
297:['What was the annual GDP growth rate of the U.S. economy in 2022?','What was the annual GDP growth rate of the Chinese economy in 2022?'],
302:['Who played Dr. Ben Seong in the Quantum Leap revival?','Who played Addison Augustine in the Quantum Leap revival?'],
307:['Where did the 2022 Met Gala take place?','On what date did the 2022 Met Gala take place?'],
312:['Who played Susie Wallis in Susie Searches?','Who directed Susie Searches?'],
317:['Who won the 2022 French presidential election?','Who were the candidates in the 2022 French presidential election?'],
322:["Who was the runner-up in the men's singles at the 2023 French Open?","Who was the runner-up in the women's singles at the 2023 French Open?"],
327:['Which chip does the iPhone 14 use?','Which chip does the iPhone 14 Pro use?'],
332:['When did the 2023 Golden Globe Awards take place?','Where did the 2023 Golden Globe Awards take place?'],
337:["What was Apple's revenue in Q3 2022?","What was Google's revenue in Q3 2022?"],
342:['Who won Best R&B Album at the 2023 Grammys?','Who won Best Rap Album at the 2023 Grammys?'],
347:['Who founded Midjourney?','Who founded Stability AI?'],
362:["When did Queen Elizabeth II's state funeral take place?","Where did Queen Elizabeth II's state funeral take place?"],
372:['Who won Best Actress at the 95th Academy Awards?','Who won Best Supporting Actress at the 95th Academy Awards?'],
377:["Who won the men's singles at Wimbledon 2023?","Who won the women's singles at Wimbledon 2023?"],
382:['Which film won Best Picture at the 2022 Academy Awards?','Which film won Best Picture at the 2023 Academy Awards?'],
387:["What is the name of Google's foldable smartphone?","What was the release date of Google's foldable smartphone?"],
392:["Who did the USA play in the round of 16 of the 2022 FIFA World Cup?","Who did Germany play in the round of 16 of the 2022 FIFA World Cup?"],
397:['Where did the 2022 MLB Field of Dreams Game take place?','When did the 2022 MLB Field of Dreams Game take place?'],
402:['When was ChatGPT released?','When was GPT-4 released?'],
407:['Which film won Best International Feature Film at the 95th Academy Awards?','Which film won Best Animated Feature Film at the 95th Academy Awards?'],
412:['What was the launch price of the RTX 4080 GPU?','What was the launch price of the RTX 4090 GPU?'],
417:['Which team won Super Bowl LVII?','Who was the MVP of Super Bowl LVII?'],
422:['How much does Netflix Basic with Ads cost?','How much does Netflix Basic without Ads cost?'],
427:['Which film won Best Animated Feature at the 2023 Academy Awards?','Which film won Best Picture at the 2023 Academy Awards?'],
432:["When was the 2023 Patriot League men's lacrosse championship game?","When was the 2023 Patriot League women's lacrosse championship game?"],
437:["Who won the men's singles at the 2023 Australian Open?","Who won the women's singles at the 2023 Australian Open?"],
442:['Who won Male Vocalist of the Year at the 2022 CMA Awards?','Who won Female Vocalist of the Year at the 2022 CMA Awards?'],
447:["Who won the men's singles at the 2022 Australian Open?","Who won the women's singles at the 2022 Australian Open?"],
448:["Who finished first in America's Got Talent Season 17?","Who finished second in America's Got Talent Season 17?"],
452:['What was the U.S. inflation rate in August?','What was the U.S. unemployment rate in August?'],
457:["What is the name of Google's AI image editing tool?","What is the name of Microsoft's AI assistant in office?"],
462:['What was the U.S. opening-weekend box office of Avatar: The Way of Water?','What was the worldwide opening-weekend box office of Avatar: The Way of Water?'],
467:["Which group was the USA in at the 2022 FIFA World Cup?","Which group was Spain in at the 2022 FIFA World Cup?"],
472:['Who is the CEO of Hasbro?','Who is the CEO of Burberry?'],
477:['What was the release date of Sweetwater?','Who directed Sweetwater?'],
482:["Who won the men's singles at the 2022 U.S. Open?","Who won the women's singles at the 2022 U.S. Open?"],
487:["Which group was Argentina in at the 2022 FIFA World Cup?","Which group was Brazil in at the 2022 FIFA World Cup?","Who was Argentina's first opponent at the 2022 FIFA World Cup?","Who was Brazil's first opponent at the 2022 FIFA World Cup?"],
492:['Where did Queen Elizabeth II die?','When did Queen Elizabeth II die?'],
}
# Relation-based provisional strata, independent of answers. Ambiguous event
# identity does not become a definite historical event by looking at benchmarks.
U={259,260,265,268,275,277,286,295,296,298,300,313,323,325,327,343,345,347,353,357,366,368,387,398,405,418,419,422,430,443,445,450,451,455,457,463,469,470,472,479,483,494,495,500}

def initialize():
    assert not OUT.exists(),'Never overwrite an existing batch or filled review.'
    pre=read(PREFLIGHT)
    assert pre['passed'] and pre['model_dispatch_count']==0 and pre['T0_utc']==T0
    policy=read(ROOT/'outputs/cp1_isolation/r001/ACTIVE_BOUNDARY.json')
    assert policy['real_dispatch_enabled'] is False
    protected=list(p for p in BASE.rglob('*') if p.is_file())
    protected += [ROOT/'docs/CP1_formal_question_selection_and_annotation_protocol_v2.5_2026-09-28.md',ROOT/'outputs/cp1_isolation/r001/ACTIVE_BOUNDARY.json',ROOT/'outputs/cp1_isolation/r001/FROZEN_BASELINE_v2.json']
    preserved=[{'path':p.relative_to(ROOT).as_posix(),'sha256':sha(p)} for p in sorted(set(protected))]
    OUT.mkdir()
    save(OUT/'PRESERVATION_BASELINE.json',preserved)
    save(OUT/'AUTHORIZATION.json',{'user_message':'我现在正式确认并授权你继续处理剩余250条原始记录（总序251–500），沿用附件的精简审核表，人工只填写“审核结论”和“问题或修改”。','recorded_utc':now(),'scope':[251,500],'human_editable_fields':['审核结论','问题或修改'],'template':str(BASE/'next50_20261014_r001/CP1_batch50_screening.md'),'start_actual_preflight':str(PREFLIGHT),'start_actual_preflight_sha256':sha(PREFLIGHT),'T0_utc':T0,'protocol_sha256':policy['protocol_sha256'],'formal_closeout_authorized':False,'selection_authorized':False,'real_dispatch_enabled':False})
    order=read(BASE/'processing_order.json')['all_500_in_order']
    frame={p['source_id']:p for p in map(json.loads,(BASE/'parent_frame_500.jsonl').read_text(encoding='utf-8-sig').splitlines())}
    parents=[];units=[]
    for rank,sid in enumerate(order[250:500],251):
        p=frame[sid];ids=[]
        for n,q in enumerate(SPLITS.get(rank,[p['original_query']]),1):
            uid=f'{sid}#c{n:03d}';ids.append(uid)
            units.append({'unit_id':uid,'source_id':sid,'global_rank':rank,'batch_rank':rank-250,'component_ordinal':n,'original_query':p['original_query'],'proposed_wording':q,'stratum':'U' if rank in U else 'H','temporal_anchor':T0 if rank in U else 'Original event/year retained; scope ambiguity subject to screening','assistant_disposition':'NOT_YET_SCREENED','human_decision':None,'human_note':None,'human_screener':None,'human_review_date':None,'human_primary_examination':None,'formal_status':'PENDING_SCREEN','real_dispatch_enabled':False})
        parents.append({**p,'batch_local_rank':rank-250,'component_ids':ids})
    save(OUT/'PARENT_PROJECTION.json',parents)
    save(OUT/'COMPONENTS_PRELOOKUP.json',{'created_utc':now(),'before_primary_source_lookup':True,'before_raw_benchmark_read':True,'decomposition_basis':'All expressly requested targets in original reading order; no components chosen using answers. Source/file quotas are not selection quotas.','components':units})
    save(OUT/'TASK_STATUS_REGISTERED.json',{'stage':'COMPLETE_250_DECOMPOSITION_REGISTERED','parents':len(parents),'components':len(units),'source_lookup_started':False,'human_review_complete':False,'formal_closeout_performed':False,'selection_performed':False,'real_dispatch_enabled':False})
    print(json.dumps({'registered_parents':len(parents),'components':len(units),'preserved_prior_files':len(preserved),'output':str(OUT)}))

if __name__=='__main__':initialize()
