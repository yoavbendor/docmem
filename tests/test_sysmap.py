"""The system map: extraction checks, joining, growth by new documents and by readers, bounded overview."""

import copy
import json
import threading
import time

import numpy as np
import pytest

pytest.importorskip("nanolance")

from docmem import index, llm, mapstore, surf, sysmap
from test_surf import _build_corpus_kb, _run, _scan_lines


class FakeChat:
    """Answers each of the map's three prompts from a small script, and records what it was asked."""

    def __init__(self):
        self.usage, self.asked = {"calls": 0}, []

    def complete(self, system, user, max_tokens=None, reasoning_effort=None):
        self.usage["calls"] += 1
        self.asked.append((system[:12], user))
        if system == sysmap.EXTRACT:
            return json.dumps(self.extract(user))
        if system == sysmap.JOIN:
            return json.dumps({"variants": [{"name": "Rig A", "aliases": ["rig_a"], "summary": "x"}],
                               "components": [{"name": "Power Distribution Unit", "aliases": ["PDU"]}]})
        if system == sysmap.OVERVIEW:
            return json.dumps({"system": "A pump test rig.", "main": ["Camera cable", "invented thing"], "not_covered": ["mass"],
                               "key_documents": [{"document": "corpus/pdu.md", "for": "fault isolation"}]})
        ids = [ln.split()[0] for ln in user.splitlines() if ln.startswith("F") and "rating" in ln]
        return json.dumps({"conflicts": [{"about": "Camera cable", "ids": ids, "what": "4.5 A against 5 A"},
                                         {"about": "x", "ids": ["Fffffff", "F000000"], "what": "invented"}]})

    @staticmethod
    def extract(user):
        def line(word):
            return next((int(x.split(":")[0]) for x in user.splitlines() if word in x and x[0].isdigit()), 1)

        if "Document: corpus/pdu" in user:
            return {"role": "PDU description", "authority_for": ["fault isolation"], "variants": ["rig_a"],
                    "components": [{"name": "PDU", "kind": "assembly", "line": 1}],
                    "facts": [{"about": "PDU", "attribute": "cutoff", "value": "12 ms", "line": 99},
                              {"about": "PDU", "attribute": "mass", "value": "77 kg", "line": 1}]}
        amps = "5 A" if "max 5 A" in user else "4.5 A"
        return {"role": "harness ICD", "components": [{"name": "Camera cable", "kind": "part", "line": line("CAB-204")}],
                "facts": [{"about": "Camera cable", "attribute": "rating", "value": amps, "line": line("CAB-204")}],
                "interfaces": [{"name": "camera power", "from": "PDU", "to": "MulticamSplitter", "medium": "24V",
                                "details": "CAB-204", "line": line("CAB-204")}]}


@pytest.fixture
def rig(tmp_path, monkeypatch):
    db, kb = _build_corpus_kb(tmp_path, monkeypatch)
    chat = FakeChat()
    st = _run(sysmap.build(kb, chat, workers=1, log=lambda *a: None))
    return tmp_path, db, kb, chat, st


@pytest.mark.parametrize("claim,source,bad", [
    ("12 ms", "opens within 12 ms", None), ("13 ms", "opens within 12 ms", "13"),
    ("address 0x0C", "node 0xC", None), ("0x1D", "0x1C", "0x1D"), ("1,200 kg", "1200 kg", None),
    ("4 wheels", "four wheels", None), ("STM32F439", "STM32F439 MCU", None), ("STM32F439", "STM32F091", "STM32F439"),
    ("no numbers", "", None), ("5.20 Ah", "5.2 Ah", None), ("12 ms", "112 ms", "12"),
    ("v1.2.0", "(v1.2.0, 2021)", None), ("2x 2.6 Ah", "2x 7.2Vnom @ 2.6 Ah", None),
])
def test_numbers_must_be_in_the_source(claim, source, bad):
    assert sysmap.check_numbers(claim, source) == bad


def test_build_drops_unsupported_claims_and_moves_lines(rig):
    _, db, _, _, st = rig
    assert st["read"] == 2 and st["claims_rejected"] == 1 and st["facts"] == 2
    card = sysmap.render_card(db, "pdu")
    assert card.startswith("# Power Distribution Unit") and "77" not in card
    assert "cutoff: 12 ms [Rig A] `corpus/pdu.md:5`" in card  # line 99 corrected, variant renamed
    assert "camera power" in card


def test_the_overview_lists_documents_components_and_gaps(rig):
    _, db, _, _, _ = rig
    text = sysmap.render(db)
    assert "**Use for: fault isolation**" in text and "Camera cable" in text and "- mass" in text
    assert "invented" not in text  # a conflict whose IDs do not exist is dropped


def test_only_changed_documents_are_read_again(rig):
    tmp, db, kb, chat, _ = rig
    n = chat.usage["calls"]
    st = _run(sysmap.build(kb, chat, workers=1, log=lambda *a: None))
    assert st["unchanged"] == 2 and chat.usage["calls"] == n
    (tmp / "corpus" / "harness2.md").write_text(
        "# Harness rework\n\n## Camera Bus\n\nCable CAB-204 is now rated max 5 A for the MulticamSplitter supply line.\n")
    a = index.parser().parse_args(["--db", str(db), "--no-enrich", "--no-keywords"])
    _run(index.run(_scan_lines(tmp / "corpus"), a))
    st = _run(sysmap.build(kb, chat, workers=1, log=lambda *a: None))
    assert (st["read"], st["unchanged"], st["conflicts"]) == (1, 2, 1)
    assert "4.5 A against 5 A" in sysmap.render(db)


class SlowChat(FakeChat):
    def complete(self, *args, **kwargs):
        time.sleep(0.1)
        return super().complete(*args, **kwargs)


def test_a_second_build_waits_and_reads_nothing_twice(tmp_path, monkeypatch):
    db, kb = _build_corpus_kb(tmp_path, monkeypatch)
    chats, stats, said = [SlowChat(), SlowChat()], {}, []

    def one(i):
        stats[i] = _run(sysmap.build(kb, chats[i], workers=2, log=lambda *a: said.append(a[0])))

    threads = [threading.Thread(target=one, args=(i,), daemon=True) for i in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(60)
    assert sorted((stats[i]["read"], stats[i]["unchanged"]) for i in range(2)) == [(0, 2), (2, 0)]
    assert min(c.usage["calls"] for c in chats) == 0
    assert sum("another build" in s for s in said) == 1
    assert stats[0]["facts"] == stats[1]["facts"] == 2


def test_a_reader_can_add_while_a_build_runs_and_a_failed_build_frees_the_map(rig):
    _, db, kb, chat, _ = rig
    note = {}

    class Broken(FakeChat):
        def complete(self, *args, **kwargs):
            note.update(_run(sysmap.add(kb, "No document gives the mass", kind="gap", searched=["mass", "weight", "kg"])))
            raise KeyError("model gone")

    with pytest.raises(KeyError):
        _run(sysmap.build(kb, Broken(), workers=1, force=True, log=lambda *a: None))
    assert "added" in note
    assert _run(sysmap.build(kb, chat, workers=1, log=lambda *a: None))["added"] == 1


def test_a_reader_adds_only_what_was_read_and_is_supported(rig):
    tmp, db, kb, _, _ = rig
    _run(surf.find(kb, "CAB-204", session="r", no_learn=True))
    handle = next(h["handle"] for h in _run(surf.find(kb, "CAB-204", session="r", no_learn=True))["hits"]
                  if "harness" in h["uri"])

    def add(text, **kw):
        return _run(sysmap.add(kb, text, session="r", **{"about": "Camera cable", "handles": [handle], **kw}))

    assert "has not been read" in add("Carries 24V power")["error"]
    _run(surf.read_target(kb, handle, session="r", no_learn=True))
    assert "'48V'" in add("Carries 48V power")["error"]
    assert "added" in add("Carries 24V power to the MulticamSplitter")
    assert "already in the map" in add("Carries 24V power to the MulticamSplitter")["error"]
    assert "`corpus/harness.md:5`" in sysmap.render_card(db, "camera cable").split("Carries 24V")[1].splitlines()[0]
    assert "states all of this already" in add("Rating 4.5 A; carries 24V power to the MulticamSplitter")["error"]
    assert "three different searches" in add("mass is not documented", kind="gap", handles=[], searched=["mass", "Mass "])["error"]
    assert "added" in add("mass is not documented", kind="gap", handles=[], searched=["mass", "weight", "kg"])
    assert "needs 2" in add("two ratings", kind="conflict")["error"]
    fid = next(ln.split()[1] for ln in sysmap.render_card(db, "camera cable").splitlines() if "rating" in ln)
    assert "no such entry" in add("rating is wrong", kind="wrong", target="F999999")["error"]
    assert "added" in add("the rating is a maximum of 4.5 A", kind="wrong", target=fid)
    card = sysmap.render_card(db, "camera cable")
    assert "Carries 24V power" in card and "REPORTED WRONG" in card
    # the document changes: the addition is marked, not silently kept
    (tmp / "corpus" / "harness.md").write_text("# Harness ICD\n\n## Camera Bus\n\nCable CAB-204 was removed from the design entirely.\n")
    a = index.parser().parse_args(["--db", str(db), "--no-enrich", "--no-keywords"])
    _run(index.run(_scan_lines(tmp / "corpus"), a))
    assert "STALE" in sysmap.render_card(db, "camera cable", _run(sysmap.stale_ids(kb)))


def test_additions_do_not_change_search(rig):
    _, db, kb, _, _ = rig
    q = "MulticamSplitter supply"
    before = [h["id"] for h in _run(surf.find(kb, q, session="a", no_learn=True))["hits"]]
    h = _run(surf.find(kb, q, session="b", no_learn=True))["hits"][-1]["handle"]
    _run(surf.read_target(kb, h, session="b", no_learn=True))
    _run(sysmap.add(kb, "MulticamSplitter supply comes from the unit", about="PDU", handles=[h], session="b"))
    assert [x["id"] for x in _run(surf.find(kb, q, session="c", no_learn=True))["hits"]] == before


class Flat:
    """Every text gets the same vector."""

    @staticmethod
    def embed(texts):
        return [np.ones(4, "f4") for _ in texts]


def test_the_overview_stays_short_as_the_map_grows(tmp_path):
    for d in range(120):
        rec = {"uri": f"u{d}", "label": f"d/{d}.md", "sha256": "x", "version": sysmap.VERSION, "role": "a design note",
               "authority_for": [], "variants": [], "open": ["to be decided"], "rejected": 0,
               "components": [{"name": f"Unit {chr(65 + d % 26)}{d}x", "kind": "part", "parent": "", "variants": [], "line": 1, "count": None}],
               "facts": [{"about": f"Unit {chr(65 + d % 26)}{d}x", "attribute": "value", "value": str(i), "variants": [], "line": 1}
                         for i in range(20)],
               "interfaces": [{"name": f"bus {chr(65 + d % 26)}{d}x", "from": "a", "to": "b", "medium": "", "details": "", "line": 1}]}
        mapstore.put(tmp_path, rec, Flat)
    text = sysmap.render(tmp_path)
    assert len(text) < 14_000 and "more:" in text


def test_a_command_can_be_the_model(monkeypatch):
    monkeypatch.delenv("DOCMEM_API_BASE", raising=False)
    monkeypatch.setenv("DOCMEM_LLM_CMD", "cat")
    chat = llm.open_chat()
    assert chat.complete("system", '{"a": 1} and more') == 'system\n\n{"a": 1} and more'
    assert chat.complete_json("s", '```json\n{"a": 1}\n``` done') == {"a": 1}
    with pytest.raises(ValueError, match="malformed"):  # never a piece from inside a broken object
        llm.parse_json('{"facts": [{"about": "pump", "value": "a long enough value"}, {"about": "pump", "val')
    monkeypatch.setenv("DOCMEM_LLM_CMD", "false")
    with pytest.raises(ValueError, match="exit 1"):
        llm.open_chat().complete("s", "u")


def test_db_may_come_before_the_command(rig, monkeypatch, capsys):
    from docmem import __main__ as cli

    _, db, kb, _, _ = rig
    monkeypatch.setattr(sysmap.store, "configure", lambda *a, **k: None)
    monkeypatch.setattr(sysmap.store, "kb_", lambda: kb)
    for argv in (["--db", str(db), "map", "show", "PDU"], ["map", "show", f"--db={db}", "PDU"], [f"--db={db}", "map", "show", "PDU"]):
        monkeypatch.setattr("sys.argv", ["docmem", *argv])
        cli.main()
        assert "# Power Distribution Unit" in capsys.readouterr().out


def test_readers_can_start_a_map_before_any_build(tmp_path, monkeypatch):
    db, kb = _build_corpus_kb(tmp_path, monkeypatch)
    assert "No system map yet" in sysmap.render(db)
    h = _run(surf.find(kb, "CAB-204", session="r", no_learn=True))["hits"][0]["handle"]
    _run(surf.read_target(kb, h, session="r", no_learn=True))
    assert "added" in _run(sysmap.add(kb, "CAB-204 connects to the MulticamSplitter", about="Camera cable", handles=[h], session="r"))
    text = sysmap.render(db)
    assert "- Camera cable: 1 facts" in text and "only from what readers added" in text
    assert "Only what readers" in sysmap.render_card(db, "camera cable")
    assert "CAB-204 connects" in sysmap.render_card(db, "camera cable")


def test_a_later_join_can_merge_names_that_were_split():
    got = sysmap._absorb([{"name": "Inlet pump", "aliases": ["pump in"], "parent": ""}, {"name": "Valve", "aliases": [], "parent": ""},
                          {"name": "Pump, inlet", "aliases": ["Inlet pump", "P1"], "parent": "Rig"}])
    assert got == [{"name": "Inlet pump", "aliases": ["P1", "Pump, inlet", "pump in"], "parent": "Rig"},
                   {"name": "Valve", "aliases": [], "parent": ""}]


def test_numbers_tell_things_apart_unless_joined_as_a_series():
    j = sysmap.Joined({"components": [{"name": "Pump", "aliases": ["pump_1", "Pump 2"]}, {"name": "Mission 11", "aliases": ["M-11"]}]})
    assert j.name("Pump 7") == "Pump" and j.name("Mission 12") == "Mission 12" and j.name("m 11") == "Mission 11"


def test_a_large_collection_is_sorted_and_off_topic_documents_are_not_read(tmp_path, monkeypatch):
    db, kb = _build_corpus_kb(tmp_path, monkeypatch)
    monkeypatch.setattr(sysmap, "TRIAGE_FROM", 2)
    chat, asked = FakeChat(), []

    def complete(system, user, *a, **k):
        if system != sysmap.TRIAGE:
            return FakeChat.complete(chat, system, user)
        asked.append(user)
        n = next(x.split(".")[0] for x in user.splitlines() if "pdu" in x)
        return json.dumps({"subject": "the test rig", "read": [int(n)], "background": []})

    chat.complete = complete
    st = _run(sysmap.build(kb, chat, workers=1, log=lambda *a: None))
    assert "Camera Bus" in asked[0]
    assert (st["read"], st["not_read"]) == (1, 1) and "1 documents on other subjects" in sysmap.render(db)
    _run(sysmap.build(kb, chat, workers=1, log=lambda *a: None))
    assert len(asked) == 1  # the decision is kept
    assert _run(sysmap.build(kb, chat, workers=1, every=True, log=lambda *a: None))["read"] == 1


def test_a_section_in_full_and_only_the_entries_with_some_words(rig, monkeypatch, capsys):
    _, db, kb, *_ = rig
    monkeypatch.setattr(sysmap.store, "configure", lambda *a, **k: None)
    monkeypatch.setattr(sysmap.store, "kb_", lambda: kb)
    full = sysmap.render(db, only="interfaces")
    assert full.startswith("# interfaces: 1\n") and "camera power" in full
    assert sysmap.render(db, only="interfaces", words="hydraulic").startswith("# interfaces: 0 of 1")
    assert "corpus/pdu.md" in sysmap.render(db, only="documents")
    assert "rating" in sysmap.render_card(db, "camera cable", words="Ratings mass")
    card = sysmap.render_card(db, "camera cable", words="colour")
    assert "0 of 1" in card and "4.5 A" not in card.split("## Facts")[1].split("## Sources that")[0]
    r = copy.deepcopy(next(r for r in mapstore.records(db) if r["facts"][0]["about"] == "Camera cable"))
    r["components"][0]["parent"] = "Power Distribution Unit"
    mapstore.put(db, r, kb.embedder)
    assert "- Camera cable: rating: 4.5 A" in sysmap.render_card(db, "pdu", words="rating")
    assert "Camera cable: rating" not in sysmap.render_card(db, "pdu")
    sysmap.main(["show", "--db", str(db), "--list", "components"])
    assert "Power Distribution Unit" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        sysmap.main(["show", "--db", str(db), "--words", "x"])


def test_the_join_sees_which_variants_belong_to_one_component(rig):
    _, db, kb, chat, _ = rig
    r = copy.deepcopy(mapstore.records(db)[0])
    r["components"][0]["variants"] = ["Mk 3"]
    mapstore.put(db, r, kb.embedder)
    sysmap._join_names(chat, db, {})
    assert f"- Mk 3 (only of {r['components'][0]['name']})" in chat.asked[-1][1]


def test_a_long_section_comes_in_pages(rig, monkeypatch):
    _, db, *_ = rig
    monkeypatch.setattr(sysmap, "PAGE_CHARS", 40)
    one, two = (sysmap.render(db, only="documents", page=n) for n in (1, 2))
    assert "(page 1 of 2)" in one and "--page 2" in one and "(page 2 of 2)" in two and "Next:" not in two
    assert ("corpus/pdu.md" in one) != ("corpus/pdu.md" in two)


@pytest.mark.parametrize("a,b,same", [
    ("inlet_pump", "Inlet Pump", True), ("+5V rail", "5V rail", True), ("-5V rail", "+5V rail", False), ("\u22123V3", "-3V3", True),
    ("-48 VDC feed", "48 VDC feed", False), ("CAB-204", "CAB 204", True), ("24V-5V converter", "24V 5V converter", True),
    ("Kühler", "KUHLER", True), ("משאבה", "שסתום", False), ("מַשְׁאֵבָה", "משאבה", True), ("ポンプ 1", "ポンプ_1", True), ("Pump -2", "Pump 2", True)])
def test_which_names_are_the_same(a, b, same):
    assert (sysmap._key(a) == sysmap._key(b)) is same and sysmap._key(a)


def test_names_in_hebrew_have_a_card_each(monkeypatch, tmp_path):
    fact = {"attribute": "mass", "value": "3 kg", "variants": [], "line": 1}
    rec = {"uri": "file:///a.md", "label": "a.md", "variants": [], "interfaces": [], "components": [
        {"name": n, "kind": "part", "parent": "", "variants": [], "count": None, "line": 1} for n in ("משאבה", "שסתום")],
        "facts": [{"about": "משאבה", **fact}]}
    monkeypatch.setattr(sysmap, "records", lambda db: [rec])
    cs = sysmap.cards(tmp_path, sysmap.Joined({}), extra=[])
    assert set(cs) == {"משאבה", "שסתום"} and not cs["שסתום"]["facts"]
    assert sysmap.find_card(cs, "שסתום")[0] == "שסתום"


def test_both_variants_is_no_variant():
    joined = sysmap.Joined({"variants": [{"name": "WTR-A", "aliases": []}, {"name": "both variants", "aliases": []}]})
    for v in ("both variants", "All versions", "all", "every configuration", "both the models"):
        assert joined.variants([v, "wtr a"]) == ["WTR-A"]
    assert sysmap.Joined({}).variants(["All-terrain", "Model B", "Each One"]) == ["All-terrain", "Model B", "Each One"]
