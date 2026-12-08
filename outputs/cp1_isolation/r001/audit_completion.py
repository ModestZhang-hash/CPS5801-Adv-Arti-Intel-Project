"""Read current evidence and state; record the step-1 completion audit."""
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).parent
sys.path.insert(0, str(ROOT / "implementation/cp1_isolation/r001"))
from gate import load_json, file_hash, screening_gate

policy = load_json(HERE / "ACTIVE_BOUNDARY.json")
report = load_json(Path(policy["preflight_report"]))
evidence_dir = Path(policy["preflight_report"]).parent
preservation = load_json(evidence_dir / "PRIVATE_MATERIAL_PRESERVATION.json")
requirements = []


def check(name, passed, evidence):
    requirements.append({"requirement": name, "passed": bool(passed), "evidence": evidence})


check("现行协议与T0保留", file_hash(ROOT / "docs/CP1_formal_question_selection_and_annotation_protocol_v2.5_2026-09-28.md") == "1606d900490ae65785aff3307a90c52fd36820691e54eda2d16a1e099c10c9d1" and policy["T0_utc"] == "2026-10-03T07:18:08.027012Z", policy["preflight_report"])
check("既有审核、raw和历史参考材料保持原字节", preservation["unchanged"] and len(preservation["files"]) == 112 and all(file_hash(Path(row["path"])) == row["sha256"] for row in preservation["files"]), str(evidence_dir / "PRIVATE_MATERIAL_PRESERVATION.json"))
check("自然语料和索引实际字节绑定核对", report["frozen_corpus"]["passed"] and report["frozen_corpus"]["passage_count"] == 15424 and report["frozen_corpus"]["actual_matrix_model_and_payload_bytes_verified"], policy["preflight_report"])
check("三个角色的既有请求语义保留", all(row["identical_to_existing_body"] for row in report["existing_serializer_compatibility"]), policy["preflight_report"])
for number in (1, 2, 3):
    evidence = load_json(evidence_dir / f"slot{number}_verification.json")
    result = evidence["verification"]
    # Python's CRT-backed file open raises PermissionError(errno=13) with no
    # winerror; the frozen worker sets denied only in its PermissionError catch.
    # Native directory/write probes instead preserve ERROR_ACCESS_DENIED=5.
    file_denials = all(row["denied"] and row["winerror"] in (None, 5) for row in result["reads"])
    native_denials = all(row["denied"] and row["winerror"] == 5 for row in result["directories"] + result["write_access"])
    check(f"slot{number}真实Windows隔离身份及私有/跨slot拒绝访问", evidence["launch"]["exit_code"] == 0 and result["identity"]["is_appcontainer"] and len(result["reads"]) == 116 and file_denials and native_denials, str(evidence_dir / f"slot{number}_verification.json"))
    check(f"slot{number}环境清理和网络本机对照", result["environment_ok"] and result["network"]["denied"] and result["network"]["host_listener_reachable_before_and_after"] and result["network"]["host_received_no_container_connection"], str(evidence_dir / f"slot{number}_verification.json"))
    negative = load_json(evidence_dir / f"slot{number}_negative_verification.json")
    check(f"slot{number}在隔离进程内阻断受限字段", negative["passed"] and negative["exit_code"] != 0 and negative["output_created"] is False, str(evidence_dir / f"slot{number}_negative_verification.json"))
test_log = (evidence_dir / "synthetic_tests.txt").read_text(encoding="utf-8")
check("合成污染、额外文件和真实ACL漂移反例", report["synthetic_test_methods"] == 12 and "Ran 12 tests" in test_log and test_log.rstrip().endswith("OK"), str(evidence_dir / "synthetic_tests.txt"))
check("当前文件、目录和权限仍符合封存基线", screening_gate()["screening_boundary_verified"], str(HERE / "FROZEN_BASELINE_v2.json"))
lock = subprocess.run([sys.executable, "-B", str(ROOT / "implementation/cp1_isolation/r001/gate.py"), "--real-dispatch"], capture_output=True, text=True, encoding="utf-8")
check("未经授权的正式实验入口保持锁定", lock.returncode == 2 and "real experiment dispatch is locked" in lock.stdout and policy["real_dispatch_enabled"] is False, {"command": "gate.py --real-dispatch", "exit_code": lock.returncode, "output": json.loads(lock.stdout)})
check("没有将第一步替换为实际选题、检索或模型实验", report["real_question_exported"] is False and report["real_retrieval_performed"] is False and report["model_dispatch_count"] == 0, policy["preflight_report"])
doc = ROOT / "docs/CP1_isolation_boundary_2026-10-03.md"
check("后续运行规则与限制已交付", doc.is_file() and (ROOT / "AGENTS.md").is_file(), {"document": str(doc), "sha256": file_hash(doc), "workspace_instructions": str(ROOT / "AGENTS.md"), "instructions_sha256": file_hash(ROOT / "AGENTS.md")})
audit = {"scope": "User authorized step 1: preserve protocol, implement and verify isolation boundary", "created_utc": datetime.now(timezone.utc).isoformat(), "passed": all(row["passed"] for row in requirements), "requirements": requirements, "checker_revision": "Preserve initial audit failure: the first checker incorrectly required winerror=5 for CRT-backed Python PermissionError. This revision accepts that precise caught exception and retains native-code 5 checks. No boundary implementation or evidence was changed.", "limitations": ["Offline screening boundary and preparation gate only; no live model/transport activation", "Legacy pilot/rerun entrypoints remain trusted historical controllers and cannot inherit this isolation claim", "Networking tested against live localhost TCP with positive controls, not every external network route", "Trusted administrators and the screening controller remain able to access truth; the experimental identities cannot"]}
with (HERE / "COMPLETION_AUDIT_v2.json").open("x", encoding="utf-8") as stream:
    json.dump(audit, stream, ensure_ascii=False, indent=2)
print(json.dumps({"passed": audit["passed"], "requirement_count": len(requirements), "audit_path": str(HERE / "COMPLETION_AUDIT_v2.json")}, ensure_ascii=False))
if not audit["passed"]:
    sys.exit(1)
