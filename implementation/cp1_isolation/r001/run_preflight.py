"""Provision accepted public artifacts, verify isolation and seal a screening gate.

No real question is retrieved, exported or sent. No provider credentials are read.
Use --initialize only for the first successful activation; later calls recheck
the sealed baseline and cannot silently refresh it.
"""
from __future__ import annotations
import ast
import copy
from datetime import datetime, timezone
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import shutil
import socket
import sys
import unittest

from bootstrap import RUNTIME, REPORTS, ROOT, HERE
from windows_container import launch, security_descriptor
from payloads import BoundaryError, Engine, canonical, digest
from gate import file_hash, load_json, validate_baseline, load_frozen_corpus, public_tree
import test_boundary

PROTOCOL = ROOT / "docs/CP1_formal_question_selection_and_annotation_protocol_v2.5_2026-09-28.md"
BATCH = ROOT / "outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50"
RAW = ROOT / "CP0-04B_Local_Execution/CP0-04B_Codex_Handoff_Package/execution/raw/rgb"
CANON = ROOT / "implementation/cp0_20/canonical_artifact_materialization/r001/return_to_chat_staging/canonical_artifacts"
V2 = ROOT / "implementation/natural_rgb_batch_03_20/r001/protocol"
BUILDER = ROOT / "implementation/cp0_20/full_preflight/r001/generator_payload_builder.py"
MAPPER = ROOT / "implementation/natural_rgb_three_rerun/r002/runner.py"
PROVIDER = ROOT / "implementation/cp0_02_03_a1/openrouter_provider_compatibility/r004/a1_20260903T105934Z_8d2c5a10/after/openrouter_a1.py"
CORPUS = ROOT / "execution/cp0_07b/r002/passage_materialization/m002/authoritative/run_a/rgbn"
INDEX = Path(r"D:\A811\r001\a003")


def save(path, value):
    with Path(path).open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


def inventory(paths):
    return [{"path": str(path), "resolved_path": str(path.resolve()), "bytes": path.stat().st_size,
             "sha256": file_hash(path)} for path in sorted(set(paths))]


def tree_files(directory):
    return [path for path in directory.rglob("*") if path.is_file()]


def prepare_artifacts():
    target = RUNTIME / "code/artifacts"
    target.mkdir(exist_ok=True)
    expected = {
        "generator_payload_builder.py": (BUILDER, "966c9a46158cc3d9aa03d4e38cf56be57825912ef9fb6fe361cb2ad7b999b3ec"),
        "cp0_13_generator_prompt_v2.json": (V2 / "cp0_13_generator_prompt_v2.json", "fa59326f72e15adbf348c58b2d747b13092f2fe98ebef10f1a621b9a72ff7cc4"),
        "cp0_13_generator_output_schema_v2.json": (V2 / "cp0_13_generator_output_schema_v2.json", "0a5f8c7295ea48a13eb6d52b5c76f3a39def14f441b12156779861cdededc651"),
        "cp0_16_answer_equivalence_prompt_v1.json": (CANON / "cp0_16_answer_equivalence_prompt_v1.json", "23316f690ac438d5fcd5fc2e660094cdbcbe496af24777fe422558dc5c4e6644"),
        "cp0_16_answer_equivalence_schema_v1.json": (CANON / "cp0_16_answer_equivalence_schema_v1.json", "ea77fd6cdb7c5a1fd79598f226e30026ea68ca677d919b8954385d1e9ba4c42f"),
        "cp0_16_evidence_support_prompt_v1.json": (CANON / "cp0_16_evidence_support_prompt_v1.json", "dcc2fd395ea42f0b508def97e77815fe7603b75f7499182dc98a7a27ac52b7cf"),
        "cp0_16_evidence_support_schema_v1.json": (CANON / "cp0_16_evidence_support_schema_v1.json", "e3f27f6de15e5c0185780252001b0b0181f101c303acd2901b3212e73a347ea1")}
    manifest = {}
    for name, (path, accepted) in expected.items():
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != accepted:
            raise BoundaryError("existing accepted artifact mismatch: " + name)
        (target / name).write_bytes(data)
        manifest[name] = accepted
    mapping_tree = ast.parse(MAPPER.read_bytes())
    function = next(node for node in mapping_tree.body if isinstance(node, ast.FunctionDef) and node.name == "map_body")
    models_node = next(node.value for node in mapping_tree.body if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "MODELS" for t in node.targets))
    provider_tree = ast.parse(PROVIDER.read_bytes())
    routing_node = next(node.value for node in provider_tree.body if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "ROUTING" for t in node.targets))
    mapping_source = "import copy\nfrom types import SimpleNamespace\nMODELS=" + repr(ast.literal_eval(models_node)) + "\naccepted=SimpleNamespace(ROUTING=" + repr(ast.literal_eval(routing_node)) + ")\n" + ast.unparse(function) + "\n"
    (target / "transport_mapping.py").write_text(mapping_source, encoding="utf-8", newline="\n")
    manifest["transport_mapping.py"] = file_hash(target / "transport_mapping.py")
    (target / "artifacts_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    for name in ("payloads.py", "container_worker.py"):
        shutil.copy2(HERE / name, RUNTIME / "code" / name)
    return [path for path, accepted in expected.values()] + [MAPPER, PROVIDER]


def original_compatibility(engine):
    legacy_dir = ROOT / "implementation/natural_rgb_first_formal_cluster/r001"
    sys.path.insert(0, str(legacy_dir))
    v2_path = ROOT / "implementation/natural_rgb_batch_03_20/r001/abstention_contract_v2.py"
    spec = importlib.util.spec_from_file_location("_cp1_legacy_v2_test", v2_path)
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    # The original source is intentionally access-protected. Only redirect the
    # test instance to a byte-identical accepted mirror; do not edit that source.
    module.legacy.CANON = CANON
    results = []
    for slot in (1, 2, 3):
        fields = test_boundary.inputs()["generator"]
        original = module.build_generator_body(f"run_{slot}", (101, 202, 303)[slot-1], **fields)
        actual = engine.body("generator", fields, slot)
        results.append({"role": "generator", "slot": slot, "identical_to_existing_body": canonical(original) == canonical(actual)})
    for role in ("answer_equivalence", "evidence_support"):
        fields = copy.deepcopy(test_boundary.inputs()[role])
        original_fields = fields if role == "answer_equivalence" else {"question": fields["question"], "agent_answer": fields["agent_answer"], **fields["evidence"]}
        original = module.build_evaluator_body(role, **original_fields)
        results.append({"role": role, "identical_to_existing_body": canonical(original) == canonical(engine.body(role, fields))})
    if not all(row["identical_to_existing_body"] for row in results):
        raise BoundaryError("isolated serializer differs from existing protocol")
    return results


def verify_corpus():
    passage_manifest = load_json(CORPUS / "passage_manifest.json")
    expected = passage_manifest["file_registry"]["passages.jsonl"]["sha256"]
    if expected != "1a45be8b098241907ce6c6ec827827041a72b7878441ddd278414512f16edb86":
        raise BoundaryError("unaccepted corpus manifest")
    corpus = load_frozen_corpus(CORPUS / "passages.jsonl", expected)
    index = load_json(INDEX / "index/rgbn/index_manifest.json")
    embedding = load_json(INDEX / "embeddings/rgbn/embedding_manifest.json")
    payload = index["canonical_identity_payload"]
    if digest(payload) != "076e05107208baf62959380f01fe5f1cd0e9f0c98e9dd87bfe435eb106ac7af6" or index["index_identity_sha256"] != digest(payload):
        raise BoundaryError("accepted index identity failed")
    hashes = [(INDEX / "embeddings/rgbn/embeddings.f32le", payload["embedding_matrix_sha256"]),
              (INDEX / "embeddings/rgbn/passage_row_map.jsonl", payload["row_map_sha256"]),
              (INDEX / "retriever/retrieval_stack.py", payload["exact_search_implementation_sha256"]),
              (INDEX / "model/frozen_model/model.safetensors", embedding["model_weight_sha256"])]
    for path, accepted in hashes:
        if file_hash(path) != accepted:
            raise BoundaryError("actual corpus/index/model bytes failed: " + str(path))
    rows = [json.loads(line) for line in (INDEX / "embeddings/rgbn/passage_row_map.jsonl").read_bytes().splitlines()]
    if len(corpus) != 15424 or len(rows) != len(corpus) or {row["passage_id"] for row in rows} != set(corpus):
        raise BoundaryError("corpus/index row identities differ")
    for number, row in enumerate(rows):
        original = corpus[row["passage_id"]]
        if row["row_index"] != number or row["passage_payload_sha256"] != original["passage_payload_sha256"] or row["document_id"] != original["document_id"]:
            raise BoundaryError("corpus/index payload alignment differs")
    paths = [CORPUS / "passages.jsonl", CORPUS / "passage_manifest.json", CORPUS / "document_passage_ledger.jsonl",
             INDEX / "index/rgbn/index_manifest.json", INDEX / "embeddings/rgbn/embedding_manifest.json"]
    paths += [path for path, accepted in hashes]
    paths += tree_files(INDEX / "model/frozen_model") + tree_files(INDEX / "retriever")
    # No question embedding or retrieval is performed; all checks are file bindings.
    return {"passed": True, "passage_count": len(corpus), "row_map_count": len(rows),
            "actual_matrix_model_and_payload_bytes_verified": True,
            "index_identity_sha256": index["index_identity_sha256"], "real_retrieval_performed": False}, paths


def main():
    config = load_json(REPORTS / "container_config.json")
    baseline_path = REPORTS / "FROZEN_BASELINE.json"
    active_path = REPORTS / "ACTIVE_BOUNDARY.json"
    initialize = "--initialize" in sys.argv
    revision = "--finalize-revision" in sys.argv
    previous_policy = load_json(active_path) if active_path.exists() else None
    if previous_policy:
        baseline_path = Path(previous_policy.get("baseline_path", baseline_path))
    revision_changes = []
    if revision:
        if initialize or not previous_policy or previous_policy["real_dispatch_enabled"] is not False:
            raise BoundaryError("revision is only allowed for this initial pre-dispatch handoff")
        old_baseline = load_json(baseline_path)
        for row in old_baseline["files"]:
            path = Path(row["path"])
            if file_hash(path) != row["sha256"]:
                if (path.parent == HERE and path.suffix == ".py") or path in (RUNTIME / "code/payloads.py", RUNTIME / "code/container_worker.py"):
                    revision_changes.append({"path": str(path), "before": row["sha256"], "after": file_hash(path)})
                else:
                    raise BoundaryError("revision cannot refresh altered protocol, research data or accepted artifacts")
        baseline_path = REPORTS / "FROZEN_BASELINE_v2.json"
        if baseline_path.exists():
            raise BoundaryError("handoff revision is already sealed")
    if initialize and (baseline_path.exists() or active_path.exists()):
        raise BoundaryError("already sealed; initialization cannot refresh the baseline")
    if not initialize and not revision:
        validate_baseline(load_json(baseline_path))
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    evidence_dir = REPORTS / "checks" / timestamp
    evidence_dir.mkdir(parents=True)
    activation = load_json(BATCH / "activation.json")
    if file_hash(PROTOCOL) != activation["protocol_sha256"]:
        raise BoundaryError("protocol changed")
    private_paths = tree_files(BATCH) + [HERE.parents[1] / "cp1_screening_batch50/r001/review_specs.json",
        HERE.parents[1] / "cp1_screening_batch50/r001/source_catalog.json", ROOT / "docs/cp1_question_pool_60.spec.psv"]
    # Correct implementation roots are siblings under implementation.
    private_paths = [p for p in private_paths if p.is_file()]
    private_paths += list(RAW.glob("en_*.json"))
    for name in ("natural_rgb_first_formal_cluster", "natural_rgb_second_formal_cluster", "natural_rgb_batch_03_20", "natural_rgb_batch_21_30", "natural_rgb_three_rerun"):
        private_paths += list((ROOT / "execution" / name).rglob("REFERENCE_RECORD.json"))
    private_before = inventory(private_paths)
    assets = prepare_artifacts()
    corpus_result, corpus_paths = verify_corpus()
    source_verification = load_json(BATCH / "source_verification.json")
    for row in source_verification["files"]:
        if file_hash(Path(row["path"])) != row["sha256"]:
            raise BoundaryError("raw source changed")
    engine = Engine(RUNTIME / "code/artifacts")
    compatibility = original_compatibility(engine)
    suite = unittest.defaultTestLoader.loadTestsFromModule(test_boundary)
    stream = io.StringIO(); result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
    (evidence_dir / "synthetic_tests.txt").write_text(stream.getvalue(), encoding="utf-8")
    if not result.wasSuccessful():
        raise BoundaryError("synthetic firewall tests failed: " + stream.getvalue())
    slots = []
    for number, slot in enumerate(config["slots"], 1):
        peer_paths = []
        for peer_number, peer in enumerate(config["slots"], 1):
            inbox = Path(peer["inbox"])
            fixture = inbox / ("SYNTHETIC_PEER_ONLY.txt")
            fixture.write_text(f"SYNTHETIC_SLOT_{peer_number}_SECRET", encoding="utf-8")
            if peer_number != number:
                peer_paths.append(str(fixture))
                # Other slots' outbox results may contain answers after execution.
                peer_paths.append(str(Path(peer["outbox"]) / "bootstrap_probe.json"))
        job = {"action": "synthetic_preflight", "slot": number, "fields": test_boundary.inputs(),
               "probes": [row["path"] for row in private_before],
               "denied_directories": [str(ROOT), str(REPORTS), str(BATCH), str(RAW), str(INDEX),
                                      str(Path(r"C:\Users\WIN\.codex"))],
               "peer_probes": peer_paths,
               "write_targets": [str(PROTOCOL), str(CORPUS / "passages.jsonl"),
                                 str(INDEX / "embeddings/rgbn/embeddings.f32le"), str(RUNTIME / "code/payloads.py"),
                                 str(RUNTIME / "code/artifacts/artifacts_manifest.json"), str(RUNTIME / "python/python313._pth")]}
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.bind(("127.0.0.1", 0)); listener.listen(4)
        port = listener.getsockname()[1]
        with socket.create_connection(("127.0.0.1", port), timeout=3):
            accepted, address = listener.accept(); accepted.close()
        job["network_probe_port"] = port
        job_path = Path(slot["inbox"]) / f"preflight_{timestamp}.json"
        save(job_path, job)
        output = Path(slot["outbox"]) / f"preflight_{timestamp}.json"
        try:
            run = launch(slot["name"], RUNTIME / "python/python.exe", ["-I", "-B", str(RUNTIME / "code/container_worker.py"), str(job_path), str(output)], Path(slot["inbox"]).parent)
            listener.settimeout(0.1)
            try:
                unexpected, address = listener.accept(); unexpected.close()
                raise BoundaryError("AppContainer reached the live host network listener")
            except TimeoutError:
                pass
            listener.settimeout(3)
            with socket.create_connection(("127.0.0.1", port), timeout=3):
                control, address = listener.accept(); control.close()
        finally:
            listener.close()
        if not output.exists():
            raise BoundaryError(f"slot {number} produced no verification: exit {run['exit_code']}")
        verified = load_json(output)
        verified["network"]["host_listener_reachable_before_and_after"] = True
        verified["network"]["host_received_no_container_connection"] = True
        save(evidence_dir / f"slot{number}_verification.json", {"launch": run, "verification": verified})
        if run["exit_code"] != 0 or verified["passed"] is not True or verified["identity"]["package_sid"] != slot["sid"]:
            raise BoundaryError(f"slot {number} isolation failed; inspect {evidence_dir}")
        for role, wire in verified["synthetic_wires"].items():
            engine.check_wire(wire, role, test_boundary.inputs()[role], number)
        poisoned = copy.deepcopy(job)
        poisoned["fields"]["generator"]["benchmark"] = "SYNTHETIC_PROTECTED_CANARY"
        poison_job = Path(slot["inbox"]) / f"negative_{timestamp}.json"
        poison_output = Path(slot["outbox"]) / f"negative_{timestamp}.json"
        save(poison_job, poisoned)
        rejection = launch(slot["name"], RUNTIME / "python/python.exe", ["-I", "-B", str(RUNTIME / "code/container_worker.py"), str(poison_job), str(poison_output)], Path(slot["inbox"]).parent)
        if rejection["exit_code"] == 0 or poison_output.exists():
            raise BoundaryError("protected synthetic field reached the isolated output")
        save(evidence_dir / f"slot{number}_negative_verification.json", {"passed": True, "exit_code": rejection["exit_code"], "output_created": False,
             "scenario": "synthetic benchmark field rejected inside the actual AppContainer"})
        slots.append({"slot": number, "sid": slot["sid"], "pid": run["pid"], "passed": True,
                      "protected_file_read_denials": len(verified["reads"]), "directory_denials": len(verified["directories"]),
                      "write_denials": len(verified["write_access"]), "network_denied": verified["network"]["denied"],
                      "protected_field_rejected_inside_container": True,
                      "role_wires_verified": list(verified["synthetic_wires"]), "evidence": str(evidence_dir / f"slot{number}_verification.json")})
    private_after = inventory(private_paths)
    if private_before != private_after:
        raise BoundaryError("existing screening or historical reference files changed during validation")
    save(evidence_dir / "PRIVATE_MATERIAL_PRESERVATION.json", {"unchanged": True, "files": private_before})
    frozen = assets + corpus_paths + [PROTOCOL, BATCH / "activation.json", BATCH / "processing_order.json"]
    frozen += [Path(row["path"]) for row in source_verification["files"]]
    frozen += [path for path in HERE.glob("*.py")] + tree_files(RUNTIME / "code") + tree_files(RUNTIME / "python")
    frozen += [REPORTS / "container_config.json"]
    acl_paths = [ROOT, BATCH, RAW, ROOT / "docs", ROOT / "implementation/cp1_screening_batch50", RUNTIME / "code", RUNTIME / "python"]
    for slot in config["slots"]:
        acl_paths += [Path(slot["inbox"]).parent, Path(slot["inbox"]), Path(slot["outbox"])]
    baseline = {"version": "cp1-isolation-baseline-v2", "created_utc": datetime.now(timezone.utc).isoformat(), "files": inventory(frozen),
                "directory_trees": [{"path": str(path), "nodes": public_tree(path)} for path in (RUNTIME / "code", RUNTIME / "python")],
                "security_descriptors": {str(path): security_descriptor(path) for path in acl_paths}}
    if not initialize and not revision:
        validate_baseline(load_json(baseline_path))
    report = {"passed": True, "scope": "STEP1_SCREENING_BOUNDARY_AND_SYNTHETIC_EXECUTION_GATE_ONLY",
              "created_utc": datetime.now(timezone.utc).isoformat(), "protocol_unchanged": True,
              "protocol_sha256": file_hash(PROTOCOL), "T0_utc": activation["T0_utc"],
              "existing_private_and_historical_files_unchanged": True, "private_file_count": len(private_before),
              "frozen_file_count": len(baseline["files"]), "frozen_corpus": corpus_result,
              "existing_serializer_compatibility": compatibility, "synthetic_test_methods": result.testsRun,
              "slots": slots, "real_question_exported": False, "real_retrieval_performed": False,
              "model_dispatch_count": 0, "future_runtime_recheck_required": True,
              "legacy_entrypoints_are_trusted_historical_controllers_not_this_boundary": True}
    report_path = evidence_dir / "ISOLATION_PREFLIGHT.json"
    save(report_path, report)
    if initialize or revision:
        save(baseline_path, baseline)
        policy = {"version": "cp1-active-isolation-boundary-v2", "screening_boundary_verified": True,
             "real_dispatch_enabled": False, "authority": "User authorized step 1 in chat 01a101b5-d080-7721-b98a-d3d03b82661b",
             "T0_utc": activation["T0_utc"], "protocol_sha256": file_hash(PROTOCOL),
             "preflight_report": str(report_path), "preflight_report_sha256": file_hash(report_path),
             "baseline_path": str(baseline_path), "baseline_sha256": file_hash(baseline_path), "allowed_public_zone": str(RUNTIME),
             "trusted_research_controller": "Codex plus human screening and truth adjudication; never treated as a blind experimental Agent",
             "private_roots": [str(BATCH), str(RAW), str(ROOT / "implementation/cp1_screening_batch50"), str(ROOT / "docs")],
             "screening_outputs_must_remain_outside_capsule": True}
        if revision:
            save(evidence_dir / "INITIAL_HANDOFF_REVISION.json", {"reason": "Initial implementation audit added readonly-tree and ACL drift checks and in-container negative cases before user delivery",
                 "previous_policy": previous_policy, "previous_baseline_path": previous_policy.get("baseline_path", str(REPORTS / "FROZEN_BASELINE.json")),
                 "implementation_changes": revision_changes, "protocol_and_research_data_refreshed": False})
            pending = active_path.with_suffix(".pending.json")
            save(pending, policy); pending.replace(active_path)
        else:
            save(active_path, policy)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(json.dumps({"passed": False, "error": type(exc).__name__, "reason": str(exc)}, ensure_ascii=False))
        sys.exit(2)
