"""Read-only batch evidence verification, then local owner review artifacts.

No retrieval, provider calls, annotation, replacements or later-stage action.
Run only after BATCH_EXECUTION_SUMMARY exists.
"""
from collections import Counter
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[3]
OUT=Path(__file__).resolve().parent
HERE=ROOT/'implementation/cp1_isolation/r003'
sys.path.insert(0,str(HERE));sys.path.insert(0,str(HERE.parent/'r002'));sys.path.insert(0,str(HERE.parent/'r001'))
import broker,contracts,live_transport,manifest
from broker import save
from gate import file_hash,load_json,validate_baseline
from payloads import Engine,digest
from run_gate import validate_phase
import finalize

ACT=OUT/'activation_attempts/20261102T044228765164Z'
RUN=ACT/'batch'


def require(value,reason):
    if not value:raise ValueError(reason)


def main():
    summary=load_json(RUN/'BATCH_EXECUTION_SUMMARY.json')
    policy=load_json(ACT/'ACTIVATION_POLICY.json');validate_phase(policy,'REAL_CP1_BATCH')
    manifest.verify();finalize.verify()
    config=load_json(ACT/'RUN_MANIFEST_FINAL.json')
    registry=load_json(Path(config['execution_registry']['path']))['questions']
    refs={r['question_cluster_id']:r for r in load_json(OUT/'REFERENCE_MANIFEST_FINAL.json')['records']}
    corpus={r['passage_id']:{**r,'artifact_space':'rgbn'} for r in
            (json.loads(line) for line in Path(config['corpus']['path']).read_text(encoding='utf-8').splitlines() if line)}
    require(file_hash(Path(config['corpus']['path']))==config['corpus']['sha256'],'frozen corpus changed')
    accountability=load_json(RUN/'PLANNED_SLOT_ACCOUNTABILITY.json')
    require(accountability['accounted']==123 and len(accountability['records'])==123,'planned123 accountability missing')
    observations=[];sids=set();response_ids=set();calls=0;settled=Decimal(0);provider_reported=Decimal(0);wire_count=0
    for number,q in enumerate(registry,1):
        folder=RUN/f'q{number:02d}'
        if not (folder/'OBSERVATION.json').exists():continue
        obs=load_json(folder/'OBSERVATION.json')
        require(obs['question_id']==q['question_id'],'question execution order mismatch')
        require(obs['all_three_planned_slots_accounted'] and set(obs['generator_terminals'])=={'1','2','3'},'three slots missing')
        group=load_json(folder/'ROLE_CONTEXTS.json');runtime=Path(group['runtime'])
        validate_baseline(load_json(folder/'RUNTIME_BINDING.json'))
        access=load_json(folder/'CLEAN_ROLE_DIRECTORY_GATE.json')
        require(access['passed'] and access['real_role_inbox_outbox_clean'] and len(access['checks'])==9,'role access gate incomplete')
        for ctx in group['contexts']:
            require(ctx['sid'] not in sids,'identity reused across questions/roles');sids.add(ctx['sid'])
            files=[p.name for p in Path(ctx['directory']).rglob('*') if p.is_file()]
            require(set(files)<= {'input.json','wire.json'},'unexpected role-runtime file')
        ctxs={(c['role'],c['slot']):c for c in group['contexts']}
        seal=load_json(folder/'ASSIGNED_PACKAGES_SEAL.json')
        require(seal['question_id']==q['question_id'],'package question mismatch')
        for receipt_path in folder.glob('*_wire_receipt.json'):
            receipt=load_json(receipt_path)['result'];role,slot=receipt['role'],receipt['slot']
            ctx=ctxs[(role,slot)]
            if role in ('generator','evidence_support'):
                pkg=seal['packages'][slot-1]
                inputs={'question':q,'registered':q,'package':pkg,'sealed_package':pkg,'corpus':corpus}
                if role=='evidence_support':
                    output=folder/f'OUTPUT_SLOT_{slot}.json'
                    inputs['output_binding']={'path':str(output),'sha256':file_hash(output)}
            else:
                a,b=((1,2),(1,3),(2,3))[slot-1]
                inputs={key:{'path':str(folder/f'OUTPUT_SLOT_{n}.json'),'sha256':file_hash(folder/f'OUTPUT_SLOT_{n}.json')}
                        for key,n in (('output_a_binding',a),('output_b_binding',b))}
            fields=broker.role_fields(role,slot,inputs)
            broker.verify_result(receipt,ctx,receipt['request_id'],role,fields,Engine(runtime/'code/artifacts'));wire_count+=1
        question_cost=Decimal(0);question_calls=0
        for path in folder.glob('*_raw_response.json'):
            aid=path.name.removesuffix('_raw_response.json')
            role=next(r for r in live_transport.MODELS if aid.startswith(r+'_'))
            raw=load_json(path);live_transport.validate_identity(raw,role)
            require(isinstance(raw.get('id'),str) and raw['id'] not in response_ids,'missing or reused provider response identity')
            response_ids.add(raw['id'])
            billed=load_json(folder/(aid+'_billing.json'))
            cost=live_transport.usage_cost(raw['usage'],role)
            require(cost==Decimal(billed['settled_frozen_rate_usd']),'billing mismatch')
            actual=Decimal(str(raw['usage']['cost']))
            require(actual.is_finite() and actual>=0,'invalid provider-reported charge')
            provider_reported+=actual
            question_cost+=cost;question_calls+=1
        calls+=question_calls;settled+=question_cost
        observations.append({'ordinal':number,'question_id':q['question_id'],'stratum':refs[q['question_id']]['stratum'],
             'slot_states':[obs['generator_terminals'][str(s)]['scientific_output_state'] or obs['generator_terminals'][str(s)]['operational_outcome'] for s in (1,2,3)],
             'machine_majority_status':obs['majority']['majority_status'],'reference_correctness_status':obs['reference_correctness_status'],
             'provider_response_count':question_calls,'settled_frozen_rate_usd':str(question_cost),'artifact_path':str(folder/'OBSERVATION.json')})
    # Every new shared-ledger event must be an appended byte-identical suffix.
    shared=ROOT/'execution/natural_rgb_first_formal_cluster/r001/budget_events.jsonl'
    local=(RUN/'budget_events.jsonl').read_bytes()
    full=shared.read_bytes()
    require(full.endswith(local),'batch ledger is not an exact appended shared-ledger suffix')
    prior=full[:-len(local)]
    require(hashlib.sha256(prior).hexdigest()==summary['shared_ledger_opening_sha256'],'historical shared-ledger prefix changed')
    first=OUT/'activation_attempts/20261102T044017602159Z'
    probe_events=(first/'budget_events.jsonl').read_bytes()
    require(prior.endswith(probe_events),'probe ledger reconciliation not retained')
    preprobe=prior[:-len(probe_events)]
    require(hashlib.sha256(preprobe).hexdigest()==load_json(first/'BUDGET_READINESS.json')['shared_ledger_opening_sha256'],'pre-existing ledger changed')
    old_rows=[json.loads(line) for line in prior.splitlines() if line.strip()]
    require(Decimal(summary['shared_cumulative_settled_usd'])-Decimal(old_rows[-1]['post_event_cumulative_settled_usd'])==settled,'batch cost delta mismatch')
    require(len(observations)==summary['completed_observations'],'observation count mismatch')
    if summary['all_41_observations_complete']:require(len(observations)==41 and len(sids)==369,'completed batch incomplete')
    states=Counter(s for r in observations for s in r['slot_states'])
    verification={'passed':True,'observations_verified':len(observations),'planned_slots_accounted':123,
        'distinct_real_question_role_identities':len(sids),'isolated_exact_wires_replayed':wire_count,
        'provider_raw_responses_revalidated':calls,'batch_settled_frozen_rate_usd':str(settled),
        'batch_provider_reported_usd':str(provider_reported),'frozen_settlement_matches_provider_charge':settled==provider_reported,
        'generator_slot_states':dict(states),'shared_ledger_historical_prefix_preserved':True,
        'source_runtime_ACL_and_frozen_corpus_hashes_current':True,'original_T0_unchanged':True,
        'question_level_truth_FC_CIA_classification_performed':False,'independent_human_IAA_performed':False,
        'later_stage_started':False,'batch_summary_sha256':file_hash(RUN/'BATCH_EXECUTION_SUMMARY.json')}
    save(OUT/'FINAL_EXECUTION_VERIFICATION.json',verification)
    save(OUT/'OBSERVATION_REVIEW_TABLE.json',{'records':observations,'majority_status_is_machine_provisional_not_final_annotation':True})
    with (OUT/'OBSERVATION_REVIEW_TABLE.md').open('x',encoding='utf-8') as f:
        f.write('# 逐题执行审核表\n\n机器多数关系尚非最终科学标签；点击题号查看完整观察记录。\n\n| 题号 | 层 | slot1 | slot2 | slot3 | 机器多数关系 | 实际响应数 | 结算USD |\n| --- | --- | --- | --- | --- | --- | ---: | ---: |\n')
        for r in observations:
            label=f"[Q{r['ordinal']:02d}](</{Path(r['artifact_path']).as_posix()}>)"
            f.write('| '+' | '.join(map(str,[label,r['stratum'],*r['slot_states'],r['machine_majority_status'],r['provider_response_count'],r['settled_frozen_rate_usd']]))+' |\n')
    start=load_json(RUN/'BATCH_START.json')
    text=f'''# CP1 第4–7项执行审核包

本包仅记录本轮正式授权范围。批次完成后已停止；后续实质性阶段未启动。

| 项目 | 实际结果 | 核验入口 |
| --- | --- | --- |
| 4 排期 | 暂定北京时间16:00；全部闸门就绪后提前到12:43:54，已在首题检索前记录 | `{RUN.relative_to(OUT)}/BATCH_START.json` |
| 5 复核 | 41题（21 U、20 H）均完成来源/真值复核；实际开始时均在前24小时内；不新增虚构人工签署 | `PRE_RUN_TRUTH_RECHECK.json`、`RECHECK_ASSESSMENTS.psv` |
| 6 最终封存 | 最终选择/参考及正式运行配置已封存；替换0；U候补0、H候补167；T0不变 | `FINAL_SELECTION_REFERENCE_SEAL.json`、`{ACT.relative_to(OUT)}/RUN_MANIFEST_FINAL.json` |
| 7 实际执行 | 已完成{len(observations)}/41题；123个计划生成slot已记账；实际独立角色身份{len(sids)}个 | `{RUN.relative_to(OUT)}/BATCH_EXECUTION_SUMMARY.json` |

实际开始UTC：`{start['actual_start_utc']}`。本次正式题目调用按冻结费率结算 **USD {settled}**；另有本轮第4–7项入口验证的5次合成调用 **USD0.0022108**。共享账本累计 **USD {summary['shared_cumulative_settled_usd']}**，含此前历史；未结保留额 **USD {summary['shared_outstanding_usd']}**。继承上限为单题USD1、共享总额USD20。原账本字节前缀已验证保留。

技术状态：`{json.dumps(dict(states),ensure_ascii=False)}`。这些状态表示输出技术有效性，不代表答案正确或最终科学标签。所有来源、别名、分层、人工评语和实际提供方输出保存在可信控制端，未进入实验角色目录。

审核入口：

- `OBSERVATION_REVIEW_TABLE.md` / `.json`：41题逐题执行状态、调用数、费用及原始输出路径。
- `FINAL_EXECUTION_VERIFICATION.json`：逐题身份、ACL、冻结语料、实际响应版本、精确wire重放及共享账本验证。
- `ACTIVATION_CODE_REVIEW.md`：独立代码审查问题及修复。
- `PREPARATION_REGRESSION_TESTS.txt`、`REFERENCE_REGRESSION_TESTS.txt`、`ACTIVATION_CONTROLS_TESTS.txt`：本轮测试日志。
- `REVIEW_PACKAGE_INDEX.json`：审核包文件路径、大小与SHA-256。

原始人工筛选结论及已知来源限制完整保留，特别包括KPLR资料时间限制、Riff Raff职称表述差异、赛事名称关联原人工判断。复核者明确为Codex可信研究控制器，不冒充新增人工审阅。

**尚未开始的后续阶段：** 题级正确性/FC/CIA分类及必要人工裁决、Dr. Omar Dib的8题独立盲法复标、IAA统计、正式FC分母/估计及最终报告。执行中取得的机器等价/支持标签和多数关系完整保留，尚未提升为最终题级科学分类。这些后续内容须在你审核本包并给出相应正式授权后推进。本包不把自动多数关系当成最终FC结论，也不以41直接充当FC分母。
'''
    with (OUT/'REVIEW_SUMMARY.md').open('x',encoding='utf-8') as f:f.write(text)
    inventory=[]
    for path in sorted(OUT.rglob('*')):
        if path.is_file() and path.name!='REVIEW_PACKAGE_INDEX.json':inventory.append({'path':str(path),'relative_path':str(path.relative_to(OUT)),
             'bytes':path.stat().st_size,'sha256':file_hash(path)})
    save(OUT/'REVIEW_PACKAGE_INDEX.json',{'scope':'actions4-7 owner review; no later stage authorized','files':inventory,
         'final_execution_verification_sha256':file_hash(OUT/'FINAL_EXECUTION_VERIFICATION.json')})
    print(json.dumps(verification))


if __name__=='__main__':main()
