import hashlib
from pathlib import Path


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _key(record):
    return f'{record["root_kind"]}:{record["relative_path"]}'


def compare_inventory_records(pre_records, post_records):
    pre = {_key(item): item for item in pre_records}
    post = {_key(item): item for item in post_records}
    changed = sorted(
        key for key in pre.keys() & post.keys()
        if (pre[key]["byte_count"], pre[key]["sha256"]) != (post[key]["byte_count"], post[key]["sha256"])
    )
    added = sorted(post.keys() - pre.keys())
    removed = sorted(pre.keys() - post.keys())
    return {
        "pass": not changed and not added and not removed,
        "pre_file_count": len(pre),
        "post_file_count": len(post),
        "changed": changed,
        "added": added,
        "removed": removed,
    }


def recompute_from_pre(pre_inventory, new_namespace):
    project_root = Path(pre_inventory["project_root"])
    new_namespace = Path(new_namespace).resolve()
    project_records = []
    for path in sorted(project_root.rglob("*")):
        if not path.is_file():
            continue
        try:
            path.resolve().relative_to(new_namespace)
            continue
        except ValueError:
            pass
        project_records.append({
            "root_kind": "PROJECT_ROOT",
            "root": str(project_root),
            "relative_path": path.relative_to(project_root).as_posix(),
            "byte_count": path.stat().st_size,
            "sha256": sha256_file(path),
        })
    external_records = []
    for item in pre_inventory["files"]:
        if item["root_kind"] != "EXTERNAL_A003_ALLOWLIST":
            continue
        path = Path(item["root"]) / item["relative_path"]
        if path.is_file():
            external_records.append({
                "root_kind": item["root_kind"],
                "root": item["root"],
                "relative_path": item["relative_path"],
                "byte_count": path.stat().st_size,
                "sha256": sha256_file(path),
            })
    return project_records + external_records

