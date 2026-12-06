"""Variant tags read from document structure (docmem.facts.variant_tag / apply_variant_tags)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from docmem.facts import apply_variant_tags, variant_tag  # noqa: E402

V = ["P40", "P40.5", "P60"]


def test_whole_word_match_tells_close_names_apart():
    assert variant_tag(V, section_path="P40 › Ratings") == "P40"
    assert variant_tag(V, section_path="P40.5 › Ratings") == "P40.5"
    assert variant_tag(V, section_path="P400 series") is None
    assert variant_tag(V, section_path="p60 maintenance") == "P60"  # case-insensitive


def test_most_specific_level_wins_and_comparisons_stay_untagged():
    assert variant_tag(V, section_path="Seals", doc_title="P60 manual") == "P60"
    assert variant_tag(V, section_path="P40 vs P60", doc_title="P60 manual") is None
    assert variant_tag(V, section_path="Overview", doc_title="Platform",
                       uri="file:///corpus/p60/config.yaml") == "P60"
    assert variant_tag([], section_path="P40") is None


def test_apply_variant_tags_marks_the_basis():
    facts = [{"scope_tag": "common", "provenance": {"section_path": "P40 › Ratings", "doc_title": "P40"}},
             {"scope_tag": "P60", "provenance": {"section_path": "Overview", "doc_title": "Platform"}}]
    apply_variant_tags(facts, V)
    assert (facts[0]["scope_tag"], facts[0]["scope_tag_basis"]) == ("P40", "structure")
    assert (facts[1]["scope_tag"], facts[1]["scope_tag_basis"]) == ("P60", "model")
