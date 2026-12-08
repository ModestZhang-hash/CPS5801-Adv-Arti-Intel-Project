"""Phase A command construction and exact URL allowlisting."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import urlparse


ALLOWED_HOSTS = frozenset({"pypi.org", "files.pythonhosted.org"})


def assert_allowed_url(url: str) -> str:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or host not in ALLOWED_HOSTS or parsed.username or parsed.password:
        raise ValueError(f"network URL outside Phase A allowlist: {url}")
    return host


def download_command(python: Path, wheelhouse: Path) -> list[str]:
    return [
        str(python), "-m", "pip", "--isolated", "--disable-pip-version-check", "download",
        "--index-url", "https://pypi.org/simple",
        "--only-binary=:all:", "--no-cache-dir",
        "--dest", str(wheelhouse), "openai==2.48.0",
    ]
