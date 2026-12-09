"""Run the one locked question through the accepted local RGBN retriever."""

from __future__ import annotations

import json
import socket
from datetime import datetime, timezone
from pathlib import Path

from cluster_core import canonical_sha256, validate_evidence_package
from records import AppendOnlyStore
from retrieval_adapter import live_retrieve


PROJECT = Path(r"D:\WKU_CIS\Advanced Artificial Intelligence")
EXEC = PROJECT / "execution" / "natural_rgb_first_formal_cluster" / "r001"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def main() -> None:
    question = json.loads((EXEC / "QUESTION_RECORD_PUBLIC.json").read_text(encoding="utf-8"))
    attempts = {"dns": 0, "connection": 0, "datagram": 0}

    def deny_dns(*args, **kwargs):
        attempts["dns"] += 1
        raise RuntimeError("network denied during local retrieval")

    def deny_connection(*args, **kwargs):
        attempts["connection"] += 1
        raise RuntimeError("network denied during local retrieval")

    class GuardedSocket(socket.socket):
        def connect(self, *args, **kwargs):
            attempts["connection"] += 1
            raise RuntimeError("network denied during local retrieval")

        def connect_ex(self, *args, **kwargs):
            attempts["connection"] += 1
            raise RuntimeError("network denied during local retrieval")

        def sendto(self, *args, **kwargs):
            attempts["datagram"] += 1
            raise RuntimeError("network denied during local retrieval")

    original_socket = socket.socket
    original_create_connection = socket.create_connection
    original_getaddrinfo = socket.getaddrinfo
    socket.socket = GuardedSocket
    socket.create_connection = deny_connection
    socket.getaddrinfo = deny_dns
    try:
        result = live_retrieve(question["question_id"], question["question_text"])
    finally:
        socket.socket = original_socket
        socket.create_connection = original_create_connection
        socket.getaddrinfo = original_getaddrinfo

    if any(attempts.values()):
        raise RuntimeError(f"unexpected retrieval network attempts: {attempts}")
    store = AppendOnlyStore(EXEC)
    package_hashes = []
    for package in result["packages"]:
        validation = validate_evidence_package(package)
        package_path = f"evidence_packages/{package['run_id']}.json"
        store.write_json(package_path, package)
        package_hashes.append(
            {
                "run_id": package["run_id"],
                "package_id": package["package_id"],
                "package_record_id": package["package_record_id"],
                "package_sha256": canonical_sha256(package),
                "visible_evidence_sha256": validation["visible_evidence_sha256"],
            }
        )
    store.write_json(
        "RETRIEVAL_RESULT.json",
        {
            "schema": "natural_rgb_first_formal_cluster_retrieval_result_v1",
            "question_id": result["question_id"],
            "query_embedding_sha256": result["query_embedding_sha256"],
            "device": result["device"],
            "top_m": result["top_m"],
            "package_hashes": package_hashes,
            "network_guard_attempts": attempts,
            "provider_attempt_count": result["provider_attempt_count"],
            "status": "PASS",
        },
    )
    store.append_jsonl(
        "CLUSTER_STATE_TRANSITIONS.jsonL",
        {
            "state": "RETRIEVAL_PACKAGES_LOCKED",
            "question_cluster_id": question["question_cluster_id"],
            "package_count": 3,
            "timestamp_utc": utc_now(),
        },
    )


if __name__ == "__main__":
    main()
