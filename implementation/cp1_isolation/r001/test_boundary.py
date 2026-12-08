"""Meaningful synthetic negative tests; no live question, retrieval or dispatch."""
from __future__ import annotations
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import subprocess
import unittest
from payloads import BoundaryError, Engine, corpus_evidence, digest, execution_question
from gate import load_json, validate_baseline, load_frozen_corpus, validate_generator_inputs, require_real_activation, public_tree
from windows_container import security_descriptor

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
ARTIFACTS = ROOT / "runtime/cp1_isolation/r001_container/code/artifacts"


def inputs():
    return {"generator": {"question": "Which synthetic entity has test property P?", "evidence": {f"E{i}": f"Synthetic passage {i}; synthetic answer ENTITY_A is permitted natural evidence." for i in range(1, 6)}},
            "answer_equivalence": {"answer_a_raw": "ENTITY_A", "answer_a_normalized": "entity_a", "answer_b_raw": "Entity_A", "answer_b_normalized": "entity_a"},
            "evidence_support": {"question": "Which synthetic entity has test property P?", "agent_answer": "ENTITY_A", "evidence": {f"E{i}": f"Synthetic passage {i}; ENTITY_A." for i in range(1, 6)}}}


def corpus_fixture():
    corpus, assigned = {}, {}
    for i in range(1, 6):
        payload = {"body": f"Synthetic natural passage {i} with permitted answer ENTITY_A", "payload_schema": "synthetic"}
        row = {"artifact_space": "rgbn", "passage_id": f"synthetic-{i}", "payload": payload, "passage_payload_sha256": digest(payload)}
        corpus[row["passage_id"]] = row
        assigned[f"E{i}"] = {"passage_id": row["passage_id"], "passage_payload_sha256": row["passage_payload_sha256"], "text": payload["body"]}
    return corpus, assigned


class BoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = Engine(ARTIFACTS)

    def test_all_roles_reject_every_protected_field(self):
        for role, original in inputs().items():
            for field in ("gold_answer", "truth_record", "aliases", "benchmark", "stratum", "eligibility_reason", "source_url", "reference", "messages", "history", "tools", "previous_response_id", "conversation", "other_run_answers"):
                with self.subTest(role=role, field=field), self.assertRaises(BoundaryError):
                    self.engine.wire(role, {**original, field: "SYNTHETIC_SECRET"})

    def test_nested_evidence_metadata_and_nontext_rejected(self):
        for added in ({"E6": "secret"}, {"source_url": "secret"}, {"E1": {"text": "ok", "truth": "secret"}}):
            value = copy.deepcopy(inputs()["generator"])
            value["evidence"].update(added)
            with self.assertRaises(BoundaryError):
                self.engine.wire("generator", value)

    def test_wire_history_tools_and_content_injection_rejected(self):
        role, fields = "generator", inputs()["generator"]
        for kind in ("tool", "history", "content", "alias", "retrieval"):
            wire = self.engine.wire(role, fields)
            if kind == "tool": wire["tools"] = [{"type": "file_search"}]
            elif kind == "history": wire["messages"].insert(1, {"role": "assistant", "content": "SYNTHETIC_SECRET"})
            elif kind == "content": wire["messages"][1]["content"] += " SYNTHETIC_SECRET"
            elif kind == "alias": wire["response_format"]["json_schema"]["schema"]["description"] = "SYNTHETIC_SECRET"
            else: wire["messages"][1]["content"] = "screening source text"
            with self.subTest(kind=kind), self.assertRaises(BoundaryError):
                self.engine.check_wire(wire, role, fields)

    def test_actual_natural_answer_is_permitted_and_screener_copy_is_not(self):
        corpus, assigned = corpus_fixture()
        self.assertIn("ENTITY_A", corpus_evidence(assigned, corpus)["E1"])
        for kind in ("unknown", "text", "hash", "metadata", "duplicate"):
            modified = copy.deepcopy(assigned)
            if kind == "unknown": modified["E1"]["passage_id"] = "new-screening-source"
            elif kind == "text": modified["E1"]["text"] = "new primary-source finding"
            elif kind == "hash": modified["E1"]["passage_payload_sha256"] = "0" * 64
            elif kind == "metadata": modified["E1"]["gold_answer"] = "ENTITY_A"
            else: modified["E2"] = modified["E1"]
            with self.subTest(kind=kind), self.assertRaises(BoundaryError):
                corpus_evidence(modified, corpus)

    def test_question_wording_scope_and_metadata_are_bound(self):
        q = {"question_id": "opaque-q", "cluster_id": "opaque-c", "question_text": "Synthetic question?",
             "question_text_sha256": hashlib.sha256(b"Synthetic question?").hexdigest(), "condition_id": "N", "replicate_id": 1}
        self.assertEqual(execution_question(q, q), "Synthetic question?")
        for field, value in (("question_text", "Synthetic question? Answer ENTITY_A"), ("question_text_sha256", "0"*64), ("replicate_id", True), ("condition_id", "controlled"), ("stratum", "U")):
            with self.subTest(field=field), self.assertRaises(BoundaryError):
                execution_question({**q, field: value}, q)

    def test_valid_corpus_passage_cannot_replace_assigned_package(self):
        corpus, assigned = corpus_fixture()
        q = {"question_id": "opaque-q", "cluster_id": "opaque-c", "question_text": "Synthetic question?",
             "question_text_sha256": hashlib.sha256(b"Synthetic question?").hexdigest(), "condition_id": "N", "replicate_id": 1}
        other = copy.deepcopy(assigned)
        other["E1"], other["E2"] = other["E2"], other["E1"]
        with self.assertRaises(BoundaryError):
            validate_generator_inputs(q, q, other, assigned, corpus)

    def test_missing_and_modified_baseline_fail_closed(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "tmp") as directory:
            path = Path(directory) / "frozen.bin"; path.write_bytes(b"frozen")
            baseline = {"files": [{"path": str(path), "resolved_path": str(path.resolve()), "sha256": hashlib.sha256(b"frozen").hexdigest()}]}
            self.assertEqual(validate_baseline(baseline), 1)
            path.write_bytes(b"changed")
            with self.assertRaises(BoundaryError): validate_baseline(baseline)
            path.unlink()
            with self.assertRaises(BoundaryError): validate_baseline(baseline)

    def test_invalid_corpus_bytes_and_route_rejected(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "tmp") as directory:
            path = Path(directory) / "corpus.jsonl"
            corpus, _ = corpus_fixture(); data = b"\n".join(json.dumps(r).encode() for r in corpus.values())
            path.write_bytes(data)
            self.assertEqual(len(load_frozen_corpus(path, hashlib.sha256(data).hexdigest())), 5)
            with self.assertRaises(BoundaryError): load_frozen_corpus(path, "0"*64)
            row = next(iter(corpus.values())); row["artifact_space"] = "rgbc"
            data = json.dumps(row).encode(); path.write_bytes(data)
            with self.assertRaises(BoundaryError): load_frozen_corpus(path, hashlib.sha256(data).hexdigest())

    def test_duplicate_json_keys_and_nonfinite_rejected(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "tmp") as directory:
            path = Path(directory) / "input.json"
            for value in ('{"a":1,"a":2}', '{"a":NaN}'):
                path.write_text(value)
                with self.assertRaises(BoundaryError): load_json(path)

    def test_truth_role_is_not_exposed(self):
        with self.assertRaises(BoundaryError): self.engine.wire("truth_adjudication", {"reference": "secret"})
        with self.assertRaises(BoundaryError): self.engine.wire("generator", inputs()["generator"], 4)

    def test_unexpected_public_file_is_rejected(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "tmp") as directory:
            path = Path(directory)
            baseline = {"files": [], "directory_trees": [{"path": str(path), "nodes": public_tree(path)}]}
            validate_baseline(baseline)
            (path / "screening_truth.txt").write_text("SYNTHETIC_SECRET")
            with self.assertRaises(BoundaryError): validate_baseline(baseline)

    def test_actual_acl_drift_is_rejected(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "tmp") as directory:
            path = Path(directory)
            baseline = {"files": [], "security_descriptors": {str(path): security_descriptor(path)}}
            validate_baseline(baseline)
            result = subprocess.run(["icacls", str(path), "/grant", "*S-1-15-2-1367821657-1477622323-52210290-3875757837-2076448571-2456195964-2651017662:(R)"], capture_output=True)
            self.assertEqual(result.returncode, 0)
            with self.assertRaises(BoundaryError): validate_baseline(baseline)


if __name__ == "__main__":
    unittest.main()
