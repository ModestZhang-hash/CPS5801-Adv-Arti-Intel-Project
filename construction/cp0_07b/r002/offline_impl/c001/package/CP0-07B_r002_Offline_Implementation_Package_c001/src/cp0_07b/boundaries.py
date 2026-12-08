from __future__ import annotations


VALID_MODES = {"SyntheticOnly", "Discover", "PreflightOnly", "Execute"}


def authorize_mode(mode: str, authorization: object | None) -> str:
    if mode not in VALID_MODES:
        raise ValueError(f"unknown mode: {mode}")
    if mode == "SyntheticOnly":
        return mode
    if authorization is None:
        raise PermissionError(f"{mode} requires an external governing-Chat authorization file")
    raise PermissionError("production authorization validation is intentionally unavailable in this construction package")
