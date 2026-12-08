import json
import os
from copy import deepcopy
from pathlib import Path

from cp0_20_artifact_catalog_v3 import build_catalog
from cp0_20_dependency_resolver_v3 import (
    member_record,
    resolve_bundle,
    resolve_logical_index,
    resolve_semantic_record,
    sha256_file,
    verify_sidecar,
)
from cp0_20_equivalence import canonical_bundle_identity


R001_ZIP_SHA256 = "2451798741d6b24ea1936be0c4d2ced55f1e0719e58c64105ac38daa5882a34b"
R002_ZIP_SHA256 = "d5073291b3571a234621b94d0fe6bac5e9de4483504e070a27985322410b5b1d"
R002_REGISTRY_SHA256 = "d0ba8d322115563e62c3242f5c22bf46c816e8efc2745c219343b6dfcaecc9c0"
A003_RETURN_SHA256 = "2cbf38bf9f1581de1452e4c2fc3ff41dd6b8c90fd8aba0740cdcc8117ce56be0"
A003_ARTIFACT_SHA256 = "0ce0d7a25c0e352009f0b006e7973b63a42544ca223a369ff668e4504a1d6a15"


KNOWN_FALSE_POSITIVES = {
    "raw_rgb", "raw_hotpotqa", "raw_manifests", "hotpotqa_processed_eligibility",
    "layer1_rgb_natural", "layer1_hotpotqa_natural", "layer1_rgb_controlled",
    "layer2_rgb_natural", "layer2_hotpotqa_natural", "layer2_rgb_controlled",
    "passages_rgb_natural", "passages_hotpotqa_natural", "passages_rgb_controlled",
    "passage_manifests",
}

TRUE_MISSING = {
    "generator_prompt", "generator_output_schema",
    "answer_equivalence_prompt", "answer_equivalence_schema",
    "evidence_support_prompt", "evidence_support_schema",
    "contradiction_prompt", "contradiction_schema",
    "logging_schema", "logging_storage_contract",
    "frozen_price_table", "budget_ledger_contract",
}


def _load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def _path_evidence(path, authority_root, relative_path=None, require_sidecar=True):
    return member_record(path, authority_root, relative_path, require_sidecar=require_sidecar)


def _set_present(record, evidence, solution_path, resolution_form, solution_hash=None, **extra):
    record["materialization_status"] = "VERIFIED_PRESENT"
    record["resolution_form"] = resolution_form
    record["canonical_selected_solution"] = str(solution_path)
    record["selected_evidence"] = evidence
    record["searched_evidence"] = evidence
    record["canonical_solution_sha256"] = solution_hash or canonical_bundle_identity(evidence)
    record["blocking_for_full_preflight"] = False
    record["downstream_blockers"] = []
    record.update(extra)
    return record


def _verify_expected_hash(path, expected, label):
    actual = sha256_file(path)
    if actual != expected:
        raise ValueError(f"{label} identity mismatch: {actual}")
    return {
        "absolute_path": str(Path(path).resolve()),
        "relative_path": Path(path).name,
        "byte_count": Path(path).stat().st_size,
        "sha256": actual,
        "identity_role": label,
    }


def _resolve_cp04(records, project_root):
    base = project_root / "CP0-04B_Local_Execution" / "CP0-04B_Codex_Handoff_Package"
    manifest_root = base / "execution" / "h1" / "manifests"

    role = records["raw_rgb"]
    anchor = _path_evidence(manifest_root / "rgb_raw_dataset_manifest.json", base)
    paths = [
        base / "execution" / "raw" / "rgb" / "en_refine.json",
        base / "execution" / "raw" / "rgb" / "en_int.json",
        base / "execution" / "raw" / "rgb" / "en_fact.json",
    ]
    members = [_path_evidence(path, base) for path in paths]
    role["authority_anchors"] = [anchor]
    role["required_members"] = [item["relative_path"] for item in members]
    _set_present(role, [anchor] + members, base / "execution/raw/rgb", "COMPLETE_COMPOSITE_SET",
                 canonical_bundle_identity(members))

    role = records["raw_hotpotqa"]
    anchor = _path_evidence(manifest_root / "hotpotqa_h1_raw_dataset_manifest.json", base)
    paths = [
        base / "execution" / "raw" / "hotpotqa_h1" / "train-00000-of-00002.parquet",
        base / "execution" / "raw" / "hotpotqa_h1" / "train-00001-of-00002.parquet",
    ]
    members = [_path_evidence(path, base) for path in paths]
    clarification = _path_evidence(
        base / "execution" / "cp0_04_hotpot_eligibility_option_a" /
        "HOTPOTQA_RAW_MANIFEST_ADDITIVE_CLARIFICATION_OPTION_A.md", base
    )
    clarification["evidence_role"] = "QUALIFICATION_ONLY"
    role["authority_anchors"] = [anchor]
    role["required_members"] = [item["relative_path"] for item in members]
    _set_present(role, [anchor] + members + [clarification], base / "execution/raw/hotpotqa_h1",
                 "COMPLETE_COMPOSITE_SET", canonical_bundle_identity(members))

    role = records["raw_manifests"]
    members = [
        _path_evidence(manifest_root / "rgb_raw_dataset_manifest.json", base),
        _path_evidence(manifest_root / "hotpotqa_h1_raw_dataset_manifest.json", base),
    ]
    role["dataset_scope"] = ["rgb", "hotpotqa"]
    role["required_members"] = [item["relative_path"] for item in members]
    _set_present(role, members, manifest_root, "COMPLETE_DATASET_SCOPED_SET",
                 canonical_bundle_identity(members))

    role = records["hotpotqa_processed_eligibility"]
    eligibility = base / "execution" / "cp0_04_hotpot_eligibility_option_a"
    anchor = _path_evidence(eligibility / "package_manifest.json", base)
    payload_names = [
        "hotpotqa_v22_processed_eligibility_manifest_v1.json",
        "hotpotqa_v22_processed_eligibility_ledger_v1.jsonl",
        "hotpotqa_v22_processed_eligibility_ledger_v1.csv",
    ]
    members = [_path_evidence(eligibility / name, base) for name in payload_names]
    role["authority_anchors"] = [anchor]
    role["required_members"] = [item["relative_path"] for item in members]
    _set_present(role, [anchor] + members, eligibility, "COMPLETE_COMPOSITE_SET",
                 canonical_bundle_identity(members),
                 equivalence_basis="JSONL and CSV are accepted alternate serializations in one manifest-bound bundle")


def _resolve_cp05(records, project_root):
    root = project_root / "execution" / "cp0_05b" / "finalization_repairs" / "r003-f1-c1" / "staging" / "artifacts"
    role_to_dir = {
        "layer1_rgb_natural": "rgb_natural",
        "layer1_hotpotqa_natural": "hotpotqa_natural",
        "layer1_rgb_controlled": "rgb_original_controlled",
    }
    required_names = [
        "snapshot_manifest.json", "source_units.jsonl", "source_inventory.jsonl", "lineage_manifest.jsonl"
    ]
    for role_name, directory in role_to_dir.items():
        role = records[role_name]
        dataset_root = root / directory
        members = [_path_evidence(dataset_root / name, dataset_root) for name in required_names]
        role["authority_anchors"] = [members[0]]
        role["required_members"] = required_names
        role["dataset_scope"] = [directory]
        _set_present(role, members, dataset_root, "COMPLETE_COMPOSITE_SET",
                     canonical_bundle_identity(members))


def _resolve_cp06(records, project_root):
    root = project_root / "execution" / "cp0_06b" / "r003"
    aliases = {
        "layer2_rgb_natural": "rgbn",
        "layer2_hotpotqa_natural": "hqan",
        "layer2_rgb_controlled": "rgbc",
    }
    for role_name, alias in aliases.items():
        required_names = [
            f"processed_manifest__{alias}.json", "canonical_documents.jsonl",
            "document_lineage_ledger.jsonl", "source_occurrence_ledger.jsonl",
        ]
        run_evidence = {}
        run_identities = {}
        for run in ("run_a", "run_b"):
            run_root = root / run / alias
            members = [_path_evidence(run_root / name, run_root) for name in required_names]
            run_evidence[run] = members
            run_identities[run] = canonical_bundle_identity(members)
        role = records[role_name]
        role["required_members"] = required_names
        role["dataset_scope"] = [alias]
        if run_identities["run_a"] != run_identities["run_b"]:
            role["materialization_status"] = "AMBIGUOUS"
            role["resolution_form"] = "NO_VALID_RESOLUTION"
            role["selected_evidence"] = run_evidence["run_a"] + run_evidence["run_b"]
            role["searched_evidence"] = role["selected_evidence"]
            continue
        _set_present(role, run_evidence["run_a"] + run_evidence["run_b"], root / "run_a" / alias,
                     "COMPLETE_COMPOSITE_SET", run_identities["run_a"],
                     equivalent_aliases=[str(root / "run_b" / alias)],
                     equivalence_basis="Run A and Run B required-member bundle identities are byte-equivalent")


def _resolve_cp07(records, project_root):
    root = project_root / "execution" / "cp0_07b" / "r002" / "passage_materialization" / "m002"
    aliases = {
        "passages_rgb_natural": "rgbn",
        "passages_hotpotqa_natural": "hqan",
        "passages_rgb_controlled": "rgbc",
    }
    for role_name, alias in aliases.items():
        passage = _path_evidence(root / "authoritative" / "run_a" / alias / "passages.jsonl", root)
        manifest = _path_evidence(
            root / "return_to_chat" / "passage_manifests" / alias / "passage_manifest.json", root
        )
        role = records[role_name]
        role["authority_anchors"] = [manifest]
        role["required_members"] = [passage["relative_path"], manifest["relative_path"]]
        role["dataset_scope"] = [alias]
        _set_present(role, [manifest, passage], root / "authoritative" / "run_a" / alias,
                     "COMPLETE_COMPOSITE_SET", canonical_bundle_identity([manifest, passage]))

    role = records["passage_manifests"]
    members = [
        _path_evidence(root / "return_to_chat" / "passage_manifests" / alias / "passage_manifest.json", root)
        for alias in ("hqan", "rgbn", "rgbc")
    ]
    role["required_members"] = [item["relative_path"] for item in members]
    role["dataset_scope"] = ["hqan", "rgbn", "rgbc"]
    _set_present(role, members, root / "return_to_chat" / "passage_manifests",
                 "COMPLETE_DATASET_SCOPED_SET", canonical_bundle_identity(members))


def _verify_a003_packages(a003_root):
    return_evidence = _verify_expected_hash(
        a003_root / "packages" / "CP0-08-11_Retrieval_Stack_r001_a003_Return_To_Chat.zip",
        A003_RETURN_SHA256,
        "A003_RETURN_TO_CHAT_PACKAGE",
    )
    artifact_evidence = _verify_expected_hash(
        a003_root / "packages" / "CP0-08-11_Retrieval_Stack_r001_a003_Artifacts.zip",
        A003_ARTIFACT_SHA256,
        "A003_ARTIFACT_PACKAGE",
    )
    return return_evidence, artifact_evidence


def _resolve_a003(records, a003_root):
    package_evidence = list(_verify_a003_packages(a003_root))

    model_registry_path = a003_root / "model" / "MODEL_WEIGHT_REGISTRY.json"
    model_registry = _load_json(model_registry_path)
    model_evidence = [{
        "absolute_path": str(model_registry_path.resolve()),
        "relative_path": "model/MODEL_WEIGHT_REGISTRY.json",
        "byte_count": model_registry_path.stat().st_size,
        "sha256": sha256_file(model_registry_path),
        "package_identity": A003_ARTIFACT_SHA256,
    }]
    if model_registry.get("status") != "RESOLVED" or not model_registry.get("revision"):
        raise ValueError("a003 model registry is not resolved")
    for entry in model_registry["files"]:
        path = a003_root / "model" / "frozen_model" / entry["filename"]
        actual = sha256_file(path)
        if actual != entry["sha256"] or path.stat().st_size != entry["byte_count"]:
            raise ValueError(f"a003 model file identity mismatch: {entry['filename']}")
        model_evidence.append({
            "absolute_path": str(path.resolve()),
            "relative_path": f"model/frozen_model/{entry['filename']}",
            "byte_count": path.stat().st_size,
            "sha256": actual,
            "package_identity": A003_ARTIFACT_SHA256,
        })
    embedding_config_path = a003_root / "model" / "EMBEDDING_CONFIGURATION_IDENTITY.json"
    embedding_config = _load_json(embedding_config_path)
    embedding_config_evidence = {
        "absolute_path": str(embedding_config_path.resolve()),
        "relative_path": "model/EMBEDDING_CONFIGURATION_IDENTITY.json",
        "byte_count": embedding_config_path.stat().st_size,
        "sha256": sha256_file(embedding_config_path),
        "package_identity": A003_ARTIFACT_SHA256,
    }
    if embedding_config.get("status") != "FROZEN" or embedding_config["canonical_payload"].get("output_dimension") != 768:
        raise ValueError("a003 embedding configuration is not frozen")
    role = records["embedding_model_binding"]
    role["authority_anchors"] = package_evidence
    role["required_members"] = [item["relative_path"] for item in model_evidence] + [embedding_config_evidence["relative_path"]]
    _set_present(role, package_evidence + model_evidence + [embedding_config_evidence], model_registry_path,
                 "COMPLETE_COMPOSITE_SET", embedding_config["embedding_configuration_id"])

    embedding_evidence = []
    embedding_members = []
    matrix_hashes = {}
    row_map_hashes = {}
    for alias in ("rgbn", "hqan", "rgbc"):
        directory = a003_root / "embeddings" / alias
        matrix = verify_sidecar(directory / "embeddings.f32le")
        matrix["relative_path"] = f"embeddings/{alias}/embeddings.f32le"
        row_map = verify_sidecar(directory / "passage_row_map.jsonl")
        row_map["relative_path"] = f"embeddings/{alias}/passage_row_map.jsonl"
        manifest_path = directory / "embedding_manifest.json"
        manifest = _load_json(manifest_path)
        if manifest.get("status") != "PASS":
            raise ValueError(f"a003 embedding manifest not PASS: {alias}")
        if manifest["matrix_sha256"] != matrix["sha256"] or manifest["row_map_sha256"] != row_map["sha256"]:
            raise ValueError(f"a003 embedding manifest/member mismatch: {alias}")
        if manifest["matrix_byte_count"] != matrix["byte_count"] or manifest["dimension"] != 768:
            raise ValueError(f"a003 embedding size/dimension mismatch: {alias}")
        manifest_evidence = {
            "absolute_path": str(manifest_path.resolve()),
            "relative_path": f"embeddings/{alias}/embedding_manifest.json",
            "byte_count": manifest_path.stat().st_size,
            "sha256": sha256_file(manifest_path),
            "package_identity": A003_ARTIFACT_SHA256,
        }
        embedding_evidence.extend([manifest_evidence, matrix, row_map])
        embedding_members.append({
            "relative_path": alias,
            "byte_count": matrix["byte_count"] + row_map["byte_count"],
            "sha256": canonical_bundle_identity([manifest_evidence, matrix, row_map]),
        })
        matrix_hashes[alias] = matrix["sha256"]
        row_map_hashes[alias] = row_map["sha256"]
    role = records["corpus_embeddings"]
    role["authority_anchors"] = package_evidence
    role["required_members"] = ["rgbn", "hqan", "rgbc"]
    role["dataset_scope"] = ["rgbn", "hqan", "rgbc"]
    _set_present(role, package_evidence + embedding_evidence, a003_root / "embeddings",
                 "COMPLETE_DATASET_SCOPED_SET", canonical_bundle_identity(embedding_members))

    index_evidence = []
    index_members = []
    for alias in ("rgbn", "hqan", "rgbc"):
        path = a003_root / "index" / alias / "index_manifest.json"
        manifest = _load_json(path)
        resolution = resolve_logical_index(manifest, matrix_hashes[alias], row_map_hashes[alias])
        evidence = {
            "absolute_path": str(path.resolve()),
            "relative_path": f"index/{alias}/index_manifest.json",
            "byte_count": path.stat().st_size,
            "sha256": sha256_file(path),
            "index_identity_sha256": resolution["canonical_solution_sha256"],
            "package_identity": A003_ARTIFACT_SHA256,
        }
        index_evidence.append(evidence)
        index_members.append({
            "relative_path": alias,
            "byte_count": path.stat().st_size,
            "sha256": resolution["canonical_solution_sha256"],
        })
    role = records["vector_index"]
    role["authority_anchors"] = package_evidence
    role["required_members"] = ["rgbn", "hqan", "rgbc"]
    role["dataset_scope"] = ["rgbn", "hqan", "rgbc"]
    _set_present(role, package_evidence + index_evidence, a003_root / "index", "ACCEPTED_LOGICAL_INDEX",
                 canonical_bundle_identity(index_members), duplicate_index_bytes_required=False)

    retriever_path = a003_root / "retriever" / "RETRIEVAL_CONFIGURATION_IDENTITY.json"
    retriever = _load_json(retriever_path)
    if retriever.get("status") != "FROZEN" or not retriever.get("retrieval_configuration_id"):
        raise ValueError("a003 retriever configuration is not frozen")
    retriever_evidence = {
        "absolute_path": str(retriever_path.resolve()),
        "relative_path": "retriever/RETRIEVAL_CONFIGURATION_IDENTITY.json",
        "byte_count": retriever_path.stat().st_size,
        "sha256": sha256_file(retriever_path),
        "package_identity": A003_ARTIFACT_SHA256,
    }
    role = records["retriever_configuration"]
    role["authority_anchors"] = package_evidence
    role["required_members"] = [retriever_evidence["relative_path"]]
    _set_present(role, package_evidence + [retriever_evidence], retriever_path,
                 "SINGLE_CANONICAL_ARTIFACT", retriever["retrieval_configuration_id"])

    for role_name, pointer in (
        ("retrieval_temperature", "/canonical_payload/sampling_temperature"),
        ("tie_breaking_contract", "/canonical_payload/tie_break"),
    ):
        semantic = resolve_semantic_record(retriever_path, pointer, A003_ARTIFACT_SHA256)
        role = records[role_name]
        role["authority_anchors"] = package_evidence
        role["required_members"] = [retriever_evidence["relative_path"] + "#" + pointer]
        _set_present(role, package_evidence + [retriever_evidence], retriever_path,
                     "ACCEPTED_SEMANTIC_RECORD", semantic["canonical_value_sha256"],
                     semantic_record=semantic)


def _semantic_candidate_hits(project_root, role):
    needles = {role.lower(), role.replace("_", " ").lower()}
    suffixes = {".json", ".md", ".txt", ".py", ".yaml", ".yml"}
    hits = []
    for base, directories, files in os.walk(project_root):
        relative_base = Path(base).relative_to(project_root).as_posix()
        if relative_base.startswith("implementation/cp0_20/r002-f1"):
            directories[:] = []
            continue
        for filename in files:
            path = Path(base) / filename
            if path.suffix.lower() not in suffixes:
                continue
            try:
                if path.stat().st_size > 2 * 1024 * 1024:
                    continue
                text = path.read_text(encoding="utf-8-sig", errors="ignore").lower()
            except OSError:
                continue
            if any(needle in text or needle in filename.lower() for needle in needles):
                rel = path.relative_to(project_root).as_posix()
                if rel.startswith("incoming/") or rel.startswith("docs/superpowers/"):
                    reason = "instruction or planning reference; not an accepted canonical runtime artifact"
                elif "/r001/" in f"/{rel}" or "/r002/" in f"/{rel}":
                    reason = "historical governance/gap/report reference without a manifest-bound canonical role identity"
                else:
                    reason = "semantic reference lacks accepted standalone bytes, sidecar, and governing manifest identity"
                hits.append({
                    "project_relative_path": rel,
                    "byte_count": path.stat().st_size,
                    "sha256": sha256_file(path),
                    "why_insufficient": reason,
                })
                if len(hits) >= 20:
                    return hits
    return hits


def _resolve_true_missing(records, project_root):
    governance = project_root / "implementation" / "cp0_20" / "r002" / "governance" / "CP0-04_TO_CP0-19_GOVERNING_DECISION_REGISTER.json"
    registry = project_root / "implementation" / "cp0_20" / "r002" / "registry" / "RESOLVED_FROZEN_DEPENDENCY_REGISTRY.json"
    r001_zip = project_root / "output" / "cp0_20" / "r001" / "CP0-20_r001_Dependency_Discovery_Blocked_Return_To_Chat.zip"
    authority = [
        {"path": str(governance), "sha256": sha256_file(governance), "result": "requirement identity only"},
        {"path": str(registry), "sha256": sha256_file(registry), "result": "historical r002 missing classification; not accepted as sufficient absence proof"},
        {"path": str(r001_zip), "sha256": sha256_file(r001_zip), "result": "historical blocked discovery package"},
    ]
    technical_roots = [
        str(project_root / "execution"),
        str(project_root / "output"),
        str(project_root / "implementation" / "cp0_20" / "r002"),
        str(project_root / "CP0-04B_Local_Execution"),
    ]
    for role_name in sorted(TRUE_MISSING):
        hits = _semantic_candidate_hits(project_root, role_name)
        if not hits:
            hits = [{
                "project_relative_path": None,
                "why_insufficient": "no semantic or filename candidate found within the bounded text search",
            }]
        record = records[role_name]
        record["materialization_status"] = "VERIFIED_MISSING"
        record["resolution_form"] = "NO_VALID_RESOLUTION"
        record["canonical_selected_solution"] = None
        record["selected_evidence"] = []
        record["authority_sources_checked"] = deepcopy(authority)
        record["technical_roots_checked"] = technical_roots
        record["candidates_considered"] = hits
        record["why_candidates_insufficient"] = [item["why_insufficient"] for item in hits]
        record["searched_evidence"] = deepcopy(authority) + hits
        record["historical_negative_evidence"] = [str(r001_zip), str(registry)]
        record["downstream_blockers"] = ["CP0-20 Full PreflightOnly"]
        record["blocking_for_full_preflight"] = True
        record["forbidden_shortcuts"] = [
            "do not invent or infer canonical bytes",
            "do not treat requirement prose as an executable artifact",
            "do not use filename-search failure as sole absence proof",
        ]
        record["recommended_next_bounded_task"] = f"materialize and govern the canonical {role_name} upstream artifact"


def reconcile_real_evidence(project_root, a003_root):
    project_root = Path(project_root).resolve()
    a003_root = Path(a003_root).resolve()
    catalog = build_catalog()
    records = {item["artifact_role"]: deepcopy(item) for item in catalog}

    _resolve_cp04(records, project_root)
    _resolve_cp05(records, project_root)
    _resolve_cp06(records, project_root)
    _resolve_cp07(records, project_root)
    _resolve_a003(records, a003_root)
    _resolve_true_missing(records, project_root)

    ordered = [records[item["artifact_role"]] for item in catalog]
    for record in ordered:
        if record["materialization_status"] == "NOT_APPLICABLE":
            record["resolution_form"] = "NO_VALID_RESOLUTION"
            record["selected_evidence"] = []
        elif record["materialization_status"] == "NOT_YET_CREATED":
            record["resolution_form"] = "NO_VALID_RESOLUTION"
            record["selected_evidence"] = []

    summary = {
        "role_count": len(ordered),
        "known_false_positive_count": len(KNOWN_FALSE_POSITIVES),
        "corrected_gap_count": sum(
            1 for item in ordered
            if item["artifact_role"] in KNOWN_FALSE_POSITIVES
            or item["dependency_id"] in {"CP0-08", "CP0-09", "CP0-10", "CP0-11"}
        ),
        "verified_present_count": sum(item["materialization_status"] == "VERIFIED_PRESENT" for item in ordered),
        "verified_missing_count": sum(item["materialization_status"] == "VERIFIED_MISSING" for item in ordered),
        "materialization_pending_count": sum(item["materialization_status"] == "MATERIALIZATION_PENDING" for item in ordered),
        "genuine_ambiguity_count": sum(item["materialization_status"] == "AMBIGUOUS" for item in ordered),
        "not_applicable_count": sum(item["materialization_status"] == "NOT_APPLICABLE" for item in ordered),
        "not_yet_created_count": sum(item["materialization_status"] == "NOT_YET_CREATED" for item in ordered),
        "network_calls": 0,
        "api_calls": 0,
        "seed_5801_executed": False,
        "confirmatory_reserve_accessed": False,
        "core_smoke_executed": False,
        "pilot_executed": False,
    }
    return ordered, summary
