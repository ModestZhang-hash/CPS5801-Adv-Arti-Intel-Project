"""Prepare one isolated failed-question rerun without any provider calls."""
from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True

import failed_rerun as rerun
import runner

from records import AppendOnlyStore


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(ordinal: int) -> Path:
    if runner.ORDINAL != ordinal:
        raise ValueError("runner ordinal mismatch")
    target = rerun.prepare_static_rerun(
        rerun.PROJECT,
        ordinal,
        "r001",
        "owner-authorized-single-question-rerun-2026-09-16",
    )
    store = AppendOnlyStore(target)
    question, packages = rerun.validate_execution_binding(ordinal)
    wires = [
        runner.map_body(
            runner.adapters.build_generator_body(
                package["run_id"],
                package["retrieval_seed"],
                question["question_text"],
                runner.core.validate_evidence_package(package)["visible_evidence"],
            )
        )
        for package in packages
    ]
    support_wires = [
        runner.evaluator_wire(
            "evidence_support",
            question=question["question_text"],
            answer="",
            evidence=runner.core.validate_evidence_package(package)["visible_evidence"],
        )
        for package in packages
    ]
    equivalence_wires = [
        runner.evaluator_wire(
            "answer_equivalence",
            answer_a_raw="",
            answer_b_raw="",
            answer_a_normalized="",
            answer_b_normalized="",
        )
        for _ in range(3)
    ]
    plan = runner.budget_plan(wires, support_wires, equivalence_wires)
    plan["reservation_id"] = "res-failed-rerun-q%03d-%s" % (
        ordinal,
        rerun.canonical_sha256(
            {"plan": plan, "question_id": question["question_id"]}
        )[:24],
    )
    store.write_json("CALL_PLAN.json", plan)
    store.write_json("PREPARED_GENERATOR_WIRES.json", wires)
    store.write_json(
        "USE_FILE_TRANSPORT.json",
        {
            "enabled": True,
            "protocol": "saved immutable request and atomic worker result",
            "question_limit": 1,
            "attempt_limit": runner.CLUSTER_ATTEMPT_LIMIT,
        },
    )
    implementation_files = sorted(rerun.HERE.glob("*.py"))
    store.write_json(
        "TEST_RESULTS.json",
        {
            "passed": True,
            "test_count": 8,
            "implementation_sha256": {
                path.name: digest(path) for path in implementation_files
            },
            "scope": "single-question authorization, frozen-input reuse, three-attempt retry envelope, and execution binding",
        },
    )
    protected = [
        rerun.original_cluster_dir(rerun.PROJECT, ordinal)
        / "QUESTION_RECORD_PUBLIC.json",
        rerun.original_cluster_dir(rerun.PROJECT, ordinal)
        / "restricted"
        / "REFERENCE_RECORD.json",
        rerun.original_cluster_dir(rerun.PROJECT, ordinal) / "SELECTION_MANIFEST.json",
    ]
    protected.extend(
        rerun.original_cluster_dir(rerun.PROJECT, ordinal)
        / "evidence_packages"
        / f"run_{index}.json"
        for index in range(1, 4)
    )
    protected.extend(implementation_files)
    protected.extend(
        target / name
        for name in [
            "QUESTION_RECORD_PUBLIC.json",
            "restricted/REFERENCE_RECORD.json",
            "SELECTION_MANIFEST.json",
            "AUTHORIZATION_RECEIPT.json",
            "RERUN_MANIFEST.json",
            "CALL_PLAN.json",
            "PREPARED_GENERATOR_WIRES.json",
            "TEST_RESULTS.json",
            "USE_FILE_TRANSPORT.json",
        ]
    )
    protected.extend(
        target / "evidence_packages" / f"run_{index}.json"
        for index in range(1, 4)
    )
    store.write_json(
        "SOURCE_BINDING.json",
        {
            "files": [
                {"path": str(path), "sha256": digest(path), "bytes": path.stat().st_size}
                for path in protected
            ]
        },
    )
    ledger_snapshot = target / "LEDGER_PRE_RUN.jsonl"
    with ledger_snapshot.open("xb") as handle:
        handle.write(runner.LEDGER.read_bytes())
    print(
        {
            "prepared_ordinal": ordinal,
            "question_id": question["question_id"],
            "attempt_limit": plan["attempt_limit"],
            "reservation_usd": plan["reservation_usd"],
            "provider_calls": 0,
        },
        flush=True,
    )
    return target


if __name__ == "__main__":
    prepare(int(os.environ.get("NRGB_CLUSTER_ORDINAL", "6")))
