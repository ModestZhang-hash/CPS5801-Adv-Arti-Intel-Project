"""Offline exact token counter bound to the accepted a003 tokenizer."""

from __future__ import annotations

import json
import os
from pathlib import Path
import socket
import sys


MODEL_ROOT = Path(r"D:\A811\r001\a003\model\frozen_model")


def main() -> None:
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    attempts: list[str] = []
    original_connect = socket.socket.connect

    def denied_connect(self, address):  # type: ignore[no-untyped-def]
        attempts.append(repr(address))
        raise RuntimeError("NETWORK_DENIED_IN_TOKEN_COUNTER")

    socket.socket.connect = denied_connect
    try:
        from transformers import AutoTokenizer

        request = json.loads(sys.stdin.read())
        if set(request) != {"texts"} or not isinstance(request["texts"], list):
            raise ValueError("token counter accepts only a texts list")
        tokenizer = AutoTokenizer.from_pretrained(MODEL_ROOT, local_files_only=True)
        counts = [len(tokenizer.encode(str(text), add_special_tokens=False)) for text in request["texts"]]
        result = {"counts": counts, "network_calls": 0, "network_attempts": attempts}
        sys.stdout.write(json.dumps(result, sort_keys=True, separators=(",", ":")))
    finally:
        socket.socket.connect = original_connect


if __name__ == "__main__":
    main()
