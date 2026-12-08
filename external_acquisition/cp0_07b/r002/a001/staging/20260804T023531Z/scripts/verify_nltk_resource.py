from __future__ import annotations

import argparse
import hashlib
import json
import re
import stat
import zipfile
from pathlib import Path, PurePosixPath


EXPECTED_SIZE = 4319076
EXPECTED_SHA = "e57f64187974277726a3417ca6f181ec5403676c717672eef6a748a7b20e0106"
EXPECTED_ENGLISH = {"abbrev_types.txt", "collocations.tab", "ortho_context.tab", "sent_starters.txt"}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive", required=True)
    parser.add_argument("--http-receipt", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    path = Path(args.archive)
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if len(data) != EXPECTED_SIZE or digest != EXPECTED_SHA:
        raise SystemExit(f"BLOCKED_NLTK_RESOURCE_IDENTITY_MISMATCH:{len(data)}:{digest}")
    with zipfile.ZipFile(path) as archive:
        bad = archive.testzip()
        if bad:
            raise SystemExit(f"BLOCKED_NLTK_RESOURCE_CRC_FAILURE:{bad}")
        names = archive.namelist()
        if len(names) != len(set(names)):
            raise SystemExit("BLOCKED_NLTK_RESOURCE_DUPLICATE_MEMBER")
        for info in archive.infolist():
            pure = PurePosixPath(info.filename.replace("\\", "/"))
            mode = (info.external_attr >> 16) & 0xFFFF
            if pure.is_absolute() or ".." in pure.parts or re.match(r"^[A-Za-z]:", info.filename) or stat.S_ISLNK(mode):
                raise SystemExit(f"BLOCKED_NLTK_RESOURCE_UNSAFE_MEMBER:{info.filename}")
        english = {PurePosixPath(n).name for n in names if "/english/" in n.replace("\\", "/")}
        missing = sorted(EXPECTED_ENGLISH - english)
        if missing:
            raise SystemExit("BLOCKED_NLTK_RESOURCE_EXPECTED_ENGLISH_MEMBER_MISSING:" + ",".join(missing))
        member_count = len(names)
    http_receipt = json.loads(Path(args.http_receipt).read_text(encoding="utf-8"))
    output = {
        "schema": "cp0-07b-nltk-resource-acquisition-receipt-v1",
        "status": "PASS",
        "filename": "punkt_tab.zip",
        "byte_count": len(data),
        "sha256": digest,
        "crc_status": "PASS",
        "safe_zip_status": "PASS",
        "member_count": member_count,
        "expected_english_members": sorted(EXPECTED_ENGLISH),
        "expected_english_member_status": "PASS",
        "http_receipt": http_receipt,
    }
    Path(args.output).write_text(json.dumps(output, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"status": "PASS", "sha256": digest, "member_count": member_count}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
