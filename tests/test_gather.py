"""docmem gather: code runs the steps, the model only picks numbers; its replies can never change a fact."""

import json

import pytest

pytest.importorskip("nanolance")

from docmem import gather
from test_surf import _run
from test_sysmap import rig  # noqa: F401  (fixture)


class Scripted:
    """Picks the list items that contain a word; words searches; or replies with whatever it is given."""

    def __init__(self, word="", reply=None):
        self.word, self.reply, self.prompts = word, reply, []

    def complete(self, system, user, max_tokens=None, reasoning_effort=None):
        self.prompts.append(user)
        if self.reply is not None:
            return self.reply
        if '"searches"' in user:
            return '```json\n{"searches": ["camera cable rating", "harness"]}\n```'
        listing = user.split("\n\nRequest:")[0].splitlines()[1:]
        return json.dumps({"pick": [int(x.split(".")[0]) for x in listing if self.word in x.lower()]})


def test_facts_are_copied_with_their_line(rig):  # noqa: F811
    _, _, kb, _, _ = rig
    res = _run(gather.gather(kb, Scripted("4.5 a"), "What is the rating of the camera cable?"))
    assert res["facts"] and all("4.5 A" in x["text"] for x in res["facts"])
    lines = [x for x in res["facts"] if x["source"].startswith("corpus/")]
    assert lines and all(x["source"].rsplit(":", 1)[1].isdigit() for x in lines)
    assert "Camera cable" in res["components"]  # named in the request, whatever the model picks
    text = gather.render(res)
    assert "4.5 A" in text and "Searched: camera cable rating; harness" in text


@pytest.mark.parametrize("reply", ["", "I cannot do that.", '{"pick": [99, 0, -3]}', '{"pick": "none"}'])
def test_a_useless_reply_selects_nothing_and_never_invents(rig, reply):  # noqa: F811
    _, _, kb, _, _ = rig
    res = _run(gather.gather(kb, Scripted(reply=reply), "What is the rating of the camera cable?"))
    assert res["facts"] == [] and "No line in the knowledge base was selected" in gather.render(res)


def test_a_model_that_raises_is_counted(rig):  # noqa: F811
    class Empty(Scripted):
        def complete(self, *a, **k):
            raise ValueError("the model returned an empty answer")

    _, _, kb, _, _ = rig
    res = _run(gather.gather(kb, Empty(), "camera cable"))
    assert res["failed_calls"] == res["calls"] > 0 and "something may be missing" in gather.render(res)


def test_a_reply_cut_off_in_the_middle_counts_up_to_there():
    ask = gather.Picker(Scripted(reply='{"pick": [2, 1, 2, 7'), "x")
    assert ask.pick("t", ["a", "b", "c"], "Pick.") == [1, 0]


def test_it_works_without_a_map(tmp_path, monkeypatch):
    from test_surf import _build_corpus_kb

    _, kb = _build_corpus_kb(tmp_path, monkeypatch)
    res = _run(gather.gather(kb, Scripted("cab-204"), "Where does cable CAB-204 go?"))
    assert res["facts"] and res["components"] == [] and res["documents"] == []


def test_code_compares_tables():
    def rows(*texts):
        return gather.table([{"text": f"Row {i}: {t}", "source": "x"} for i, t in enumerate(texts, 2)])

    a = rows("name=pump; title=Pump; cpu=m0", "name=fan; title=Fan; cpu=m0", "name=valve; title=Valve; cpu=m4")
    b = rows("name=pump; title=Pump; cpu=m7", "name=valve; title=Valve; cpu=m4")
    said = [x["text"] for x in gather.compare("unit_a/cards.csv", a, "unit_b/cards.csv", b)]
    assert said[0] == "In unit_a/cards.csv but not in unit_b/cards.csv: fan (Fan)" and said[1].endswith(": none")
    assert "pump: cpu m0 / m7" in said[2] and said[3] == "The same in both: valve"
    assert gather.compare("a", a, "b", rows("id=pump; cpu=m0")) == [] == gather.compare("a", a, "b", {})


def test_long_prose_is_offered_in_pieces_the_model_sees_whole():
    text = " ".join(f"Sentence number {i} says something about the rotor." for i in range(40))
    parts = gather._pieces(text)
    assert " ".join(parts) == text and max(map(len, parts)) <= gather.LINE_CHARS


def test_the_nearest_lines_are_kept_in_order_and_every_source_keeps_some(rig):  # noqa: F811
    _, _, kb, _, _ = rig
    items = [{"text": f"filler text {i}", "source": f"doc{i % 4}:{i}"} for i in range(60)]
    got = _run(gather._nearest(kb, ["rotor speed"], items, 20))
    assert len(got) == 20 and got == [x for x in items if x in got]
    assert {x["source"].split(":")[0] for x in got} == {"doc0", "doc1", "doc2", "doc3"}


def test_a_row_shared_by_several_tables_is_one_line():
    got = gather._merged([{"text": "Row 3: name=pump; cpu=m0", "source": "unit_a/cards.csv:3"},
                          {"text": "Row 7: name=pump; cpu=m0", "source": "unit_b/cards.csv:7"},
                          {"text": "Row 8: name=fan", "source": "unit_b/cards.csv:8"}])
    assert got == [{"text": "name=pump; cpu=m0", "source": "unit_a/cards.csv:3, unit_b/cards.csv:7"},
                   {"text": "name=fan", "source": "unit_b/cards.csv:8"}]
    assert gather._documents(got[0]["source"]) == "unit_a/cards.csv, unit_b/cards.csv"


@pytest.mark.parametrize("request_,yes", [
    ("What are the differences between unit A and unit B?", True), ("Which cards does unit B have that unit A does not have?", True),
    ("List all pumps with their addresses.", False), ("How is the valve block connected?", False)])
def test_a_comparison_is_recognised_by_its_words(request_, yes):
    assert bool(gather.COMPARING.search(request_)) is yes


def test_every_query_gets_its_share_of_the_lines():
    import numpy as np

    class Kb:
        async def embed_text(self, texts):  # the first letter is the subject
            return [np.eye(26)[ord(t[0]) - 97] + 0.01 for t in texts]

    items = [{"text": f"pump fact {i}", "source": f"doc:{i}"} for i in range(50)]
    items += [{"text": f"fan fact {i}", "source": f"doc:{i + 50}"} for i in range(8)]
    got = _run(gather._nearest(Kb(), ["pump", "fan"], items, 20))
    assert len(got) == 20 and sum(x["text"].startswith("fan") for x in got) >= 8
