"""Trusted host gate. Truth administration is outside the AppContainer boundary."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
from payloads import BoundaryError, canonical, corpus_evidence, execution_question, exact
from windows_container import security_descriptor

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
STATE = ROOT / "outputs/cp1_isolation/r001"


def file_hash(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def load_json(path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise BoundaryError("duplicate JSON key")
            result[key] = value
        return result
    return json.loads(Path(path).read_text(encoding="utf-8-sig"), object_pairs_hook=unique,
                      parse_constant=lambda value: (_ for _ in ()).throw(BoundaryError("non-finite JSON")))


def validate_baseline(baseline):
    failures = []
    for row in baseline["files"]:
        try:
            path = Path(row["path"])
            if str(path.resolve()) != row["resolved_path"] or file_hash(path) != row["sha256"]:
                failures.append(row["path"])
        except OSError:
            failures.append(row["path"])
    if failures:
        raise BoundaryError("frozen files missing, redirected or changed: " + ", ".join(failures))
    for row in baseline.get("directory_trees", []):
        if public_tree(Path(row["path"])) != row["nodes"]:
            raise BoundaryError("unexpected file/directory in isolated readonly runtime")
    for path, expected in baseline.get("security_descriptors", {}).items():
        if security_descriptor(Path(path)) != expected:
            raise BoundaryError("isolation permissions changed: " + path)
    return len(baseline["files"])


def public_tree(path):
    result = []
    if path.is_symlink() or path.is_junction():
        raise BoundaryError("public runtime root is redirected")
    for item in sorted(path.rglob("*")):
        if item.is_symlink() or item.is_junction():
            raise BoundaryError("links/junctions cannot enter public readonly runtime")
        result.append({"relative_path": item.relative_to(path).as_posix(), "directory": item.is_dir()})
    return result


def load_frozen_corpus(path, expected_hash):
    # Hash and parse the SAME read bytes, so a re-read cannot switch the corpus.
    data = Path(path).read_bytes()
    if hashlib.sha256(data).hexdigest() != expected_hash:
        raise BoundaryError("corpus bytes changed")
    result = {}
    for line in data.splitlines():
        row = json.loads(line)
        if row["artifact_space"] != "rgbn" or row["passage_id"] in result:
            raise BoundaryError("wrong corpus route or duplicate passage ID")
        if hashlib.sha256(canonical(row["payload"])).hexdigest() != row["passage_payload_sha256"]:
            raise BoundaryError("invalid frozen passage payload hash")
        result[row["passage_id"]] = row
    return result


def validate_generator_inputs(question, registered, package, sealed_package, corpus):
    wording = execution_question(question, registered)
    # Provenance checks alone are insufficient: also bind the specific naturally
    # retrieved/assigned package so a truth-knowing controller cannot cherry-pick.
    if canonical(package) != canonical(sealed_package):
        raise BoundaryError("assigned retrieval package changed")
    return {"question": wording, "evidence": corpus_evidence(package, corpus)}


def require_real_activation(selection, run_config, authorization):
    """Step 1 cannot dispatch anything, even with a hand-written approval flag."""
    policy = load_json(STATE / "ACTIVE_BOUNDARY.json")
    if policy["real_dispatch_enabled"] is not True:
        raise BoundaryError("real experiment dispatch is locked; step-1 authorization only")
    raise BoundaryError("CP1 execution integration and its separate activation audit are required")


def screening_gate():
    policy = load_json(STATE / "ACTIVE_BOUNDARY.json")
    if policy.get("screening_boundary_verified") is not True:
        raise BoundaryError("screening isolation has not been verified")
    baseline_path = Path(policy.get("baseline_path", STATE / "FROZEN_BASELINE.json"))
    if file_hash(baseline_path) != policy["baseline_sha256"]:
        raise BoundaryError("sealed baseline changed")
    validate_baseline(load_json(baseline_path))
    report_path = Path(policy["preflight_report"])
    if file_hash(report_path) != policy["preflight_report_sha256"]:
        raise BoundaryError("isolation evidence changed")
    report = load_json(report_path)
    if report.get("passed") is not True:
        raise BoundaryError("isolation evidence failed")
    if policy.get("real_dispatch_enabled") is not False:
        raise BoundaryError("experiment lock changed during screening")
    return {"screening_boundary_verified": True, "real_dispatch_enabled": False,
            "T0_utc": policy["T0_utc"], "preflight_report": str(report_path)}


if __name__ == "__main__":
    import sys
    try:
        result = screening_gate()
        if "--real-dispatch" in sys.argv:
            require_real_activation(None, None, None)
        print(json.dumps(result, ensure_ascii=False))
    except (BoundaryError, OSError, KeyError) as exc:
        print(json.dumps({"passed": False, "reason": str(exc)}, ensure_ascii=False))
        sys.exit(2)
