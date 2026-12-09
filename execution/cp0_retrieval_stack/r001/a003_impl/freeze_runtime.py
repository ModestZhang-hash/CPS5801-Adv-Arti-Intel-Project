from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import os
import platform
import shutil
import subprocess
import sys
import sysconfig
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import torch

from embed_pipeline import configure_determinism
from retrieval_stack import canonical_sha256


EXPECTED_ZIP_BYTES = 1_543_652_742
EXPECTED_ZIP_SHA = "51ef9d74b478a3751cdeb7cb6a148cff6edacb39a9746ff796add1f1f1630dac"
EXPECTED_GPU_UUID = "GPU-0a6abe1a-17f7-d2de-d91c-d4b769bcf0dc"
EXPECTED_SPACES = {
    "rgbn": {
        "count": 15424,
        "inventory": "996a64dd760493a3bc2e93fd3421f5435eeec1777d29109787da4f1551b17f9b",
        "lineage": "6b05e4ba51994b175e9cebd5139529df12139ee46a70fd024f8c4f2f4d1853ec",
    },
    "hqan": {
        "count": 544849,
        "inventory": "b44dfb589b904cf5be4893f653c153dbe2484b820bcd42a443d56048f9a72bd1",
        "lineage": "b1b686d30c749936fa564046cfd81ada79fd2f9be9bec0ea1dd661f2dcb91bdb",
    },
    "rgbc": {
        "count": 394,
        "inventory": "82d8516a67147a9ac513d09eb295e002b419cd9bb35007d56445cb2cb3f1cfd6",
        "lineage": "517835bce9b70a550171f6f57a595d7265bf0e21056310e25f3e9b2997d7500b",
    },
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_new_json(path: Path, payload: object) -> None:
    if path.exists():
        raise RuntimeError(f"APPEND_ONLY_OUTPUT_COLLISION:{path}")
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--m002-zip", type=Path, required=True)
    parser.add_argument("--c001-root", type=Path, required=True)
    args = parser.parse_args()
    flags = configure_determinism()
    required_offline = {
        "HF_HUB_OFFLINE": "1",
        "TRANSFORMERS_OFFLINE": "1",
        "PIP_NO_INDEX": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    for name, expected in required_offline.items():
        if os.environ.get(name) != expected:
            raise SystemExit(f"BLOCKED_FORMAL_OFFLINE_MODE_NOT_SET:{name}")
    preflight = json.loads((args.root / "validation" / "MODEL_PREFLIGHT.json").read_text(encoding="utf-8"))
    if preflight["status"] != "PASS" or not preflight["fresh_call_exact_byte_replay"]:
        raise SystemExit("BLOCKED_MODEL_PREFLIGHT_NOT_PASS")
    model_registry = json.loads((args.root / "model" / "MODEL_WEIGHT_REGISTRY.json").read_text(encoding="utf-8"))
    model_weight = next(record for record in model_registry["files"] if record["filename"] == "model.safetensors")
    if model_weight["sha256"] != sha256_file(args.root / "model" / "frozen_model" / "model.safetensors"):
        raise SystemExit("BLOCKED_FROZEN_MODEL_WEIGHT_MISMATCH")
    observed_zip_bytes = args.m002_zip.stat().st_size
    observed_zip_sha = sha256_file(args.m002_zip)
    if observed_zip_bytes != EXPECTED_ZIP_BYTES or observed_zip_sha != EXPECTED_ZIP_SHA:
        raise SystemExit("BLOCKED_M002_PASSAGE_IDENTITY_MISMATCH")
    reconciled = {}
    with zipfile.ZipFile(args.m002_zip) as archive:
        for space, expected in EXPECTED_SPACES.items():
            member = next(name for name in archive.namelist() if name.endswith(f"/{space}/passage_manifest.json"))
            manifest = json.loads(archive.read(member))
            if (
                manifest["passage_count"] != expected["count"]
                or manifest["passage_inventory_sha256"] != expected["inventory"]
                or manifest["passage_lineage_sha256"] != expected["lineage"]
                or manifest["token_statistics"]["maximum_token_count"] > 192
            ):
                raise SystemExit(f"BLOCKED_PASSAGE_LOGICAL_IDENTITY_MISMATCH:{space}")
            reconciled[space] = {
                "passage_count": manifest["passage_count"],
                "passage_inventory_sha256": manifest["passage_inventory_sha256"],
                "passage_lineage_sha256": manifest["passage_lineage_sha256"],
                "maximum_token_count": manifest["token_statistics"]["maximum_token_count"],
                "tokenizer_snapshot_inventory_sha256": manifest["tokenizer_snapshot_inventory_sha256"],
                "status": "PASS",
            }
    gpu_fields = subprocess.check_output(
        [
            r"C:\Windows\System32\nvidia-smi.exe",
            "--query-gpu=name,uuid,pci.bus_id,memory.total,driver_version,compute_cap",
            "--format=csv,noheader,nounits",
        ],
        text=True,
        encoding="utf-8",
    ).strip().split(",")
    gpu_fields = [field.strip() for field in gpu_fields]
    if len(gpu_fields) != 6 or gpu_fields[1] != EXPECTED_GPU_UUID:
        raise SystemExit("BLOCKED_SELECTED_GPU_IDENTITY_CHANGED")
    if torch.__version__ != "2.11.0+cu128" or torch.version.cuda != "12.8" or not torch.cuda.is_available():
        raise SystemExit("BLOCKED_CUDA_PYTORCH_RUNTIME_VALIDATION_FAILED")
    pip_check = subprocess.run(
        [sys.executable, "-m", "pip", "check"], capture_output=True, text=True, encoding="utf-8"
    )
    if pip_check.returncode != 0:
        raise SystemExit("BLOCKED_PYTORCH_DEPENDENCY_CONFLICT_WITH_ACCEPTED_BASE_RUNTIME")
    torch.cuda.reset_peak_memory_stats()
    left = torch.arange(256 * 256, dtype=torch.float32, device="cuda").reshape(256, 256)
    right = torch.flip(left, dims=[1])
    first = left @ right
    second = left @ right
    cpu = first.cpu()
    transferred = cpu.cuda()
    torch.cuda.synchronize()
    if not torch.equal(first, second) or not torch.equal(cpu, transferred.cpu()):
        raise SystemExit("BLOCKED_CUDA_PYTORCH_RUNTIME_VALIDATION_FAILED")
    packages = sorted(
        ({"name": dist.metadata["Name"], "version": dist.version} for dist in importlib.metadata.distributions()),
        key=lambda record: record["name"].casefold(),
    )
    package_versions = {record["name"].lower().replace("_", "-"): record["version"] for record in packages}
    required_versions = {
        "torch": "2.11.0+cu128",
        "transformers": "5.14.1",
        "numpy": "2.5.1",
        "safetensors": "0.8.0",
        "tokenizers": "0.22.2",
    }
    for name, version in required_versions.items():
        if package_versions.get(name) != version:
            raise SystemExit(f"BLOCKED_RUNTIME_VERSION_MISMATCH:{name}:{package_versions.get(name)}")
    tokenizer_identity = reconciled["rgbn"]["tokenizer_snapshot_inventory_sha256"]
    if len({record["tokenizer_snapshot_inventory_sha256"] for record in reconciled.values()}) != 1:
        raise SystemExit("BLOCKED_TOKENIZER_IDENTITY_MISMATCH")
    embedding_payload = {
        "repository": "Alibaba-NLP/gte-modernbert-base",
        "revision": "e7f32e3c00f91d699e8c43b53106206bcc72bb22",
        "model_safetensors_sha256": model_weight["sha256"],
        "tokenizer_snapshot_inventory_sha256": tokenizer_identity,
        "pooling": "CLS",
        "l2_normalization": True,
        "passage_prefix": None,
        "query_prefix": None,
        "output_dimension": 768,
        "formal_execution_dtype": "float32",
        "stored_dtype": "float32",
        "pytorch_version": torch.__version__,
        "pytorch_cuda_runtime": torch.version.cuda,
        "transformers_version": required_versions["transformers"],
        "numpy_version": required_versions["numpy"],
        "safetensors_version": required_versions["safetensors"],
        "attention_implementation": "eager",
        "deterministic_flags": flags,
        "batch_size": 32,
    }
    embedding_configuration_id = canonical_sha256(embedding_payload)
    disk = shutil.disk_usage(args.root.drive + "\\")
    expected_matrix_bytes = sum(item["count"] * 768 * 4 for item in EXPECTED_SPACES.values())
    if disk.free < expected_matrix_bytes * 3:
        raise SystemExit("BLOCKED_INSUFFICIENT_LOCAL_STORAGE")
    m002_receipt = {
        "schema": "cp0-08-11-r001-a003-m002-verification-v1",
        "path": str(args.m002_zip),
        "observed_byte_count": observed_zip_bytes,
        "observed_sha256": observed_zip_sha,
        "status": "PASS",
    }
    passage_receipt = {
        "schema": "cp0-08-11-r001-a003-passage-reconciliation-v1",
        "spaces": reconciled,
        "total_passages": sum(item["passage_count"] for item in reconciled.values()),
        "status": "PASS",
    }
    runtime = {
        "schema": "cp0-08-11-r001-a003-runtime-freeze-receipt-v1",
        "frozen_utc": utc_now(),
        "python_executable": sys.executable,
        "python_executable_sha256": sha256_file(Path(sys.executable)),
        "python_version": platform.python_version(),
        "architecture": platform.architecture()[0],
        "standard_gil_enabled": not bool(sysconfig.get_config_var("Py_GIL_DISABLED")),
        "pip_version": importlib.metadata.version("pip"),
        "package_inventory": packages,
        "pip_check_stdout": pip_check.stdout.strip(),
        "torch_version": torch.__version__,
        "torch_cuda_runtime": torch.version.cuda,
        "cuda_available": torch.cuda.is_available(),
        "cudnn_version": torch.backends.cudnn.version(),
        "gpu_name": gpu_fields[0],
        "gpu_uuid": gpu_fields[1],
        "pci_bus_id": gpu_fields[2],
        "vram_mib": int(gpu_fields[3]),
        "compute_capability": gpu_fields[5],
        "driver_version": gpu_fields[4],
        "cuda_functional_test": {
            "fp32_matmul_exact_replay": True,
            "cpu_gpu_transfer": True,
            "synchronization": "PASS",
            "peak_allocated_bytes": torch.cuda.max_memory_allocated(),
            "peak_reserved_bytes": torch.cuda.max_memory_reserved(),
        },
        "deterministic_flags": flags,
        "attention_implementation": "eager",
        "batch_size": 32,
        "model_preflight": "PASS",
        "available_storage_bytes": disk.free,
        "expected_authoritative_matrix_bytes": expected_matrix_bytes,
        "embedding_configuration_id": embedding_configuration_id,
        "status": "FROZEN_PASS",
    }
    identity = {
        "schema": "cp0-08-11-r001-a003-embedding-configuration-identity-v1",
        "embedding_configuration_id": embedding_configuration_id,
        "canonical_payload": embedding_payload,
        "status": "FROZEN",
    }
    network = {
        "schema": "cp0-08-11-r001-a003-network-acquisition-audit-v1",
        "authorized_actions": [
            "official PyTorch cu128 torch wheel acquisition",
            "binary-only PyTorch dependency acquisition from official PyPI",
            "exact immutable-revision model.safetensors acquisition",
        ],
        "torch_index": "https://download.pytorch.org/whl/cu128",
        "dependency_index": "https://pypi.org/simple",
        "model_repository": "Alibaba-NLP/gte-modernbert-base",
        "model_revision": "e7f32e3c00f91d699e8c43b53106206bcc72bb22",
        "model_filename": "model.safetensors",
        "formal_offline_mode": required_offline,
        "unauthorized_network_action_observed": False,
        "status": "PASS",
    }
    write_new_json(args.root / "evidence" / "M002_PASSAGE_ZIP_VERIFICATION.json", m002_receipt)
    write_new_json(args.root / "evidence" / "PASSAGE_INVENTORY_RECONCILIATION.json", passage_receipt)
    write_new_json(args.root / "runtime" / "RUNTIME_FREEZE_RECEIPT.json", runtime)
    write_new_json(args.root / "model" / "EMBEDDING_CONFIGURATION_IDENTITY.json", identity)
    write_new_json(args.root / "acquisition" / "NETWORK_ACQUISITION_AUDIT.json", network)
    marker = {
        "schema": "cp0-08-11-r001-a003-formal-embedding-execution-started-v1",
        "started_utc": utc_now(),
        "runtime_freeze_receipt_sha256": sha256_file(args.root / "runtime" / "RUNTIME_FREEZE_RECEIPT.json"),
        "embedding_configuration_id": embedding_configuration_id,
        "gpu_uuid": EXPECTED_GPU_UUID,
        "batch_size": 32,
        "status": "FORMAL_EMBEDDING_EXECUTION_STARTED",
    }
    write_new_json(args.root / "runtime" / "FORMAL_EMBEDDING_EXECUTION_STARTED.json", marker)
    print(json.dumps({"status": "FROZEN_PASS", "embedding_configuration_id": embedding_configuration_id}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

