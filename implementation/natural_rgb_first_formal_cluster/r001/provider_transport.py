"""Official OpenAI SDK transport guarded by immutable request controls."""

from __future__ import annotations

import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class ProviderBlocked(RuntimeError):
    pass


SDK_SITE = Path(r"D:\WKU_CIS\Advanced Artificial Intelligence\runtime\cp0_20\openai_2_48_0_py31314_win_amd64_r001\Lib\site-packages")
BASE_URL = "https://api.openai.com/v1"
ENDPOINT = "POST /v1/chat/completions"


def transport_prerequisites() -> dict[str, Any]:
    return {
        "credential_name_present": "OPENAI_API_KEY" in os.environ,
        "sdk_runtime_present": (SDK_SITE / "openai" / "__init__.py").is_file(),
        "official_base_url": BASE_URL,
        "network_attempt_count": 0,
        "provider_attempt_count": 0,
        "credential_value_accessed": False,
    }


def prepare_dispatch(request: dict[str, Any], controls: dict[str, Any]) -> dict[str, Any]:
    for key in ("request_plan_id", "manifest_id", "reservation_id", "authorization_id"):
        if not isinstance(request.get(key), str) or request.get(key) != controls.get(key):
            raise ProviderBlocked(f"dispatch control mismatch: {key}")
    if not isinstance(request.get("request_body"), dict):
        raise ProviderBlocked("request body missing")
    return {
        "endpoint": ENDPOINT,
        "base_url": BASE_URL,
        "request_plan_id": request["request_plan_id"],
        "request_body": request["request_body"],
    }


def dispatch_chat_completion(request: dict[str, Any], controls: dict[str, Any], client_request_id: str) -> dict[str, Any]:
    prepared = prepare_dispatch(request, controls)
    prerequisites = transport_prerequisites()
    if not prerequisites["sdk_runtime_present"]:
        raise ProviderBlocked("accepted OpenAI SDK runtime unavailable")
    if not prerequisites["credential_name_present"]:
        raise ProviderBlocked("BLOCKED_PROVIDER_CREDENTIAL_OR_BILLING")
    if str(SDK_SITE) not in sys.path:
        sys.path.insert(0, str(SDK_SITE))
    from openai import OpenAI

    client = OpenAI(base_url=BASE_URL)
    start_utc = datetime.now(timezone.utc).isoformat()
    started = time.monotonic_ns()
    response = client.chat.completions.with_raw_response.create(
        **prepared["request_body"],
        extra_headers={"X-Client-Request-Id": client_request_id},
    )
    parsed = response.parse()
    ended = time.monotonic_ns()
    safe_headers = {
        key.casefold(): value
        for key, value in response.headers.items()
        if key.casefold() in {"x-request-id", "openai-processing-ms", "x-ratelimit-limit-requests", "x-ratelimit-remaining-requests", "x-ratelimit-reset-requests", "x-ratelimit-limit-tokens", "x-ratelimit-remaining-tokens", "x-ratelimit-reset-tokens"}
    }
    return {
        "dispatch_start_timestamp": start_utc,
        "dispatch_end_timestamp": datetime.now(timezone.utc).isoformat(),
        "latency_ms": (ended - started) // 1_000_000,
        "http_status": response.status_code,
        "server_request_id": safe_headers.get("x-request-id"),
        "rate_limit_headers": safe_headers,
        "raw_response": parsed.model_dump(mode="json"),
    }
