import hashlib


def canonical_bundle_identity(members):
    lines = []
    for member in sorted(members, key=lambda item: item["relative_path"]):
        lines.append(
            f'{member["relative_path"]}\t{int(member["byte_count"])}\t{member["sha256"].lower()}\n'
        )
    return hashlib.sha256("".join(lines).encode("utf-8")).hexdigest()


def select_solution(solutions):
    if not solutions:
        return {
            "materialization_status": "VERIFIED_MISSING",
            "resolution_form": "NO_VALID_RESOLUTION",
            "canonical_selected_solution": None,
            "equivalent_aliases": [],
            "historical_superseded_artifacts": [],
        }
    ordered = sorted(solutions, key=lambda item: (int(item["authority_rank"]), item["path"]))
    best_rank = int(ordered[0]["authority_rank"])
    peers = [item for item in ordered if int(item["authority_rank"]) == best_rank]
    identities = {item["canonical_solution_sha256"] for item in peers}
    superseded = [item["path"] for item in ordered if int(item["authority_rank"]) > best_rank]
    if len(identities) > 1:
        return {
            "materialization_status": "AMBIGUOUS",
            "resolution_form": "NO_VALID_RESOLUTION",
            "canonical_selected_solution": None,
            "equivalent_aliases": [],
            "historical_superseded_artifacts": superseded,
            "competing_solutions": [item["path"] for item in peers],
        }
    selected = peers[0]
    return {
        "materialization_status": "VERIFIED_PRESENT",
        "resolution_form": selected.get("resolution_form", "SINGLE_CANONICAL_ARTIFACT"),
        "canonical_selected_solution": selected["path"],
        "canonical_solution_sha256": selected["canonical_solution_sha256"],
        "equivalent_aliases": [item["path"] for item in peers[1:]],
        "historical_superseded_artifacts": superseded,
        "equivalence_basis": "same canonical solution identity at accepted authority rank",
    }

