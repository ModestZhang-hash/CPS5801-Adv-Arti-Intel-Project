"""Phase-B process guard: record and block any attempted socket connection."""

from __future__ import annotations

import datetime as _datetime
import json as _json
import os as _os
import socket as _socket


_LOG = _os.environ.get("CP020_NETWORK_GUARD_LOG")


def _record(operation, address):
    if _LOG:
        record = {
            "timestamp_utc": _datetime.datetime.now(_datetime.timezone.utc).isoformat(),
            "pid": _os.getpid(),
            "operation": operation,
            "address_repr": repr(address),
        }
        descriptor = _os.open(_LOG, _os.O_APPEND | _os.O_CREAT | _os.O_WRONLY, 0o600)
        try:
            _os.write(descriptor, (_json.dumps(record, sort_keys=True) + "\n").encode("utf-8"))
        finally:
            _os.close(descriptor)
    raise RuntimeError("BLOCKED_PHASE_B_NETWORK_VIOLATION")


def _blocked_create_connection(address, *args, **kwargs):
    return _record("socket.create_connection", address)


def _blocked_connect(self, address):
    return _record("socket.socket.connect", address)


def _blocked_connect_ex(self, address):
    return _record("socket.socket.connect_ex", address)


_socket.create_connection = _blocked_create_connection
_socket.socket.connect = _blocked_connect
_socket.socket.connect_ex = _blocked_connect_ex
