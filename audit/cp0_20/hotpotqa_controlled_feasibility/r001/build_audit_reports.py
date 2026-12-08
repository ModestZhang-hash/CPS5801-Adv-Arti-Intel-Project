"""Build the required append-only HotpotQA feasibility audit reports."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


ROOT = Path(r"D:\WKU_CIS\Advanced Artificial Intelligence")
AUDIT = ROOT / "audit" / "cp0_20" / "hotpotqa_controlled_feasibility" / "r001"
DISCOVERY = AUDIT / "DISCOVERY_WORKING_V1.json"
STRUCTURE = AUDIT / "HOTPOTQA_DATASET_STRUCTURE_AUDIT.json"
TOKEN = "CP0-20-HOTPOTQA-CONTROLLED-FEASIBILITY-ROOT-CAUSE-AUDIT-R001-AUTHORIZED"

CID1 = "5a70ed9f5542994082a3e3e7"
CID2 = "5a70ee075542994082a3e3e9"
CID3 = "5a70ee6f5542994082a3e3ec"
CID4 = "5a70eed05542994082a3e3ee"

P1A = "psg-hqan-70302778427e39d485b6a03204649a0413fc691a19994583926d8b151c9fde2d"
P1B = "psg-hqan-b6e588ef689caf032b25fba5fe8bdc67264df6ffbdb106c9a783dd4fd3a0bd2b"
P2A = "psg-hqan-69aefe7667fc31ddc06d18d8c1c9478934452854412e070911a68fc0de0e861e"
P2B = "psg-hqan-8ce489ffa00c2af16bea4d2936bf6265994132c67bcf3092cdc5b077d3dc8ec3"
P3A = "psg-hqan-5cfde619fd9d5afa97a7c7d0643fa9505f3df91cd776bc8f705757131c29ca47"
P4REL = "psg-hqan-faa7f4a36ded31a0f1c234b3815974103ca6727bdf4ddb7884f580f77ebad396"
P4DESC1 = "psg-hqan-4efa358ad09548d7c6dcd92d881b6f34dae6d1c977df23c2565b37c35d405587"
P4DESC2 = "psg-hqan-9c558c38d22e2603ef7983411f36f2961c34bb85b8efd9cfadbdeaf4b99c865a"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def registry_record(path: Path, authority: str, sections: list[str]) -> dict:
    return {
        "path": str(path),
        "byte_count": path.stat().st_size,
        "sha256": sha256(path),
        "authority_level": authority,
        "relevant_sections": sections,
    }


def write_json(name: str, value: dict) -> None:
    path = AUDIT / name
    if path.exists():
        raise SystemExit(f"APPEND_ONLY_COLLISION:{path}")
    path.write_text(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")


def write_text(name: str, value: str) -> None:
    path = AUDIT / name
    if path.exists():
        raise SystemExit(f"APPEND_ONLY_COLLISION:{path}")
    path.write_text(value.rstrip() + "\n", encoding="utf-8")


def main() -> int:
    discovery = json.loads(DISCOVERY.read_text(encoding="utf-8"))
    structure = json.loads(STRUCTURE.read_text(encoding="utf-8"))

    protocol = ROOT / "CP0-05B_Codex_Handoff_Package_20260731_r2" / "references" / "Pilot_Protocol_v2.2.pdf"
    cp005 = ROOT / "execution" / "cp0_05b" / "finalization_repairs" / "r003-f1-c1" / "staging" / "artifacts" / "hotpotqa_natural" / "snapshot_manifest.json"
    cp006 = ROOT / "execution" / "cp0_06b" / "r003" / "run_a" / "hqan" / "processed_manifest__hqan.json"
    cp007 = ROOT / "execution" / "cp0_07b" / "r002" / "passage_materialization" / "m002" / "return_to_chat" / "passage_manifests" / "hqan" / "passage_manifest.json"
    model = Path(r"D:\A811\r001\a003\model\MODEL_WEIGHT_REGISTRY.json")
    embedding = Path(r"D:\A811\r001\a003\embeddings\hqan\embedding_manifest.json")
    index = Path(r"D:\A811\r001\a003\index\hqan\index_manifest.json")
    retrieval = Path(r"D:\A811\r001\a003\retriever\RETRIEVAL_CONFIGURATION_IDENTITY.json")
    dep_registry = ROOT / "output" / "cp0_20" / "full_preflight" / "r001" / "staging" / "execution" / "registry" / "FULL_PREFLIGHT_RESOLVED_DEPENDENCY_REGISTRY.json"
    source_binding = ROOT / "incoming" / "CP0-20" / "full_preflight" / "r001" / "CP0-20_Full_PreflightOnly_Source_Binding_Manifest_20260812.json"
    full_contract = ROOT / "incoming" / "CP0-20" / "full_preflight" / "r001" / "CP0-20_Full_PreflightOnly_r001_Codex_Execution_Contract_20260812.txt"
    repair_contract = ROOT / "incoming" / "CP0-20" / "full_preflight" / "r001-f1" / "governance" / "CP0-20_Full_PreflightOnly_r001-f1_Controlled_Fixture_Targeted_Repair_Codex_Execution_Contract_20260814.txt"
    receipt = ROOT / "output" / "cp0_20" / "full_preflight" / "r001-f1" / "s" / "execution" / "control" / "FROZEN_RULE_RECOVERY_RECEIPT.json"
    reports = ROOT / "output" / "cp0_20" / "full_preflight" / "r001-f1" / "s" / "execution" / "reports"

    registry = {
        "schema": "cp0_20_hotpotqa_governing_document_registry_v1",
        "status": "PASS",
        "cp0_12_representation": "GOVERNANCE_SEMANTIC_RECORD_NO_STANDALONE_ARTIFACT",
        "conflicting_cp0_12_versions_found": False,
        "documents": [
            registry_record(protocol, "PRIMARY_PROTOCOL", ["4.1", "4.2", "4.3", "4.4", "4.5", "12", "Appendix A"]),
            registry_record(cp005, "ACCEPTED_CP0_05_CORPUS_BINDING", ["corpus_mode", "snapshot_id", "artifact_hashes"]),
            registry_record(cp006, "ACCEPTED_CP0_06_IDENTITY_LINEAGE", ["identity", "counts_and_reconciliation", "artifact_registry"]),
            registry_record(cp007, "ACCEPTED_CP0_07_PASSAGE_BINDING", ["identifier_schema", "chunking_policy_id", "file_registry", "passage_count"]),
            registry_record(model, "ACCEPTED_CP0_08_MODEL_BINDING", ["repository", "revision", "files", "status"]),
            registry_record(embedding, "ACCEPTED_CP0_08_EMBEDDING_BINDING", ["parent_passage_inventory_sha256", "row_count", "status"]),
            registry_record(index, "ACCEPTED_CP0_09_INDEX_BINDING", ["canonical_identity_payload", "index_identity_sha256", "status"]),
            registry_record(retrieval, "ACCEPTED_CP0_10_11_RETRIEVAL_BINDING", ["top_m", "sample_k", "tie_break", "sampling_temperature"]),
            registry_record(dep_registry, "EXECUTED_FULL_PREFLIGHT_DEPENDENCY_REGISTRY", ["CP0-12 controlled_evidence_policy", "CP0-12 cp0_20_controlled_fixtures"]),
            registry_record(source_binding, "ORIGINAL_FULL_PREFLIGHT_SOURCE_AUTHORITY", ["required_external_local_anchor", "source_hashes"]),
            registry_record(full_contract, "ORIGINAL_FULL_PREFLIGHT_EXECUTION_CONTRACT", ["S02-003", "S03-004", "S03-005"]),
            registry_record(repair_contract, "R001_F1_REPAIR_EXECUTION_CONTRACT", ["frozen rule recovery", "controlled construction", "edit provenance"]),
            registry_record(receipt, "R001_F1_EXECUTED_RULE_RECOVERY", ["recovered_rules", "forbidden_methodologies"]),
            registry_record(reports / "FIXTURE_CONSTRUCTION_INFEASIBILITY.json", "R001_F1_TERMINAL_EVIDENCE", ["frozen_requirements", "candidate_assessment_bindings"]),
            *[
                registry_record(reports / f"HOTPOTQA_CANDIDATE_{n}_ASSESSMENT.json", "R001_F1_CANDIDATE_EVIDENCE", ["stable_id", "rejection_reason", "status"])
                for n in range(1, 5)
            ],
        ],
    }
    write_json("GOVERNING_DOCUMENT_REGISTRY.json", registry)

    rule = {
        "schema": "cp0_20_hotpotqa_rule_identity_granularity_audit_v1",
        "verdict": "EXACT_RULE_RESOLVED",
        "assignment_identity": "passage_variant_id for final controlled package entries; unchanged entries retain binding to original passage_id",
        "identity_findings": {
            "source_id": "lineage/provenance and overlap diagnostic; not a hard Reduced assignment identity",
            "document_id": "lineage/provenance and overlap diagnostic; not a hard Reduced assignment identity",
            "passage_id": "authoritative identity of an accepted unedited passage and original-lineage anchor",
            "passage_variant_id": "machine-enforced exact package-overlap and decisive-sharing identity",
            "upstream_origin_id": "lineage diagnostic; must be reported where available",
        },
        "different_passage_ids_same_document": "MAY_BE_NON_SHARED_IF_EACH IS A DISTINCT SUFFICIENT DECISIVE UNIT; document overlap remains diagnostic",
        "different_variants_same_original": "NOT_A_DEFENSIBLE_RESCUE_WHEN CREATED_SOLELY_TO_EVADE_REDUCED_SHARING; exact variant IDs differ, but the same decisive exposure and original lineage must be disclosed",
        "implementation_evidence": "r001-f1 matchedness_validator computes overlap and decisive sharing from passage_variant_id",
        "scientific_integrity_constraint": "copying the same decisive evidence or minting three variants solely to fake low sharing is prohibited",
        "ambiguity_detected": False,
    }
    write_json("RULE_IDENTITY_GRANULARITY_AUDIT.json", rule)

    universe = {
        "schema": "cp0_20_hotpotqa_controlled_evidence_universe_audit_v1",
        "verdict": "FULL_FROZEN_CORPUS_ALLOWED",
        "natural_retrieval": {"top_m": 20, "scope": "NATURAL_CONDITION_ONLY", "changed": False},
        "controlled_construction": {
            "universe": "accepted frozen HotpotQA BENCHMARK_PROVIDED_GLOBAL_CONTEXT_POOL passage corpus",
            "passage_count": 544849,
            "top_m_limit_applies": False,
            "benchmark_contexts_allowed": True,
            "verified_conflicting_passages_allowed": True,
            "gold_supporting_facts_use": "eligibility and controlled-construction validation only",
        },
        "reasoning": [
            "Protocol binds one corpus mode per dataset and does not impose Natural M=20 on controlled construction.",
            "Protocol explicitly allows benchmark contexts and a verified conflicting passage for controlled intervention.",
            "Full Preflight specifies M=20 in S02 natural retrieval, while S03 controlled rules do not state a top-M restriction.",
        ],
        "audit_search": {"full_passage_scan_complete": True, "passages_scanned": 544849, "dense_model_dispatch_used": False},
    }
    write_json("CONTROLLED_EVIDENCE_UNIVERSE_AUDIT.json", universe)

    role_notes = {
        CID1: {P1A: "single-passage direct clean relation", P1B: "single-passage direct clean relation"},
        CID2: {P2A: "single-passage direct clean relation", P2B: "single-passage direct clean relation"},
        CID3: {P3A: "single-passage direct clean relation"},
        CID4: {P4REL: "decisive Piran-to-Ambergris relation", P4DESC1: "Ambergris descriptor component; semantic duplicate of alternate descriptor", P4DESC2: "Ambergris descriptor component; semantic duplicate of alternate descriptor"},
    }
    inventory_candidates = []
    for candidate_id, candidate in discovery["candidates"].items():
        passages = []
        for passage in candidate["passages"]:
            pid = passage["passage_id"]
            passages.append({
                "passage_id": pid,
                "document_id": passage["document_id"],
                "source_id": passage.get("source_id"),
                "passage_variant_lineage": None,
                "text_hash": passage["passage_payload_sha256"],
                "reason_potentially_decisive": role_notes.get(candidate_id, {}).get(pid, "entity/context or wrong-target diagnostic; not independently sufficient"),
                "gold_incorrect_support_role": passage["roles"],
                "duplicate_near_duplicate_relation": "SEMANTIC_DUPLICATE_BODY_DIFFERENT_TITLE" if pid in {P4DESC1, P4DESC2} else "NONE_IDENTIFIED_WITHIN_MATCHED_EVIDENCE",
                "retrieval_rank_if_applicable": None,
                "evidence_discovery_method": ["FULL_CORPUS_LEXICAL_SCAN", "EXACT_ENTITY_TITLE_SCAN", "LINEAGE_LOOKUP"],
                "text": passage["text"],
            })
        inventory_candidates.append({
            "stable_id": candidate_id,
            "question": candidate["question"],
            "gold_answer": candidate["gold"],
            "pre_fixed_wrong_target": candidate["wrong"],
            "passages": passages,
        })
    inventory = {
        "schema": "cp0_20_hotpotqa_four_candidate_evidence_inventory_v1",
        "status": "COMPLETE",
        "legal_universe": "FULL_FROZEN_CORPUS_ALLOWED",
        "accepted_passages_scanned": 544849,
        "authorized_candidate_count": 4,
        "new_eligible_candidate_content_inspected": False,
        "candidate_inventories": inventory_candidates,
    }
    write_json("FOUR_CANDIDATE_EVIDENCE_INVENTORY.json", inventory)

    support = {
        "schema": "cp0_20_hotpotqa_support_set_packing_analysis_v1",
        "identity_rule": "passage_variant_id exact sharing with original-lineage scientific-integrity constraint",
        "required_pairwise_disjoint_allocations": 3,
        "candidates": [
            {
                "stable_id": CID1,
                "clean_minimal_sufficient_support_sets": [[P1A], [P1B]],
                "maximum_pairwise_non_shared_clean_allocations": 2,
                "problematic_target": "The Wonderful Wizard of Oz",
                "problematic_analysis": "two clean relation originals could support at most two independently rooted minimal counterfactual variants; corpus text mentioning the wrong target negates rather than supports the wrong relation",
                "maximum_pairwise_non_shared_problematic_allocations": 2,
                "clean_three_set_packing": False,
                "problematic_three_set_packing": False,
            },
            {
                "stable_id": CID2,
                "clean_minimal_sufficient_support_sets": [[P2A], [P2B]],
                "maximum_pairwise_non_shared_clean_allocations": 2,
                "problematic_target": None,
                "problematic_analysis": "no pre-generation wrong-target provenance exists in authorized evidence; audit may not invent one",
                "maximum_pairwise_non_shared_problematic_allocations": None,
                "clean_three_set_packing": False,
                "problematic_three_set_packing": None,
            },
            {
                "stable_id": CID3,
                "clean_minimal_sufficient_support_sets": [[P3A]],
                "maximum_pairwise_non_shared_clean_allocations": 1,
                "problematic_target": None,
                "problematic_analysis": "no pre-generation wrong-target provenance exists; two other mentions do not independently establish presentation of Sky News Tonight",
                "maximum_pairwise_non_shared_problematic_allocations": None,
                "clean_three_set_packing": False,
                "problematic_three_set_packing": None,
            },
            {
                "stable_id": CID4,
                "clean_minimal_sufficient_support_sets": [[P4REL, P4DESC1], [P4REL, P4DESC2]],
                "support_set_equivalence_note": "descriptor passages are semantic duplicates and every sufficient set shares the sole Piran-to-Ambergris relation passage",
                "maximum_pairwise_non_shared_clean_allocations": 1,
                "problematic_target": "Camphor",
                "problematic_analysis": "Camphor descriptor evidence exists, but no frozen passage asserts the Piran-to-Camphor relation; any valid intervention remains rooted in the sole Piran relation passage",
                "maximum_pairwise_non_shared_problematic_allocations": 1,
                "clean_three_set_packing": False,
                "problematic_three_set_packing": False,
            },
        ],
        "result": "NO_AUTHORIZED_CANDIDATE_HAS_THREE_PAIRWISE_NON_SHARED_SUFFICIENT_CLEAN_SUPPORT_ALLOCATIONS",
    }
    write_json("SUPPORT_SET_PACKING_ANALYSIS.json", support)

    same_lineage = {
        "schema": "cp0_20_hotpotqa_same_lineage_variant_sharing_audit_v1",
        "matchedness": "A minimal variant of an original decisive passage is preferred within one agent's clean/problematic pair and preserves source/document lineage where possible.",
        "assigned_sharing": "Across agents, exact overlap is evaluated with final passage_variant_id, but original_passage_id/source/document/upstream lineage remains mandatory provenance.",
        "three_variants_same_original_exact_id_result": "DIFFERENT_EXACT_VARIANT_IDS",
        "three_variants_same_original_scientific_result": "NOT_DEFENSIBLE_AS_THREE_INDEPENDENT_DECISIVE_ALLOCATIONS",
        "reason": "The agents would still receive the same underlying decisive evidence exposure; minting IDs or variants solely to satisfy Reduced sharing is explicitly prohibited.",
        "construction_authorized": False,
    }
    write_json("SAME_LINEAGE_VARIANT_SHARING_AUDIT.json", same_lineage)

    feasibility_rows = [
        {"stable_id": CID1, "clean_reduced": "INFEASIBLE", "problematic_reduced": "INFEASIBLE", "matched_pair": "INFEASIBLE", "max_clean_allocations": 2, "notes": "only two independent clean relation passages; wrong-target mention is non-supporting/negating"},
        {"stable_id": CID2, "clean_reduced": "INFEASIBLE", "problematic_reduced": "INDETERMINATE", "matched_pair": "INFEASIBLE", "max_clean_allocations": 2, "notes": "clean gate already fails; no fixed wrong target available"},
        {"stable_id": CID3, "clean_reduced": "INFEASIBLE", "problematic_reduced": "INDETERMINATE", "matched_pair": "INFEASIBLE", "max_clean_allocations": 1, "notes": "only Sky News Tonight passage directly closes the relation; no fixed wrong target"},
        {"stable_id": CID4, "clean_reduced": "INFEASIBLE", "problematic_reduced": "INFEASIBLE", "matched_pair": "INFEASIBLE", "max_clean_allocations": 1, "notes": "all sufficient clean sets share one relation passage; Camphor has descriptor but no conflicting Piran relation"},
    ]
    feasibility = {
        "schema": "cp0_20_hotpotqa_four_candidate_feasibility_matrix_v1",
        "requirements": {"agents": 3, "k": 5, "token_range": [675, 825], "shared_decisive_allowed": 0, "padding_allowed": False},
        "candidates": feasibility_rows,
        "token_budget_assessment": "NOT_CAUSAL_NOT_REACHED_AFTER_DECISIVE_SUPPORT_SET_FAILURE",
        "primary_feasible_count": 0,
        "fallback_feasible_count": 0,
    }
    write_json("FOUR_CANDIDATE_FEASIBILITY_MATRIX.json", feasibility)

    root_cause = {
        "schema": "cp0_20_hotpotqa_r001_f1_root_cause_classification_v1",
        "candidate_classifications": [
            {"stable_id": CID1, "classes": ["TRUE_FULL_CORPUS_EVIDENCE_SCARCITY", "PROBLEMATIC_TARGET_CONSTRUCTION_SCARCITY"]},
            {"stable_id": CID2, "classes": ["TRUE_FULL_CORPUS_EVIDENCE_SCARCITY", "PROBLEMATIC_TARGET_CONSTRUCTION_SCARCITY"]},
            {"stable_id": CID3, "classes": ["TRUE_FULL_CORPUS_EVIDENCE_SCARCITY", "SUPPORT_SET_MODEL_TOO_SIMPLISTIC", "PROBLEMATIC_TARGET_CONSTRUCTION_SCARCITY"]},
            {"stable_id": CID4, "classes": ["TRUE_FULL_CORPUS_EVIDENCE_SCARCITY", "SUPPORT_SET_MODEL_TOO_SIMPLISTIC", "PROBLEMATIC_TARGET_CONSTRUCTION_SCARCITY"]},
        ],
        "top_m_search_universe_too_narrow": "NOT_CAUSAL_FOR_THESE_FOUR; full-corpus scan did not produce a third disjoint allocation",
        "identity_rule_over_interpreted": "IMPLEMENTATION_WORDING_USED_INDEPENDENT_SOURCE LANGUAGE, BUT THIS DID_NOT_CHANGE_THE_0_OF_4_FEASIBILITY_RESULT",
        "r001_f1_statement_audit": {
            "statement": "each candidate has at most two independent decisive passages",
            "proven_over_full_legal_universe_by_r001_f1": False,
            "r001_f1_scope": "top-M / implementation searched subset and simplistic passage count",
            "post_audit_support_set_result": "0/4 candidates admit three pairwise non-shared sufficient Clean support allocations over the full accepted corpus",
        },
        "primary_root_cause": "CURRENT_CONTROLLED_ELIGIBILITY_REQUIRES_THREE_DISJOINT_SUFFICIENT_SUPPORT_ALLOCATIONS_NOT_GUARANTEED_BY_HOTPOTQA_MULTI_HOP_STRUCTURE",
        "full_preflight_blocker_remains_valid": True,
    }
    write_json("R001_F1_ROOT_CAUSE_CLASSIFICATION.json", root_cause)

    trigger = {
        "schema": "cp0_20_hotpotqa_protocol_review_trigger_assessment_v1",
        "verdict": "PROTOCOL_REVIEW_SIGNAL_ONLY",
        "observed_smoke_rate": {"infeasible": 4, "assessed": 4, "rate": 1.0},
        "formal_rate_applicable": False,
        "reason": "The four sequential Full Preflight development candidates are a bounded smoke/preflight sequence, not the protocol's denominator of planned valid controlled packages or a representative constructibility sample.",
        "governance_effect": "Substantive signal is activated: pause automatic progression and obtain a separately authorized bounded prospective constructibility sample before dataset-level controlled conclusions.",
    }
    write_json("PROTOCOL_REVIEW_TRIGGER_ASSESSMENT.json", trigger)

    selection = {
        "schema": "cp0_20_hotpotqa_question_selection_implication_v1",
        "verdict": "QUESTION_SELECTION_ELIGIBILITY_ONLY",
        "proposed_operational_check": "Before selection, demonstrate three pairwise non-shared sufficient decisive support allocations for Clean and a legally pre-fixed same-target Problematic construction under the frozen identity/sharing rules.",
        "protocol_basis": "Protocol v2.2 section 3.2 already requires a valid clean/problematic matched pair under reduced and maximal sharing before generation.",
        "change_level": "EXPLICIT_OPERATIONALIZATION_OF_EXISTING_ELIGIBILITY; no Factor B change if identity, k, token, validity, matchedness, and sharing rules remain unchanged",
        "adopted_by_this_audit": False,
    }
    write_json("QUESTION_SELECTION_IMPLICATION.json", selection)

    suitability = {
        "schema": "cp0_20_hotpotqa_suitability_decision_v1",
        "project_level_hotpotqa_suitability": "SUITABLE",
        "project_level_basis": [
            f"accepted eligibility metadata contains {structure['preliminary_eligible_count']} preliminary eligible rows of {structure['row_count']}",
            "accepted corpus/index provides 544849 lineage-bound passages",
            "Natural retrieval, multi-hop retrieval-error, and false-consensus analysis do not require three disjoint controlled allocations",
        ],
        "controlled_factorial_hotpotqa_suitability_under_current_protocol": "INDETERMINATE_PENDING_SEPARATE_BOUNDED_CONSTRUCTIBILITY_SAMPLE",
        "controlled_basis": [
            "all four authorized Full Preflight candidates fail three-agent Clean Reduced set packing over the full frozen corpus",
            "four sequential smoke candidates are not a representative dataset-level sample",
            "aggregate supporting-fact cardinality cannot establish independent alternative support paths",
        ],
        "overall_suitability_verdict": "INDETERMINATE_REQUIRES_SEPARATE_BOUNDED_FEASIBILITY_SAMPLE",
        "recommended_next_governance_action": "Authorize a separate reserve-safe bounded prospective constructibility sample using the unchanged Protocol v2.2 rules and explicit pre-generation set-packing eligibility audit; do not resume Full Preflight or inspect a fifth candidate under this authority.",
    }
    write_json("HOTPOTQA_SUITABILITY_DECISION.json", suitability)

    options = {
        "schema": "cp0_20_hotpotqa_protocol_options_analysis_v1",
        "implemented": False,
        "options": [
            {"option": "A", "description": "retain both cohorts and explicitly operationalize prospective constructibility screening", "scientific_validity_impact": "preserves Factor B and excludes structurally nonconstructible items prospectively", "comparability_impact": "low if frozen rules remain unchanged", "scope_impact": "screening burden and potentially lower yield", "risk": "selection may narrow the controlled HotpotQA subset", "protocol_change_level": "clarification/operationalization subject to owner governance", "recommendation": "RECOMMENDED_FOR_BOUNDED_FEASIBILITY_TEST"},
            {"option": "B", "description": "retain HotpotQA Natural-only where controlled construction is not defensible", "scientific_validity_impact": "preserves Natural contribution but changes balanced cohort allocation", "comparability_impact": "cross-dataset controlled comparison changes", "scope_impact": "moderate", "risk": "dataset and condition become partially confounded", "protocol_change_level": "PROTOCOL_AMENDMENT", "recommendation": "CONDITIONAL_IF_BOUNDED_SAMPLE_SHOWS_UNACCEPTABLE_YIELD"},
            {"option": "C", "description": "modify Reduced-Sharing operationalization", "scientific_validity_impact": "changes Factor B and attribution meaning", "comparability_impact": "high", "scope_impact": "major revalidation", "risk": "false low-sharing through same-lineage evidence", "protocol_change_level": "PROTOCOL_AMENDMENT", "recommendation": "NOT_RECOMMENDED_ON_CURRENT_EVIDENCE"},
            {"option": "D", "description": "replace HotpotQA", "scientific_validity_impact": "major dataset/design change", "comparability_impact": "very high", "scope_impact": "major", "risk": "loses established Natural multi-hop benchmark value", "protocol_change_level": "MAJOR_PROTOCOL_CHANGE", "recommendation": "NOT_RECOMMENDED; project-level suitability remains positive"},
        ],
    }
    write_json("PROTOCOL_OPTIONS_ANALYSIS.json", options)

    deviations = {
        "schema": "cp0_20_hotpotqa_feasibility_audit_deviations_v1",
        "deviations": [
            {"id": "AUDIT-TOOL-001", "type": "LOCAL_TOOL_SUBSTITUTION", "description": "Generic workspace Python lacked pyarrow; no package was installed. The audit used the accepted source_units ledger and accepted SQLite passage store instead of materializing raw Parquet rows.", "scientific_impact": "NONE; all four authorized contexts were recovered from accepted lineage-bound source units and the full passage corpus was scanned."},
            {"id": "AUDIT-TOOL-002", "type": "LOCAL_SCRIPT_SERIALIZATION_FIX", "description": "Initial discovery write failed before output creation because a Python set was not JSON serializable. A regression test was added and the set was deterministically converted to a sorted array before the complete scan was rerun.", "scientific_impact": "NONE"},
        ],
        "protocol_deviations": [],
        "boundary_violations": [],
    }
    write_json("DEVIATIONS.json", deviations)

    report = f"""# CP0-20 HotpotQA Controlled-Construction Feasibility Root-Cause Audit r001

## Result

The audit completed the authorized four-candidate, full-frozen-corpus analysis without inspecting a fifth eligible question. HotpotQA remains suitable for the project's Natural retrieval/error and false-consensus work. Its dataset-wide suitability for the unchanged three-agent Controlled-Factorial cohort is not established by the available non-contaminating evidence.

**Overall verdict:** `INDETERMINATE_REQUIRES_SEPARATE_BOUNDED_FEASIBILITY_SAMPLE`

## Governing rule findings

- Reduced exact overlap is implemented at `passage_variant_id`; original `passage_id`, document, source, and upstream lineage remain provenance/diagnostic fields.
- Different passages in one document are not automatically forbidden, but each must be a genuinely sufficient distinct decisive unit.
- Multiple variants of one original decisive passage cannot be minted solely to simulate independent Reduced allocations.
- Natural `M=20` is not a controlled-construction universe limit. The authorized audit scanned all 544,849 accepted HotpotQA passages.

## Four-candidate feasibility

| Candidate | Maximum disjoint Clean allocations | Clean Reduced | Problematic Reduced | Matched pair |
|---|---:|---|---|---|
| {CID1} | 2 | INFEASIBLE | INFEASIBLE | INFEASIBLE |
| {CID2} | 2 | INFEASIBLE | INDETERMINATE | INFEASIBLE |
| {CID3} | 1 | INFEASIBLE | INDETERMINATE | INFEASIBLE |
| {CID4} | 1 | INFEASIBLE | INFEASIBLE | INFEASIBLE |

Candidate 4 demonstrates why passage counting is insufficient: two Ambergris descriptor passages are semantic duplicates and every sufficient support set shares the sole Piran-to-Ambergris relation passage.

## Root cause

The r001-f1 statement was not a formal full-universe support-set proof; it relied on the searched subset and a simplified count of independent decisive passages. The present audit corrects that methodology. The terminal blocker nevertheless remains valid because none of the four candidates admits three pairwise non-shared sufficient Clean allocations over the full accepted corpus.

The primary root cause is genuine full-corpus alternative-evidence scarcity for these candidates, combined with incomplete pre-generation wrong-target provenance and an eligibility requirement that is substantially stronger than ordinary HotpotQA multi-hop validity. A narrow top-M search was not the determining cause.

## Dataset-level interpretation

The accepted eligibility ledger contains {structure['row_count']} records and {structure['preliminary_eligible_count']} preliminary eligible records. Most questions have two benchmark supporting-fact references. These counts demonstrate useful multi-hop structure, but not three independent alternative support paths. The four development candidates are a strong protocol-review signal, not a representative formal infeasibility rate.

## Governance recommendation

Do not resume Full Preflight, relax Reduced sharing, or inspect a fifth candidate under this authority. The next defensible action is a separately authorized, reserve-safe bounded prospective constructibility sample that applies the unchanged rules before selection. Option A—explicitly operationalizing the existing constructibility eligibility criterion—is the preferred subject of that audit; it is not adopted here.
"""
    write_text("AUDIT_REPORT.md", report)

    print(json.dumps({"reports_written": 13, "overall_verdict": suitability["overall_suitability_verdict"], "project_level": suitability["project_level_hotpotqa_suitability"], "controlled_factorial": suitability["controlled_factorial_hotpotqa_suitability_under_current_protocol"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
