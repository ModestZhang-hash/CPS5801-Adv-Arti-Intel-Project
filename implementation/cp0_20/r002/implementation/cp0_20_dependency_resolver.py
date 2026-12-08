import json
from dataclasses import asdict, dataclass
from pathlib import Path

from implementation.canonical_io import sha256_file
from implementation.cp0_20_dependency_classifier import derive_classification


@dataclass(frozen=True)
class CandidateEvidence:
    absolute_path: str
    artifact_role: str
    authoritative: bool
    byte_count: int
    evidence_role: str
    lineage_evidence: tuple[str, ...]
    manifest_path: str | None
    negative_evidence: bool
    parent_identity: str
    project_relative_path: str
    qualification: str
    sha256: str
    sidecar_path: str | None


@dataclass(frozen=True)
class ResolutionResult:
    materialization_status: str
    selected_candidates: tuple[CandidateEvidence, ...]
    historical_candidates: tuple[CandidateEvidence, ...]
    blocking_reason: str | None


def _within(path: Path, root: Path) -> bool:
    return path == root or root in path.parents


def _matching_sidecar(path: Path, digest: str, project_root: Path) -> Path | None:
    candidates = (Path(str(path) + ".sha256"), path.with_suffix(".sha256"))
    for sidecar in candidates:
        if not sidecar.is_file():
            continue
        resolved = sidecar.resolve()
        if not _within(resolved, project_root):
            raise ValueError(f"PATH_ESCAPE:{resolved}")
        first = sidecar.read_text(encoding="utf-8", errors="strict").strip().split()
        if first and first[0].lower() == digest:
            return sidecar
    return None


def _matching_manifest(path: Path, digest: str, project_root: Path) -> Path | None:
    for manifest in sorted(path.parent.glob("*manifest*.json"), key=lambda item: item.name):
        resolved = manifest.resolve()
        if not _within(resolved, project_root) or manifest.stat().st_size > 50 * 1024 * 1024:
            continue
        try:
            value = json.loads(manifest.read_text(encoding="utf-8", errors="strict"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            continue
        rendered = json.dumps(value, ensure_ascii=False, sort_keys=True)
        if path.name in rendered and digest in rendered.lower():
            return manifest
    return None


def discover_candidates(project_root: Path, role: dict) -> tuple[CandidateEvidence, ...]:
    root = project_root.resolve(strict=True)
    terms = tuple(str(term).lower() for term in role.get("filename_terms", (role["artifact_role"],)))
    discovered: list[CandidateEvidence] = []
    seen: set[Path] = set()
    for relative_root in role.get("search_roots", (".",)):
        search_root = (root / relative_root).resolve()
        if not _within(search_root, root):
            raise ValueError(f"SEARCH_ROOT_ESCAPE:{search_root}")
        if not search_root.is_dir():
            continue
        for path in search_root.rglob("*"):
            if not path.is_file() or path.suffix.lower() == ".sha256":
                continue
            resolved = path.resolve()
            if not _within(resolved, root):
                raise ValueError(f"PATH_ESCAPE:{resolved}")
            if resolved in seen:
                continue
            project_relative = resolved.relative_to(root).as_posix()
            lowered = project_relative.lower()
            if lowered == "implementation/cp0_20/r002" or lowered.startswith("implementation/cp0_20/r002/"):
                continue
            if "confirmatory" in lowered or "reserve" in lowered:
                continue
            if not all(term in lowered for term in terms):
                continue
            seen.add(resolved)
            digest = sha256_file(resolved)
            negative = ("blocked" in lowered or "missing" in lowered) and resolved.suffix.lower() in {".json", ".md", ".txt"}
            sidecar = _matching_sidecar(resolved, digest, root)
            manifest = _matching_manifest(resolved, digest, root)
            authoritative = not negative and (sidecar is not None or manifest is not None)
            lineage = tuple(value for value in (
                f"sidecar:{sidecar.relative_to(root).as_posix()}" if sidecar else None,
                f"manifest:{manifest.relative_to(root).as_posix()}" if manifest else None,
            ) if value)
            discovered.append(CandidateEvidence(
                absolute_path=str(resolved),
                artifact_role=role["artifact_role"],
                authoritative=authoritative,
                byte_count=resolved.stat().st_size,
                evidence_role="negative_historical_report" if negative else "candidate_artifact",
                lineage_evidence=lineage,
                manifest_path=str(manifest) if manifest else None,
                negative_evidence=negative,
                parent_identity=str(resolved.parent),
                project_relative_path=project_relative,
                qualification="accepted content identity and lineage" if authoritative else "not authoritative for materialization",
                sha256=digest,
                sidecar_path=str(sidecar) if sidecar else None,
            ))
    return tuple(sorted(discovered, key=lambda item: item.project_relative_path))


def resolve_role(role: dict, candidates: tuple[CandidateEvidence, ...], governance: dict) -> ResolutionResult:
    del governance
    owner = role["lifecycle_owner"]
    if owner == "CP0_20_R002":
        return ResolutionResult("NOT_YET_CREATED", (), (), None)
    if owner == "NOT_APPLICABLE":
        return ResolutionResult("NOT_APPLICABLE", (), (), None)
    accepted = tuple(candidate for candidate in candidates if candidate.authoritative and not candidate.negative_evidence)
    historical = tuple(candidate for candidate in candidates if candidate.negative_evidence)
    hashes = {candidate.sha256 for candidate in accepted}
    if len(hashes) > 1:
        return ResolutionResult("AMBIGUOUS", accepted, historical, "Multiple equally authoritative candidates have different content identities.")
    if len(hashes) == 1:
        return ResolutionResult("VERIFIED_PRESENT", accepted, historical, None)
    return ResolutionResult("VERIFIED_MISSING", (), historical, "Accepted artifact bytes with verified sidecar or manifest lineage were not uniquely discovered.")


def _evidence(candidate: CandidateEvidence) -> dict:
    value = asdict(candidate)
    value["lineage_evidence"] = list(value["lineage_evidence"])
    return value


def resolve_all(project_root: Path, catalog, governance: dict) -> dict:
    requirements = []
    search_count = 0
    for role in catalog:
        owner = role["lifecycle_owner"]
        candidates: tuple[CandidateEvidence, ...] = ()
        if owner == "UPSTREAM":
            search_count += 1
            candidates = discover_candidates(project_root, role)
        decision = governance.get(role["dependency_id"], {}) if governance else {}
        result = resolve_role(role, candidates, decision)
        requirements.append({
            "artifact_evidence": [_evidence(item) for item in result.selected_candidates],
            "artifact_role": role["artifact_role"],
            "blocking_effects": list(role.get("downstream_blockers", ())) if result.blocking_reason else [],
            "blocking_reason": result.blocking_reason,
            "dependency_id": role["dependency_id"],
            "derived_classification": derive_classification(owner, result.materialization_status),
            "historical_evidence": [_evidence(item) for item in result.historical_candidates],
            "lifecycle_owner": owner,
            "materialization_status": result.materialization_status,
            "preserved_qualifications": list(decision.get("preserved_qualifications", ())),
            "selected_local_artifacts": [item.project_relative_path for item in result.selected_candidates],
        })
    return {"artifact_requirements": requirements, "search_count": search_count}
