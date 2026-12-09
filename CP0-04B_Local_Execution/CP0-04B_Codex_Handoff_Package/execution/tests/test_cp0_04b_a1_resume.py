from __future__ import annotations

import hashlib
import json
import os
import pathlib
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

EXECUTION_ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXECUTION_ROOT))

import cp0_04b_acquire_verify as base
import cp0_04b_a1_resume as a1


class A1TransportContractTests(unittest.TestCase):
    def test_curl_command_is_https_resumable_and_has_no_internal_retries(self) -> None:
        part_path = pathlib.Path("hotpot_train_v1.1.json.part")
        command = a1.build_curl_command(pathlib.Path("curl.exe"), part_path)

        self.assertEqual(command[0], "curl.exe")
        self.assertEqual(command[-1], a1.HOTPOT_URL)
        self.assertIn("--continue-at", command)
        self.assertEqual(command[command.index("--continue-at") + 1], "-")
        self.assertEqual(command[command.index("--retry") + 1], "0")
        self.assertEqual(command[command.index("--proto") + 1], "=https")
        self.assertEqual(command[command.index("--proto-redir") + 1], "=https")
        self.assertNotIn("--location", command)
        self.assertNotIn("-L", command)

    def test_effective_url_must_remain_exact_https_official_host(self) -> None:
        a1.validate_effective_url(a1.HOTPOT_URL)

        with self.assertRaises(base.VerificationError):
            a1.validate_effective_url(
                "https://mirror.example/hotpot_train_v1.1.json"
            )
        with self.assertRaises(base.VerificationError):
            a1.validate_effective_url(
                "http://curtis.ml.cmu.edu/datasets/hotpot/hotpot_train_v1.1.json"
            )

    def test_existing_rgb_revalidation_preserves_raw_and_sidecar_bytes(self) -> None:
        test_root = pathlib.Path(
            tempfile.mkdtemp(prefix="a1-rgb-", dir=pathlib.Path(__file__).parent)
        )
        raw_path = test_root / "raw" / "rgb" / "en_refine.json"
        raw_path.parent.mkdir(parents=True)
        raw_bytes = (
            b'{"id":1,"query":"q1","answer":"a1","positive":["p1"],"negative":[]}\n'
            b'{"id":2,"query":"q2","answer":"a2","positive":["p2"],"negative":[]}\n'
        )
        raw_path.write_bytes(raw_bytes)
        digest = hashlib.sha256(raw_bytes).hexdigest()
        sidecar_path = raw_path.with_suffix(raw_path.suffix + ".sha256")
        sidecar_bytes = f"{digest}  {raw_path.name}\n".encode("utf-8")
        sidecar_path.write_bytes(sidecar_bytes)
        raw_path.chmod(raw_path.stat().st_mode & ~stat.S_IWUSR)
        spec = base.SOURCES[0]
        previous_entry = {
            "byte_size": len(raw_bytes),
            "sha256": digest,
            "second_pass_sha256": digest,
            "acquisition_timestamp_utc": "2026-07-28T00:00:00Z",
            "transport_metadata": {
                "requested_url": spec.official_url,
                "final_url": spec.official_url,
                "http_status": 200,
                "content_type": "text/plain; charset=utf-8",
                "byte_size": len(raw_bytes),
                "elapsed_seconds": 1.0,
                "acquisition_timestamp_utc": "2026-07-28T00:00:00Z",
            },
        }

        try:
            entry = a1.revalidate_existing_rgb(
                test_root, spec, previous_entry
            )
            self.assertEqual(raw_path.read_bytes(), raw_bytes)
            self.assertEqual(sidecar_path.read_bytes(), sidecar_bytes)
            self.assertEqual(entry["sha256"], digest)
            self.assertEqual(entry["second_pass_sha256"], digest)
            self.assertEqual(entry["record_count"], 2)
            self.assertTrue(entry["raw_immutable_verified"])
        finally:
            if raw_path.exists():
                raw_path.chmod(
                    raw_path.stat().st_mode
                    | stat.S_IWUSR
                    | stat.S_IWGRP
                    | stat.S_IWOTH
                )
            shutil.rmtree(test_root)

    def test_hotpot_transport_stops_after_three_failed_attempts(self) -> None:
        test_root = pathlib.Path(
            tempfile.mkdtemp(prefix="a1-curl-", dir=pathlib.Path(__file__).parent)
        )
        destination = test_root / "hotpot_train_v1.1.json"
        acquisition_log = test_root / "acquisition.jsonl"
        calls: list[list[str]] = []

        def failed_runner(command: list[str]) -> subprocess.CompletedProcess[str]:
            calls.append(command)
            return subprocess.CompletedProcess(
                command,
                returncode=28,
                stdout=json.dumps(
                    {
                        "http_code": "000",
                        "content_type": "",
                        "url_effective": a1.HOTPOT_URL,
                        "size_download": 0,
                        "time_total": 60.0,
                    }
                ),
                stderr="operation timed out",
            )

        try:
            with self.assertRaises(base.VerificationError):
                a1.acquire_hotpot_with_curl(
                    destination,
                    acquisition_log,
                    curl_path=pathlib.Path("curl.exe"),
                    runner=failed_runner,
                )
            self.assertEqual(len(calls), 3)
            records = [
                json.loads(line)
                for line in acquisition_log.read_text(encoding="utf-8").splitlines()
            ]
            self.assertEqual(len(records), 3)
            self.assertEqual([record["attempt"] for record in records], [1, 2, 3])
        finally:
            shutil.rmtree(test_root)


if __name__ == "__main__":
    unittest.main()
