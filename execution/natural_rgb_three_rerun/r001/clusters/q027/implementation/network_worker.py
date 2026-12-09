"""Network-only worker for one of three approved isolated reruns."""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True

import rerun
import runner

from records import AppendOnlyStore


ordinal = rerun.checked_ordinal(int(os.environ.get("NRGB_CLUSTER_ORDINAL", "17")))
if runner.ORDINAL != ordinal:
    raise ValueError("runner ordinal mismatch")
root = rerun.root(ordinal)
question, _ = rerun.validate_execution_binding(ordinal)
authorization = runner.read(root / "AUTHORIZATION_RECEIPT.json")
parent_authority = runner.read(rerun.EXEC_ROOT / 'THREE_QUESTION_AUTHORIZATION.json')
if authorization.get("question_limit") != 1 or authorization.get('batch_authorization_id') != parent_authority['authorization_id']:
    raise ValueError("worker authorization exceeds one question")
worker_store = AppendOnlyStore(root / "network_worker")
worker_store.write_json(
    "STARTED.json",
    {
        "timestamp_utc": runner.now(),
        "cluster_ordinal": ordinal,
        "question_id": question["question_id"],
        "max_completions": runner.CLUSTER_ATTEMPT_LIMIT,
        "sdk_hidden_retries": 0,
    },
)
count = len(list((root / "attempts").glob("*.json")))
deadline = time.monotonic() + 3600
while time.monotonic() < deadline and not (root / "TRANSPORT_STOP.json").exists():
    bridge = root / "transport_bridge"
    for path in sorted((bridge / "jobs").glob("*.json")):
        bridge_store = AppendOnlyStore(bridge)
        if (bridge / "started" / path.name).exists():
            continue
        job = runner.read(path)
        bridge_store.write_json(
            "started/" + path.name,
            {"timestamp_utc": runner.now(), "job": job, "cluster_ordinal": ordinal},
        )
        try:
            if job.get("kind") == "catalog" and path.stem == "catalog":
                result = runner.accepted_run.http_json(
                    runner.accepted.OPENROUTER_BASE_URL + "/models"
                )
            elif job.get("kind") == "completion":
                if count >= runner.CLUSTER_ATTEMPT_LIMIT:
                    raise ValueError("single-question completion ceiling")
                wire = runner.validate_bridge_job(root, job)
                request = runner.read(
                    root / "requests" / f"{job['attempt_id']}.json"
                )
                if request["controls"]["question_id"] != question["question_id"]:
                    raise ValueError("cross-question request")
                if request["controls"]["cluster_id"] != question["question_cluster_id"]:
                    raise ValueError("cross-cluster request")
                count += 1
                result = runner.send_wire(wire, job["attempt_id"])
            else:
                raise ValueError("unsupported worker job")
            output = {"result": result}
        except Exception as exc:
            output = {
                "error": runner.accepted_run.sanitize_exception(
                    exc, secret=os.environ.get("OPENROUTER_API_KEY", "")
                )
            }
        runner.accepted.assert_secret_free(
            output, secret=os.environ.get("OPENROUTER_API_KEY", "")
        )
        pending = bridge_store.write_json("pending/" + path.name, output)
        destination = bridge / "results" / path.name
        destination.parent.mkdir(exist_ok=True)
        pending.rename(destination)
        print(f"q{ordinal:03d} {path.stem} completed", flush=True)
    time.sleep(0.2)
worker_store.write_json(
    "STOPPED.json",
    {
        "timestamp_utc": runner.now(),
        "completion_attempts": count,
        "stop_marker": (root / "TRANSPORT_STOP.json").exists(),
    },
)
print(f"network worker stopped; completion attempts={count}", flush=True)
