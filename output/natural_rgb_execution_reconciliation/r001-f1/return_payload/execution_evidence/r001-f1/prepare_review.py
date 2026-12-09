"""Create a bounded parent-to-derived review diff without importing the parent."""
from pathlib import Path
import difflib
import json

ROOT = Path(r"D:\WKU_CIS\Advanced Artificial Intelligence")
PARENT = ROOT / "implementation/natural_rgb_execution_reconciliation/r001"
DERIVED = ROOT / "implementation/natural_rgb_execution_reconciliation/r001-f1"
E = ROOT / "execution/natural_rgb_execution_reconciliation/r001-f1"
names = sorted({p.relative_to(PARENT).as_posix() for p in PARENT.rglob("*") if p.is_file()} | {p.relative_to(DERIVED).as_posix() for p in DERIVED.rglob("*") if p.is_file()})
diff = []
changed = []
for name in names:
    old, new = PARENT / name, DERIVED / name
    before = old.read_text(encoding="utf-8").splitlines(keepends=True) if old.exists() else []
    after = new.read_text(encoding="utf-8").splitlines(keepends=True) if new.exists() else []
    if before != after:
        changed.append(name)
        diff.extend(difflib.unified_diff(before, after, fromfile="a/r001/" + name if old.exists() else "/dev/null", tofile="b/r001-f1/" + name, n=5))
with (E / "REVIEW_PARENT_TO_DERIVED.diff").open("x", encoding="utf-8", newline="\n") as handle:
    handle.write("".join(diff))
print(json.dumps({"changed_files": changed, "review_diff": str(E / "REVIEW_PARENT_TO_DERIVED.diff")}))
