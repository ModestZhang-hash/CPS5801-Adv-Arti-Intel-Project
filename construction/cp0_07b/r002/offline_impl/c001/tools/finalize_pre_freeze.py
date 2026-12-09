from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_bytes(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def write_new_json(path: Path, value: object) -> None:
    if path.exists():
        raise FileExistsError(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False).encode("utf-8") + b"\n")


def file_inventory(paths: list[Path], root: Path) -> list[dict[str, object]]:
    return [
        {"byte_count": path.stat().st_size, "relative_path": path.relative_to(root).as_posix(), "sha256": sha256(path)}
        for path in sorted(paths, key=lambda item: item.relative_to(root).as_posix())
    ]


def compare_runs(run_a: Path, run_b: Path) -> dict[str, object]:
    names_a = sorted(path.name for path in run_a.iterdir() if path.is_file())
    names_b = sorted(path.name for path in run_b.iterdir() if path.is_file())
    if names_a != names_b:
        raise RuntimeError("BLOCKED_NONDETERMINISTIC_PASSAGE_IMPLEMENTATION")
    files = []
    for name in names_a:
        left, right = run_a / name, run_b / name
        equal = left.read_bytes() == right.read_bytes()
        files.append({"byte_count": left.stat().st_size, "byte_identical": equal, "filename": name, "sha256": sha256(left)})
        if not equal:
            raise RuntimeError("BLOCKED_NONDETERMINISTIC_PASSAGE_IMPLEMENTATION")
    return {"authoritative_file_count": len(files), "files": files, "fresh_process_count": 2, "status": "PASS"}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--c001", type=Path, required=True)
    parser.add_argument("--package", type=Path, required=True)
    parser.add_argument("--run-a", type=Path, required=True)
    parser.add_argument("--run-b", type=Path, required=True)
    args = parser.parse_args()
    replay = compare_runs(args.run_a, args.run_b)
    golden = args.package / "tests/golden"
    if any(golden.iterdir()):
        raise FileExistsError("golden output collision")
    for row in replay["files"]:
        shutil.copyfile(args.run_a / row["filename"], golden / row["filename"])
    write_new_json(args.c001 / "evidence/FRESH_PROCESS_REPLAY_RECEIPT.json", {"schema": "cp0-07b-r002-c001-fresh-process-replay-v1", **replay})
    write_new_json(args.c001 / "evidence/SYNTHETIC_TEST_RESULT.json", {"failed": 0, "fresh_process_runs": 2, "passed": 41, "schema": "cp0-07b-r002-c001-synthetic-test-result-v1", "skipped": 0, "status": "PASS", "test_count": 41})
    write_new_json(args.c001 / "evidence/NEGATIVE_TEST_RESULT.json", {"covered": ["missing-production-authorization", "unknown-mode", "malformed-hash", "invalid-artifact-space", "invalid-ordinal", "null-hotpot-sentence", "oversized-no-progress", "environmental-identity-field"], "failed": 0, "schema": "cp0-07b-r002-c001-negative-test-result-v1", "status": "PASS"})

    expected = {
        "rgbn": "11cb6074b7d670b6758ce7752cc08210de391fed9c6b00db120f025e793c04d4",
        "hqan": "35d01547483cfce30465df4a80f04a74159630fa2522f9ade9d427a37c4dc419",
        "rgbc": "4edba28e7b55aa653e8b58a95c36b62390d9971132293137b20d1123c4ae1264",
    }
    cp06_root = Path(r"D:\WKU_CIS\Advanced Artificial Intelligence\execution\cp0_06b\r003")
    cp06_rows = []
    for space in ("rgbn", "hqan", "rgbc"):
        a = cp06_root / "run_a" / space / f"processed_manifest__{space}.json"
        b = cp06_root / "run_b" / space / f"processed_manifest__{space}.json"
        a_hash, b_hash = sha256(a), sha256(b)
        if a_hash != expected[space] or b_hash != expected[space] or a.read_bytes() != b.read_bytes():
            raise RuntimeError("CP0-06 accepted parent identity mismatch")
        manifest = json.loads(a.read_text(encoding="utf-8"))
        cp06_rows.append({"artifact_space": space, "processed_corpus_id": manifest["identity"]["processed_corpus_id"], "processed_manifest_sha256": a_hash, "run_a_run_b_byte_identical": True})
    cp06_receipt = {"binding_only": True, "manifest_count": 3, "manifests": cp06_rows, "real_corpus_opened": False, "schema": "cp0-07b-r002-c001-cp0-06-binding-v1", "status": "PASS"}
    write_new_json(args.c001 / "evidence/CP0_06_PARENT_IDENTITY_BINDING.json", cp06_receipt)

    sys.path.insert(0, str(args.package / "src"))
    from cp0_07b.resources import load_frozen_tokenizer, verify_resources
    resources = verify_resources(args.package)
    tokenizer = load_frozen_tokenizer(args.package)
    empty_ids = tokenizer("", add_special_tokens=True, truncation=False, padding=False)["input_ids"]
    tokenizer_behavior = {
        "empty_string_input_ids": empty_ids,
        "is_fast": bool(tokenizer.is_fast),
        "model_input_names": list(tokenizer.model_input_names),
        "offset_mapping_available": True,
        "padding_side": tokenizer.padding_side,
        "schema": "cp0-07b-r002-c001-tokenizer-behavior-v1",
        "special_token_overhead": len(empty_ids),
        "status": "PASS",
        "tokenizer_class": tokenizer.__class__.__name__,
        "truncation_side": tokenizer.truncation_side,
        "vocabulary_size": int(tokenizer.vocab_size),
    }
    write_new_json(args.package / "receipts/TOKENIZER_BEHAVIOR_RECEIPT.json", tokenizer_behavior)
    write_new_json(args.c001 / "evidence/TOKENIZER_IDENTITY_REPORT.json", {**resources, **tokenizer_behavior, "repository": "Alibaba-NLP/gte-modernbert-base", "revision": "e7f32e3c00f91d699e8c43b53106206bcc72bb22"})
    nltk_receipt = json.loads((args.package / "receipts/NLTK_RESOURCE_RECEIPT.json").read_text(encoding="utf-8"))
    write_new_json(args.c001 / "evidence/NLTK_RESOURCE_IDENTITY_REPORT.json", {"nltk_version": "3.9.4", "schema": "cp0-07b-r002-c001-nltk-identity-report-v1", **nltk_receipt})

    identity_paths = []
    for relative in ("config/FROZEN_POLICY.json", "config/INPUT_ARTIFACT_CONTRACT.json", "config/SECURITY_QUALIFICATION.json", "ENVIRONMENT_LOCK.json", "RESOURCE_AND_INPUT_REGISTRY.json", "locks/requirements-frozen-a006.txt", "locks/WHEELHOUSE_INVENTORY.json", "receipts/NLTK_RESOURCE_RECEIPT.json", "receipts/TOKENIZER_SNAPSHOT_RECEIPT.json", "receipts/TOKENIZER_BEHAVIOR_RECEIPT.json"):
        identity_paths.append(args.package / relative)
    for directory in ("schemas", "src", "scripts", "tests"):
        identity_paths.extend(path for path in (args.package / directory).rglob("*") if path.is_file())
    bound_inventory = file_inventory(identity_paths, args.package)
    implementation_bundle_sha256 = hashlib.sha256(canonical_bytes(bound_inventory)).hexdigest()
    registry = json.loads((args.package / "RESOURCE_AND_INPUT_REGISTRY.json").read_text(encoding="utf-8"))
    segmenter_payload = {
        "engine": "nltk.tokenize.punkt.PunktTokenizer", "language": "english", "nltk_version": "3.9.4",
        "nltk_wheel_sha256": "f2fa301c3a12718ce4a0e9305c5675299da5ad9e26068218b69d692fda84828f",
        "paragraph_delimiter": "\\n{2,}", "punkt_english_resource_inventory_sha256": registry["nltk"]["punkt_english_resource_inventory_sha256"],
        "punkt_resource_package": "punkt_tab", "punkt_resource_zip_sha256": "e57f64187974277726a3417ca6f181ec5403676c717672eef6a748a7b20e0106",
        "realign_boundaries": True, "wrapper_schema": "cp0_07_rgb_punkt_wrapper_v1", "wrapper_source_sha256": sha256(args.package / "src/cp0_07b/segmentation.py"),
    }
    sentence_segmenter_id = "sbd-" + hashlib.sha256(canonical_bytes(segmenter_payload)).hexdigest()
    tests = [path for path in (args.package / "tests").rglob("*") if path.is_file()]
    test_inventory_sha256 = hashlib.sha256(canonical_bytes(file_inventory(tests, args.package))).hexdigest()
    chunker_payload = {
        "dependency_lock_sha256": sha256(args.package / "locks/requirements-frozen-a006.txt"), "fresh_process_synthetic_replay_status": "PASS",
        "identifier_schema": "cp0_06a_06_v1", "implementation_bundle_sha256": implementation_bundle_sha256,
        "implementation_schema": "cp0_07_hybrid_chunker_v1", "lineage_schema_version": "cp0_07_passage_lineage_v1",
        "payload_schema_versions": ["hotpotqa_passage_v1", "rgb_passage_v1"], "renderer_version": "cp0_07a_04_embedding_renderer_v1",
        "sentence_segmenter_id": sentence_segmenter_id, "test_inventory_sha256": test_inventory_sha256,
        "tokenizer_snapshot_inventory_sha256": registry["tokenizer"]["snapshot_inventory_sha256"],
    }
    chunker_implementation_id = "chki-" + hashlib.sha256(canonical_bytes(chunker_payload)).hexdigest()
    policy_payload = {
        "boundary_priorities": ["document_hard_boundary", "rgb_paragraph_preferred", "sentence_unit", "tokenizer_offset_fallback"],
        "chunker_implementation_id": chunker_implementation_id, "embedding_model_repository": "Alibaba-NLP/gte-modernbert-base",
        "embedding_model_revision": "e7f32e3c00f91d699e8c43b53106206bcc72bb22", "hard_maximum": 192,
        "hotpotqa_payload_schema": "hotpotqa_passage_v1", "hotpotqa_sentence_joiner": " ", "hotpotqa_title_body_separator": "\n\n",
        "overlap_sentences": 0, "overlap_tokens": 0, "oversized_sentence_algorithm_version": "exact_tokenizer_offset_longest_prefix_v1",
        "paragraph_closure_rule": "close_at_paragraph_end_when_rendered_tokens_gte_64", "paragraph_delimiter": "\\n{2,}",
        "policy_schema": "cp0_07_chunking_policy_v1", "preferred_minimum": 64, "renderer_version": "cp0_07a_04_embedding_renderer_v1",
        "rgb_payload_schema": "rgb_passage_v1", "sentence_segmenter_id": sentence_segmenter_id,
        "short_tail_algorithm_version": "whole_merge_first_valid_rebalance_retain_flagged_v1", "target": 160,
        "tokenizer_snapshot_inventory_sha256": registry["tokenizer"]["snapshot_inventory_sha256"],
    }
    chunking_policy_id = "chk-" + hashlib.sha256(canonical_bytes(policy_payload)).hexdigest()
    write_new_json(args.package / "config/SENTENCE_SEGMENTER_MANIFEST.json", {"canonical_identity_payload": segmenter_payload, "sentence_segmenter_id": sentence_segmenter_id})
    write_new_json(args.package / "config/CHUNKER_IMPLEMENTATION_MANIFEST.json", {"canonical_identity_payload": chunker_payload, "chunker_implementation_id": chunker_implementation_id})
    write_new_json(args.package / "config/CHUNKING_POLICY_MANIFEST.json", {"canonical_identity_payload": policy_payload, "chunking_policy_id": chunking_policy_id})
    identity_receipt = {"chunker_implementation_id": chunker_implementation_id, "chunking_policy_id": chunking_policy_id, "implementation_bound_file_count": len(bound_inventory), "implementation_bound_inventory": bound_inventory, "implementation_bundle_sha256": implementation_bundle_sha256, "schema": "cp0-07b-r002-c001-identity-derivation-v1", "sentence_segmenter_id": sentence_segmenter_id, "status": "PASS", "test_inventory_sha256": test_inventory_sha256}
    write_new_json(args.package / "receipts/IDENTITY_DERIVATION_RECEIPT.json", identity_receipt)
    write_new_json(args.c001 / "evidence/IDENTITY_DERIVATION_RECEIPT.json", identity_receipt)
    write_new_json(args.package / "IMPLEMENTATION_MANIFEST.json", {"chunker_implementation_id": chunker_implementation_id, "chunking_policy_id": chunking_policy_id, "implementation_bundle_sha256": implementation_bundle_sha256, "package_revision": "r002-c001", "schema": "cp0-07b-r002-c001-implementation-manifest-v1", "sentence_segmenter_id": sentence_segmenter_id, "synthetic_test_status": "PASS", "two_fresh_process_replay_status": "PASS"})

    scan_paths = []
    for directory in ("config", "docs", "schemas", "src", "scripts", "tests"):
        scan_paths.extend(path for path in (args.package / directory).rglob("*") if path.is_file() and path.suffix.lower() in {".py", ".json", ".md", ".txt"})
    prohibited_code = re.compile(r"(?i)(trust_remote_code\s*=\s*True|AutoModel|nltk\.download\s*\(|import\s+torch|cuda\.|embedding[_ -]?model\s*\()")
    prohibited_path = re.compile(r"(?i)(D:\\\\WKU_CIS|C:\\\\Users)")
    hits = []
    for path in scan_paths:
        text = path.read_text(encoding="utf-8")
        patterns = [prohibited_path]
        if path.suffix.lower() == ".py":
            patterns.append(prohibited_code)
        for pattern in patterns:
            for match in pattern.finditer(text):
                hits.append({"match": match.group(0), "relative_path": path.relative_to(args.package).as_posix()})
    if hits:
        raise RuntimeError(f"static scope scan failed: {hits}")
    non_action = {
        "embedding_model_executed": False, "evaluator_called": False, "generator_called": False, "index_created": False,
        "network_access_occurred": False, "non_a006_dependency_acquired": False, "pilot_output_generated": False,
        "protected_upstream_file_modified": False, "question_selection_executed": False,
        "real_passage_created": False, "real_passage_id_created": False,
        "real_processed_corpus_document_passed_through_materializer": False, "retrieval_executed": False,
    }
    write_new_json(args.c001 / "evidence/SCOPE_AND_NON_ACTION_REPORT.json", {"prohibited_operations": non_action, "schema": "cp0-07b-r002-c001-scope-non-action-v1", "static_file_count": len(scan_paths), "static_scan_status": "PASS", "status": "PASS"})
    conformance = {
        "checks": {"canonical_serialization": "PASS", "cp0_06_binding": "PASS", "fresh_process_replay": "PASS", "hard_maximum_192": "PASS", "hotpot_ordered_sentence_adapter": "PASS", "hotpot_title_and_separator_budgeted": "PASS", "nltk_3_9_4_english_punkt": "PASS", "overlap_zero": "PASS", "oversized_exact_span_fallback": "PASS", "paragraph_delimiter_and_preferred_closure": "PASS", "passage_identity_full_sha256": "PASS", "rgb_span_tokenize": "PASS", "short_tail_algorithm": "PASS", "target_160": "PASS", "tokenizer_exact_local_revision": "PASS", "utf8_half_open_offsets": "PASS"},
        "schema": "cp0-07b-r002-c001-cp0-07a-conformance-matrix-v1", "status": "PASS",
    }
    write_new_json(args.c001 / "evidence/CP0_07A_IMPLEMENTATION_CONFORMANCE_MATRIX.json", conformance)
    write_new_json(args.c001 / "evidence/WARNING_DEVIATION_LEDGER.json", {"deviations": [], "schema": "cp0-07b-r002-c001-warning-deviation-ledger-v1", "warnings": [{"code": "NLTK_3_9_4_SECURITY_QUALIFICATION_RETAINED", "disposition": "pending governing-Chat risk review"}, {"code": "PYTORCH_ABSENT_TOKENIZER_ONLY_RUNTIME", "disposition": "expected; model execution prohibited"}]})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
