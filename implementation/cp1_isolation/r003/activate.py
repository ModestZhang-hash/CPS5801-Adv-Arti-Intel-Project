"""Build a versioned actual-entry gate, never modifying earlier sealed locks."""
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
sys.path.insert(0,str(HERE.parent/'r002'));sys.path.insert(0,str(HERE.parent/'r001'))
import broker,contracts,manifest,test_transport
from broker import inventory,save
from gate import file_hash,load_json,validate_baseline
from payloads import digest
import budget,runtime_ops,scientific,live_transport
from run_gate import OUT,prerequisites,validate_phase
from batch import VENV,CORPUS


def main():
    prerequisites();manifest.verify()
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    evidence=OUT/'activation_attempts'/stamp;evidence.mkdir(parents=True)
    try:
        # Replay the independently validated actual-provider probe, including
        # every existing dependency hash. No new paid readiness calls.
        probe_path=OUT/'provider_probes/20261102T042342084239Z/PROVIDER_PROBE_REPORT.json'
        probe=load_json(probe_path)
        if not probe['passed'] or probe['calls_started']!=5 or not probe['external_provider_identity_validated']:raise ValueError('provider probe incomplete')
        old_transport=OUT/'source_snapshots/live_transport_provider_probe_original.py'
        # The original HTTP/model serializer bytes are retained. Only identity
        # and mandatory provenance checks were strengthened after code review.
        import ast
        old_tree=ast.parse(old_transport.read_bytes());new_tree=ast.parse((HERE/'live_transport.py').read_bytes())
        for name in ('_http','cost_bound','rates','usage_cost'):
            before=next(n for n in old_tree.body if isinstance(n,ast.FunctionDef) and n.name==name)
            after=next(n for n in new_tree.body if isinstance(n,ast.FunctionDef) and n.name==name)
            if ast.dump(before)!=ast.dump(after):raise ValueError('provider exchange/price semantics changed since probe')
        old_bindings=[]
        for row in probe['code_bindings']:
            if Path(row['path'])==HERE/'live_transport.py':
                if file_hash(old_transport)!=row['sha256']:raise ValueError('historical provider adapter snapshot drift')
            else:old_bindings.append(row)
        validate_baseline({'files':old_bindings})
        for role in ('generator','evidence_support','answer_equivalence'):
            for path in probe_path.parent.glob(role+'*_raw_response.json'):
                live_transport.validate_identity(load_json(path),role)
        with budget.locked(evidence) as money:
            money.reconcile_probe(probe_path)
            save(evidence/'BUDGET_READINESS.json',{'settled_shared_usd':str(money.running),'outstanding_usd':str(money.outstanding),
                 'shared_ledger_opening_sha256':money.opening_sha,'inherited_global_cap_usd':'20.00','per_question_cap_usd':'1.00'})
        runtime,binding,contexts=runtime_ops.create_group(evidence,'ACTUAL_ENTRY_SYNTHETIC_LIFECYCLE')
        q,pkg,corpus=test_transport.fixture();outputs={}
        for slot in (1,2,3):
            path=evidence/f'synthetic_output{slot}.json';save(path,contracts.output_record(q,slot,'Synthetic answer',pkg))
            outputs[slot]={'path':str(path),'sha256':file_hash(path)}
        for (role,slot),ctx in contexts.items():
            common={'question':q,'registered':q,'package':pkg,'sealed_package':pkg,'corpus':corpus}
            if role=='generator':inputs=common
            elif role=='evidence_support':inputs={**common,'output_binding':outputs[slot]}
            else:
                pair=((1,2),(1,3),(2,3))[slot-1]
                inputs={'output_a_binding':outputs[pair[0]],'output_b_binding':outputs[pair[1]]}
            broker.prepare(runtime,binding,ctx,role,inputs,evidence)
        # A retry uses a clean child of the same role/slot, never another SID.
        retry=runtime_ops.retry_context(contexts[('generator',1)])
        broker.prepare(runtime,binding,retry,'generator',common,evidence)
        ordinary=subprocess.run([sys.executable,'-B',str(runtime/'code/worker.py'),'unused','unused'],capture_output=True)
        if ordinary.returncode==0:raise ValueError('ordinary-process worker unexpectedly accepted')
        (evidence/'ORDINARY_PROCESS_REJECTION.txt').write_bytes(ordinary.stderr)
        synthetic={**q,'question_id':'activation-synthetic-retrieval','cluster_id':'activation-synthetic-retrieval',
                   'question_text':'Synthetic isolation readiness check.'}
        synthetic['question_text_sha256']=hashlib.sha256(synthetic['question_text'].encode()).hexdigest()
        save(evidence/'SYNTHETIC_RETRIEVAL_INPUT.json',synthetic)
        retrieval=subprocess.run([str(VENV),'-B',str(HERE/'retrieve_worker.py'),str(evidence/'SYNTHETIC_RETRIEVAL_INPUT.json'),str(evidence/'SYNTHETIC_RETRIEVAL.json')],capture_output=True,timeout=1800)
        (evidence/'synthetic_retrieval_stdout.txt').write_bytes(retrieval.stdout);(evidence/'synthetic_retrieval_stderr.txt').write_bytes(retrieval.stderr)
        if retrieval.returncode:raise ValueError('frozen synthetic retrieval runtime failed')
        result=load_json(evidence/'SYNTHETIC_RETRIEVAL.json')
        if len(result['top_m'])!=20 or len(result['packages'])!=3:raise ValueError('synthetic retrieval incomplete')
        ref=load_json(OUT/'REFERENCE_MANIFEST_FINAL.json')['records']
        records={r['question_cluster_id']:r for r in ref}
        order=load_json(OUT/'SELECTION_MANIFEST_FINAL.json')['execution_order_cluster_ids']
        registry=[]
        for cluster in order:
            r=records[cluster]
            view={'question_id':cluster,'cluster_id':cluster,'question_text':r['question_text'],
                  'question_text_sha256':r['question_text_sha256'],'condition_id':'N','replicate_id':'cp1_first'}
            contracts.question_view(view);registry.append(view)
        if len(registry)!=41 or len(set(order))!=41:raise ValueError('execution frame drift')
        path=evidence/'EXECUTION_QUESTION_REGISTRY.json';save(path,{'questions':registry,'no_answers_strata_families_or_source_notes':True})
        code=list(HERE.glob('*.py'))+list((HERE.parent/'r002').glob('*.py'))+list((HERE.parent/'r001').glob('*.py'))
        code+=list((ROOT/'implementation/cp1_reference/r002').glob('*.py'))
        code+=[scientific.VALIDATOR,scientific.MAJORITY,contracts.NORMALIZER,live_transport.PROVIDER_SOURCE,live_transport.METADATA_SOURCE,
               ROOT/'implementation/natural_rgb_first_formal_cluster/r001/retrieval_adapter.py']
        bindings=inventory(code)
        draft=load_json(ROOT/'outputs/cp1_preparation/20261102_r001/RUN_MANIFEST_DRAFT_r002.json')
        final={'version':'cp1-v26-run-manifest-final-r003','created_utc':datetime.now(timezone.utc).isoformat(),
               'authority_sha256':file_hash(OUT/'AUTHORITY_AND_SCHEDULE.json'),
               'final_selection_reference_seal_sha256':file_hash(OUT/'FINAL_SELECTION_REFERENCE_SEAL.json'),
               'planned_observations':41,'planned_U':21,'planned_H':20,'planned_slots_per_question':3,
               'T0_utc':'2026-10-03T07:18:08.027012Z','condition_id':'N','replicate_id':'cp1_first',
               'code_bindings':bindings,'execution_registry':{'path':str(path),'sha256':file_hash(path)},
               'provider_probe':{'path':str(probe_path),'sha256':file_hash(probe_path)},
               'accepted_role_artifacts':draft['accepted_role_artifacts'],'natural_retrieval_identity':draft['natural_retrieval_identity'],
               'corpus':{'path':str(CORPUS),'sha256':file_hash(CORPUS)},
               'provider_models':live_transport.MODELS,'transport':'fixed HTTPS OpenRouter path, OpenAI only, metadata enabled, no implicit retries',
               'budget_caps_usd':{'question':'1.00','global':'20.00','soft_warning':'10.00'},
               'max_attempts_per_question':18,'max_attempts_per_logical_call':2,'later_stage_authorized':False,
               'scientific_status':'execution configuration only; actual human annotation and final estimands remain separate'}
        final['natural_retrieval_identity']=dict(final['natural_retrieval_identity'],candidate_specific_retrieval_performed=False)
        manifest_path=evidence/'RUN_MANIFEST_FINAL.json';save(manifest_path,final)
        gate_path=evidence/'ACTUAL_ENTRY_GATE.json'
        save(gate_path,{'passed':True,'created_utc':datetime.now(timezone.utc).isoformat(),
             'run_manifest_sha256':file_hash(manifest_path),'external_provider_identity_validated':True,
             'provider_probe_sha256':file_hash(probe_path),'clean_directory_gate_sha256':file_hash(evidence/'CLEAN_ROLE_DIRECTORY_GATE.json'),
             'fresh_distinct_role_identities':9,'actual_denied_access_probes':True,'temporary_probe_rights_revoked':True,
             'role_contract_and_accepted_wire_receipts':10,'ordinary_process_rejected':True,'frozen_synthetic_retrieval_passed':True,
             'real_question_dispatch_count':0,'candidate_specific_retrieval_count':0,
             'per_question_gate_required_again_before_every_real_question':True})
        policy={'phase':'REAL_CP1_BATCH','authority_sha256':final['authority_sha256'],
                'final_reference_selection_seal_sha256':final['final_selection_reference_seal_sha256'],
                'code_bindings':bindings,'run_manifest_path':str(manifest_path),'run_manifest_sha256':file_hash(manifest_path),
                'actual_gate_report_path':str(gate_path),'actual_gate_report_sha256':file_hash(gate_path)}
        save(evidence/'ACTIVATION_POLICY.json',policy);validate_phase(policy,'REAL_CP1_BATCH')
        print(json.dumps({'passed':True,'policy':str(evidence/'ACTIVATION_POLICY.json'),'real_observations_started':False}),flush=True)
        return 0
    except Exception as exc:
        save(evidence/'ACTIVATION_BLOCKED.json',{'passed':False,'error':type(exc).__name__,'reason':str(exc),
             'real_question_dispatch_count':0,'candidate_specific_retrieval_count':0})
        print(json.dumps({'passed':False,'evidence':str(evidence),'reason':str(exc)}),flush=True)
        return 2


if __name__=='__main__':sys.exit(main())
