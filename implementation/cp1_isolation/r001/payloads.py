"""Role-specific request construction from byte-verified accepted artifacts.

This module is also copied into the AppContainer. It has no source-data, truth,
selection, filesystem-discovery, chat-history or provider-client interface.
"""
from __future__ import annotations
import copy
import hashlib
import json
from pathlib import Path
import types


class BoundaryError(ValueError):
    pass


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def text(value):
    if not isinstance(value, str) or not value.strip():
        raise BoundaryError("nonempty text required")
    return value


def exact(value, fields):
    if not isinstance(value, dict) or set(value) != set(fields):
        raise BoundaryError("role input fields differ from allowlist")


def evidence(value):
    exact(value, [f"E{i}" for i in range(1, 6)])
    return {f"E{i}": text(value[f"E{i}"]) for i in range(1, 6)}


class Engine:
    def __init__(self, directory: Path):
        self.directory = directory
        manifest = json.loads((directory / "artifacts_manifest.json").read_text(encoding="utf-8"))
        expected_names = {"generator_payload_builder.py", "cp0_13_generator_prompt_v2.json", "cp0_13_generator_output_schema_v2.json",
                          "cp0_16_answer_equivalence_prompt_v1.json", "cp0_16_answer_equivalence_schema_v1.json",
                          "cp0_16_evidence_support_prompt_v1.json", "cp0_16_evidence_support_schema_v1.json", "transport_mapping.py"}
        exact(manifest, expected_names)
        self.data = {}
        for name, expected in manifest.items():
            data = (directory / name).read_bytes()
            if hashlib.sha256(data).hexdigest() != expected:
                raise BoundaryError("accepted artifact bytes changed")
            self.data[name] = data
        self.builder = types.ModuleType("_cp1_accepted_builder")
        exec(compile(self.data["generator_payload_builder.py"], "accepted_builder", "exec"), self.builder.__dict__)
        self.mapper = types.ModuleType("_cp1_accepted_transport")
        exec(compile(self.data["transport_mapping.py"], "accepted_mapping", "exec"), self.mapper.__dict__)
        self.manifest = manifest

    def load(self, name):
        return json.loads(self.data[name])

    def body(self, role, fields, slot=1):
        if type(slot) is not int or slot not in (1, 2, 3):
            raise BoundaryError("only slots 1,2,3 are allowed")
        if role == "generator":
            exact(fields, {"question", "evidence"})
            question, passages = text(fields["question"]), evidence(fields["evidence"])
            prompt = self.load("cp0_13_generator_prompt_v2.json")
            schema = self.load("cp0_13_generator_output_schema_v2.json")
            return self.builder._payload(name=f"run_{slot}", seed=(101, 202, 303)[slot - 1],
                prompt_hash=self.manifest["cp0_13_generator_prompt_v2.json"], schema=copy.deepcopy(schema["structured_output"]),
                evidence=passages, prompt_artifact=prompt, question=question)["request_body"]
        if role == "answer_equivalence":
            exact(fields, {"answer_a_raw", "answer_a_normalized", "answer_b_raw", "answer_b_normalized"})
            for value in fields.values():
                if not isinstance(value, str):
                    raise BoundaryError("answer text required")
        elif role == "evidence_support":
            exact(fields, {"question", "agent_answer", "evidence"})
            fields = {"question": text(fields["question"]), "agent_answer": text(fields["agent_answer"]),
                      **evidence(fields["evidence"])}
        else:
            raise BoundaryError("truth/reference adjudication is outside this boundary")
        prompt = self.load(f"cp0_16_{role}_prompt_v1.json")
        schema = self.load(f"cp0_16_{role}_schema_v1.json")
        exact(fields, prompt["allowed_input_fields"])
        return {"model": "gpt-4.1-2025-04-14", "messages": [
            {"role": "system", "content": prompt["system_prompt"]},
            {"role": "user", "content": prompt["user_template"].format(**fields)}],
            "temperature": 0, "top_p": 1, "max_completion_tokens": 128, "n": 1,
            "response_format": schema["structured_output"]}

    def wire(self, role, fields, slot=1):
        return self.mapper.map_body(self.body(role, fields, slot))

    def check_wire(self, wire, role, fields, slot=1):
        if canonical(wire) != canonical(self.wire(role, fields, slot)):
            raise BoundaryError("wire differs from sealed role inputs and accepted serializer")
        return digest(wire)


QUESTION_FIELDS = {"question_id", "cluster_id", "question_text", "question_text_sha256", "condition_id", "replicate_id"}


def execution_question(value, registered):
    exact(value, QUESTION_FIELDS)
    text(value["question_id"]); text(value["cluster_id"]); text(value["question_text"])
    if value["condition_id"] != "N" or type(value["replicate_id"]) is not int or value["replicate_id"] not in (1, 2, 3):
        raise BoundaryError("natural condition and valid replicate required")
    if hashlib.sha256(value["question_text"].encode("utf-8")).hexdigest() != value["question_text_sha256"]:
        raise BoundaryError("question text hash mismatch")
    if canonical(value) != canonical(registered):
        raise BoundaryError("question differs from frozen registered execution view")
    return value["question_text"]


def corpus_evidence(records, corpus):
    """Verify bodies by passage ID AND byte binding, never by answer substrings."""
    exact(records, [f"E{i}" for i in range(1, 6)])
    result, ids = {}, set()
    for handle in [f"E{i}" for i in range(1, 6)]:
        record = records[handle]
        exact(record, {"passage_id", "passage_payload_sha256", "text"})
        original = corpus.get(record["passage_id"])
        if original is None or original["artifact_space"] != "rgbn":
            raise BoundaryError("evidence outside the frozen natural corpus")
        if record["passage_id"] in ids:
            raise BoundaryError("duplicate assigned passage")
        ids.add(record["passage_id"])
        if digest(original["payload"]) != original["passage_payload_sha256"]:
            raise BoundaryError("frozen passage payload binding failed")
        if record["passage_payload_sha256"] != original["passage_payload_sha256"] or record["text"] != original["payload"]["body"]:
            raise BoundaryError("screener material or modified passage cannot replace natural evidence")
        result[handle] = text(record["text"])
    return result
