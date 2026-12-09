"""Validate the exact mandatory dependency closure for the target host."""

from __future__ import annotations

from typing import Any

from pip._vendor.packaging.markers import default_environment
from pip._vendor.packaging.requirements import Requirement

from common import normalize_name


def build_dependency_graph(distributions: list[dict[str, Any]], root_name: str, extras: tuple[str, ...] = ()) -> dict[str, Any]:
    by_name: dict[str, dict[str, Any]] = {}
    for item in distributions:
        name = normalize_name(item["normalized_name"])
        if name in by_name:
            raise ValueError(f"duplicate competing distribution: {name}")
        by_name[name] = item
    root = normalize_name(root_name)
    if root not in by_name:
        raise ValueError(f"root distribution missing: {root}")
    environment = default_environment()
    environment.update({"python_version": "3.13", "python_full_version": "3.13.14", "sys_platform": "win32", "platform_machine": "AMD64", "extra": ""})
    edges: dict[str, list[str]] = {}
    parent_requirements: dict[str, list[str]] = {name: [] for name in by_name}
    for name, item in by_name.items():
        children: list[str] = []
        for raw in item.get("requires_dist", []):
            requirement = Requirement(raw)
            include = requirement.marker is None or requirement.marker.evaluate(environment)
            if not include:
                continue
            child = normalize_name(requirement.name)
            if child not in by_name or not requirement.specifier.contains(by_name[child]["version"], prereleases=True):
                raise ValueError(f"unsatisfied dependency: {name} -> {raw}")
            children.append(child)
            parent_requirements[child].append(f"{name}: {raw}")
        edges[name] = sorted(set(children))
    reachable: set[str] = set()
    pending = [root]
    while pending:
        current = pending.pop()
        if current in reachable:
            continue
        reachable.add(current)
        pending.extend(edges[current])
    unreachable = sorted(set(by_name) - reachable)
    if unreachable:
        raise ValueError(f"unreachable wheel distributions prohibited: {unreachable}")
    return {
        "schema": "cp0_20_runtime_dependency_graph_v1",
        "root": root,
        "extras": list(extras),
        "edges": edges,
        "reachable": sorted(reachable, key=lambda x: (x != root, x)),
        "parent_requirements": parent_requirements,
        "distribution_count": len(by_name),
        "pass": True,
    }
