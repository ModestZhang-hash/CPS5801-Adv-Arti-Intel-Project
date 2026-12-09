"""Read-only source inspection for the authorized four-candidate audit."""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

DB = Path(r"D:\A811\r001\a003\work\hqan_passages.sqlite3")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    con = sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True)
    try:
        tables = [row[0] for row in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
        )]
        schemas = [
            {"name": name, "sql": sql}
            for name, sql in con.execute(
                "SELECT name, sql FROM sqlite_master WHERE type='table' ORDER BY name"
            )
        ]
        counts = {
            name: con.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0]
            for name in tables
        }
        print(json.dumps({
            "path": str(DB),
            "tables": tables,
            "schemas": schemas,
            "counts": counts,
        }, ensure_ascii=False, indent=2))
    finally:
        con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
