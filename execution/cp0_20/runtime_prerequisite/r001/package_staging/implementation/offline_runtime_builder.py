"""Construct commands that can only install from a sealed local wheelhouse."""

from pathlib import Path


def offline_install_command(python: Path, wheelhouse: Path, lockfile: Path) -> list[str]:
    return [
        str(python), "-m", "pip", "install", "--no-index",
        "--find-links", str(wheelhouse), "--require-hashes", "-r", str(lockfile),
    ]
