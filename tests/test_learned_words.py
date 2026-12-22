"""A word learned from one search must not take over later searches (the "card" bug).

One librarian searched the single word "card" and read a hit. The word became a permanent alias, and its
passages were then ranked above every better match for every later query that contained it, for all users.
"""

import asyncio
import json

import pytest

pytest.importorskip("nanolance")

from docmem import catalog, store, surf
from test_surf import _build_corpus_kb, _run


@pytest.mark.parametrize("term", ["card", "cards", "status", "the power", "which", "battery", "turnstile"])
def test_plain_words_are_not_learned(tmp_path, term):
    assert not catalog.learnable(term)
    assert catalog.record_learned(tmp_path, term, ["p1"], source="read") == 0
    assert not (tmp_path / catalog.SIDECAR_NAME).exists()


@pytest.mark.parametrize("term", ["MulticamSplitter", "OPD", "CAB-204", "helical antenna", "star tracker"])
def test_names_and_phrases_are_learned(tmp_path, term):
    assert catalog.learnable(term)
    assert catalog.record_learned(tmp_path, term, ["p1"], source="read") == 1


def test_a_person_can_still_pin_a_plain_word(tmp_path):
    assert catalog.record_learned(tmp_path, "turnstile", ["p1"], source="pin") == 1


@pytest.mark.parametrize("term,query,hit", [
    ("card", "discard the data", False), ("card", "battery card", True),
    ("star tracker", "star trackers", False), ("star tracker", "where is the star tracker?", True),
])
def test_aliases_match_whole_words(term, query, hit):
    assert catalog.whole_words(term, query) is hit


def _alias_on_wrong_passage(kb, db, term):
    """The state an older docmem left behind: ``term`` points at the harness page only."""
    rows = [catalog._flat_row(r) for r in kb._rows(kb._nodes, "type = 'DocPassage'")]
    wrong = [r for r in rows if "harness" in r["name"]]
    (db / catalog.SIDECAR_NAME).write_text("".join(
        json.dumps({"op": "learn", "term": term, "norm": term, "passage_id": str(r["id"]), "source": "read"}) + "\n"
        for r in wrong))
    return {str(r["id"]) for r in wrong}


def test_an_old_learned_word_does_not_outrank_the_better_match(tmp_path, monkeypatch):
    db, kb = _build_corpus_kb(tmp_path, monkeypatch)
    q = "primary pyro-fuse opens under short-circuit fault"
    clean = _run(surf.find(kb, q, session="a", no_learn=True))["hits"]
    wrong = _alias_on_wrong_passage(kb, db, "fault")
    after = _run(surf.find(kb, q, session="b", no_learn=True))["hits"]
    assert clean[0]["id"] not in wrong
    assert [h["id"] for h in after] == [h["id"] for h in clean]


def test_an_alias_inside_a_longer_question_adds_a_hit_but_does_not_lead(tmp_path, monkeypatch):
    db, kb = _build_corpus_kb(tmp_path, monkeypatch)
    q = "primary pyro-fuse opens under short-circuit fault"
    first = _run(surf.find(kb, q, session="a", no_learn=True))["hits"][0]["id"]
    _alias_on_wrong_passage(kb, db, "short-circuit fault")
    assert _run(surf.find(kb, q, session="b", no_learn=True))["hits"][0]["id"] == first


def test_prune_common_removes_words_learned_by_older_versions(tmp_path, monkeypatch):
    db, kb = _build_corpus_kb(tmp_path, monkeypatch)
    _alias_on_wrong_passage(kb, db, "fault")
    catalog.record_learned(db, "MulticamSplitter", ["p1"], source="read")
    res = _run(catalog.prune_learned(kb, common_only=True))
    assert res["pruned_terms"] == ["fault"]
    assert list(catalog.active_terms(db, kb)) == ["multicamsplitter"]
