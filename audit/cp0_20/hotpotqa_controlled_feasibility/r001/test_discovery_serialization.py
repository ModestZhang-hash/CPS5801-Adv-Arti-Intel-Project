"""Regression test for deterministic JSON-safe candidate metadata."""

from full_corpus_discovery import json_candidate_meta


def test_candidate_titles_are_sorted_json_array() -> None:
    value = json_candidate_meta({"question": "q", "gold": "g", "wrong": None, "titles": {"z", "a"}})
    assert value == {"question": "q", "gold": "g", "wrong": None, "titles": ["a", "z"]}


if __name__ == "__main__":
    test_candidate_titles_are_sorted_json_array()
    print("PASS")
