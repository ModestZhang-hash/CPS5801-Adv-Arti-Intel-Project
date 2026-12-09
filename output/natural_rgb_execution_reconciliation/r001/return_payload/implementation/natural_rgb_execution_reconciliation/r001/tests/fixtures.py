from __future__ import annotations

import copy
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def load_profile() -> dict:
    return json.loads((ROOT / "natural_rgb_profile.json").read_text(encoding="utf-8"))


def reserved_question() -> dict:
    return {
        "question_id": "RESERVED_RGB_DEV_001",
        "dataset": "RGB",
        "condition_id": "N",
        "question": "Which reserved-fixture answer is supported by the supplied passages?",
        "source_split": "reserved_development_fixture",
        "record_class": "NON_EMPIRICAL_TEST_ONLY",
        "empirical_execution": False,
    }


def frozen_generator_artifacts() -> dict:
    canonical_root = Path(
        r"D:\WKU_CIS\Advanced Artificial Intelligence\implementation\cp0_20\canonical_artifact_materialization\r001\canonical_artifacts"
    )
    prompt = json.loads(
        (canonical_root / "cp0_13_generator_prompt_v1.json").read_text(encoding="utf-8")
    )
    schema = json.loads(
        (canonical_root / "cp0_13_generator_output_schema_v1.json").read_text(encoding="utf-8")
    )
    return {
        "prompt": prompt,
        "schema": schema,
        "prompt_sha256": "cc95ea29f34a131720fe150da78e9349c049cbb7262568d33585b2ce6d72ce4b",
        "schema_sha256": "e705d26f68056fb6a4c011374de958f53e156ee2350d4bc46bb0af050898964f",
    }


class RetrievalFixture:
    def __init__(self, *, equal_content: bool = False) -> None:
        self.equal_content = equal_content
        self.calls: list[dict] = []
        self.mutate = None
        self._shared_package: dict | None = None

    def retrieve(
        self,
        *,
        question_record: dict,
        run_id: str,
        retrieval_seed: int,
        top_m: int,
        k: int,
        temperature: float,
    ) -> dict:
        self.calls.append(
            {
                "question_record": question_record,
                "run_id": run_id,
                "retrieval_seed": retrieval_seed,
                "top_m": top_m,
                "k": k,
                "temperature": temperature,
            }
        )
        prefix = "shared" if self.equal_content else str(retrieval_seed)
        candidates = [f"passage-{retrieval_seed}-{index:02d}" for index in range(1, 21)]
        passages = [
            {
                "passage_id": candidates[index],
                "document_id": f"document-{prefix}-{index + 1}",
                "source_id": f"source-{prefix}-{index + 1}",
                "text": f"Reserved evidence {prefix} item {index + 1}.",
                "retrieval_rank": index + 1,
            }
            for index in range(5)
        ]
        package = {
            "package_id": f"package-{retrieval_seed}",
            "package_record_id": f"package-record-{retrieval_seed}",
            "question_id": question_record["question_id"],
            "run_id": run_id,
            "retrieval_seed": retrieval_seed,
            "candidate_count": 20,
            "candidate_passage_ids": candidates,
            "passages": passages,
            "retrieval_configuration_id": "662dd1d9b213b6861fd97e4cdd364abe4348f61322a2ad1d1ef77a16ec432bf2",
            "index_identity_sha256": "076e05107208baf62959380f01fe5f1cd0e9f0c98e9dd87bfe435eb106ac7af6",
            "record_class": "NON_EMPIRICAL_TEST_ONLY",
        }
        if self.mutate is not None:
            package = self.mutate(copy.deepcopy(package), len(self.calls))
        return package


class ReusedObjectRetrievalFixture(RetrievalFixture):
    def retrieve(self, **kwargs: object) -> dict:
        package = super().retrieve(**kwargs)
        if self._shared_package is None:
            self._shared_package = package
        return self._shared_package
