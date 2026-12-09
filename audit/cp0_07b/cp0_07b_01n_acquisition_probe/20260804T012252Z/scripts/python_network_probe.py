from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import socket
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path


ALLOWED_HOSTS = {"pypi.org", "files.pythonhosted.org", "huggingface.co", "raw.githubusercontent.com"}
EXPECTED_WHEEL = "nltk-3.9.4-py3-none-any.whl"
USER_AGENT = "CP0-07B-01N-p001-bounded-probe/1.0"


class UnexpectedRedirectDomain(RuntimeError):
    pass


class SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        hostname = (urllib.parse.urlparse(newurl).hostname or "").lower()
        if hostname not in ALLOWED_HOSTS:
            raise UnexpectedRedirectDomain(hostname)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def native_code(exc: BaseException) -> int | None:
    candidates = [exc, getattr(exc, "reason", None), getattr(exc, "__cause__", None)]
    for item in candidates:
        if item is None:
            continue
        value = getattr(item, "winerror", None)
        if isinstance(value, int):
            return value
        value = getattr(item, "errno", None)
        if isinstance(value, int):
            return value
    text = str(exc)
    for code in (10013, 10060):
        if str(code) in text:
            return code
    return None


def classify(exc: BaseException) -> str:
    code = native_code(exc)
    text = str(exc).lower()
    if isinstance(exc, UnexpectedRedirectDomain):
        return "UNEXPECTED_REDIRECT_DOMAIN"
    if code == 10013:
        return "SOCKET_PERMISSION_DENIED_WINERROR_10013"
    if code == 10060:
        return "CONNECTION_TIMEOUT_WINERROR_10060"
    if isinstance(exc, socket.gaierror) or "name or service" in text or "getaddrinfo" in text:
        return "DNS_FAILURE"
    if isinstance(exc, (TimeoutError, socket.timeout)) or "timed out" in text:
        return "GENERAL_TIMEOUT"
    if isinstance(exc, ssl.SSLCertVerificationError) or "certificate verify failed" in text:
        return "TLS_CERTIFICATE_FAILURE"
    if isinstance(exc, ssl.SSLError):
        return "TLS_HANDSHAKE_FAILURE"
    if isinstance(exc, urllib.error.HTTPError):
        if exc.code == 407:
            return "PROXY_AUTHENTICATION_REQUIRED"
        if 400 <= exc.code < 500:
            return "HTTP_4XX"
        if 500 <= exc.code < 600:
            return "HTTP_5XX"
    if "proxy" in text:
        return "PROXY_FAILURE"
    if isinstance(exc, (ConnectionError, urllib.error.URLError, OSError)):
        return "TCP_CONNECTION_FAILURE"
    return "UNKNOWN_FAILURE"


def safe_message(exc: BaseException) -> str:
    text = str(exc)
    profile = str(Path.home())
    if profile:
        text = text.replace(profile, "%USERPROFILE%")
    text = re.sub(r"(?i)(https?://)([^/\s:@]+):([^/\s@]+)@", r"\1<redacted-credentials>@", text)
    text = re.sub(r"(?i)(authorization|cookie|password|passwd|token|secret|api[_-]?key)\s*[=:]\s*[^\s;]+", r"\1=<redacted>", text)
    text = re.sub(r"(?<![A-Za-z0-9])(?:\d{1,3}\.){3}\d{1,3}(?![A-Za-z0-9])", "<redacted-ip-address>", text)
    text = re.sub(r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", "<redacted-email>", text)
    return text[:2000]


def probe(opener, probe_root: Path, identifier: str, target_class: str, url: str | None, range_request: bool, validate_json: bool) -> dict:
    sample_path = probe_root / "samples" / "python" / f"{identifier}.bin"
    start_text = utc_now()
    started = time.monotonic()
    result = {
        "method": "python_urllib",
        "target_class": target_class,
        "target_hostname": (urllib.parse.urlparse(url).hostname if url else None),
        "operation_type": "RANGE_GET" if range_request else "FULL_GET",
        "status": "NOT_RUN_DUE_TO_PRIOR_REQUIRED_FAILURE" if not url else "UNKNOWN_FAILURE",
        "http_status": None,
        "exit_code": 0,
        "native_error_code": None,
        "start_utc": start_text,
        "end_utc": None,
        "elapsed_seconds": None,
        "response_byte_count": 0,
        "output_sha256": None,
        "final_allowed_hostname": None,
        "content_type": None,
        "content_length_reported": None,
        "temp_containment_result": "PASS",
        "sample_path": sample_path.relative_to(probe_root).as_posix(),
        "exception_type": None,
        "exception_message": None,
    }
    if not url:
        result["end_utc"] = utc_now()
        result["elapsed_seconds"] = 0.0
        return result
    try:
        headers = {"User-Agent": USER_AGENT, "Accept": "application/json,application/octet-stream;q=0.9,*/*;q=0.1"}
        if range_request:
            headers["Range"] = "bytes=0-4095"
        request = urllib.request.Request(url, headers=headers, method="GET")
        with opener.open(request, timeout=30) as response:
            final_url = response.geturl()
            final_host = (urllib.parse.urlparse(final_url).hostname or "").lower()
            if final_host not in ALLOWED_HOSTS:
                raise UnexpectedRedirectDomain(final_host)
            if range_request:
                data = response.read(4096)
            else:
                data = response.read()
            sample_path.write_bytes(data)
            result["http_status"] = int(response.status)
            result["final_allowed_hostname"] = final_host
            result["content_type"] = response.headers.get("Content-Type")
            result["content_length_reported"] = response.headers.get("Content-Length")
            result["response_byte_count"] = len(data)
            result["output_sha256"] = sha256_bytes(data)
            if validate_json:
                json.loads(data.decode("utf-8"))
            if range_request and (int(response.status) != 206 or len(data) == 0 or len(data) > 4096):
                result["status"] = "INVALID_RESPONSE_CONTENT"
            else:
                result["status"] = "SUCCESS"
    except BaseException as exc:
        result["status"] = classify(exc)
        result["exit_code"] = 1
        result["native_error_code"] = native_code(exc)
        result["exception_type"] = type(exc).__name__
        result["exception_message"] = safe_message(exc)
        if isinstance(exc, urllib.error.HTTPError):
            result["http_status"] = int(exc.code)
    finally:
        result["end_utc"] = utc_now()
        result["elapsed_seconds"] = round(time.monotonic() - started, 6)
    return result


def derive_wheel_url(metadata_path: Path) -> str | None:
    if not metadata_path.is_file():
        return None
    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    except Exception:
        return None
    for item in metadata.get("urls", []):
        if item.get("filename") == EXPECTED_WHEEL:
            url = item.get("url")
            if (urllib.parse.urlparse(url).hostname or "").lower() == "files.pythonhosted.org":
                return url
    return None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--probe-root", required=True)
    parser.add_argument("--result", required=True)
    parser.add_argument("--wheel-url")
    args = parser.parse_args()
    probe_root = Path(args.probe_root).resolve()
    result_path = Path(args.result).resolve()
    if probe_root not in result_path.parents:
        raise SystemExit("RESULT_PATH_OUTSIDE_PROBE_ROOT")
    opener = urllib.request.build_opener(SafeRedirectHandler())
    pypi_url = "https://pypi.org/pypi/nltk/3.9.4/json"
    hf_url = "https://huggingface.co/Alibaba-NLP/gte-modernbert-base/resolve/e7f32e3c00f91d699e8c43b53106206bcc72bb22/config.json"
    nltk_url = "https://raw.githubusercontent.com/nltk/nltk_data/gh-pages/packages/tokenizers/punkt_tab.zip"
    results = []
    metadata = probe(opener, probe_root, "pypi_metadata", "pypi_metadata", pypi_url, False, True)
    results.append(metadata)
    wheel_url = args.wheel_url or derive_wheel_url(probe_root / "samples" / "python" / "pypi_metadata.bin")
    results.append(probe(opener, probe_root, "nltk_wheel_range", "files_pythonhosted", wheel_url, True, False))
    results.append(probe(opener, probe_root, "hf_config", "huggingface_exact_revision", hf_url, False, True))
    results.append(probe(opener, probe_root, "punkt_tab_range", "nltk_raw_resource", nltk_url, True, False))
    output = {
        "schema": "cp0-07b-01n-python-network-probe-v1",
        "python_version": sys.version,
        "wheel_url_derived": wheel_url,
        "results": results,
    }
    result_path.write_text(json.dumps(output, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(output, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
