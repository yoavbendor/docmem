"""The system map's Lance tables: what is stored, links to the sources, cut-off writes, concurrent readers, meaning."""

import copy
import json
import threading

import numpy as np
import pytest

pytest.importorskip("nanolance")

import nanolance.lance as lance

from docmem import kb as kb_mod, mapstore, store, surf, sysmap
from test_surf import _run
from test_sysmap import FakeChat, Flat, rig  # noqa: F401  (fixture)


def record(uri="file:///a.md", n=3, **more):
    return {"uri": uri, "label": uri.rsplit("/", 1)[-1], "sha256": "s", "version": sysmap.VERSION, "read_at": "2026",
            "role": "spec", "authority_for": ["parts"], "variants": [], "open": ["Größe?"], "rejected": 2,
            "components": [{"name": "Pump", "kind": "part", "parent": "", "variants": ["Mk 3"], "line": 1, "count": None}],
            "facts": [{"about": "Pump", "attribute": "flow", "value": f"{i} l/min", "variants": [], "line": i} for i in range(n)],
            "interfaces": [{"name": "", "from": "Pump", "to": "Tank", "medium": "hose", "details": "", "line": 2}], **more}


def bare(rec):
    """A stored record without what the tables add to it."""
    rec = {k: v for k, v in copy.deepcopy(rec).items() if k != "record"}
    for part in ("components", "facts", "interfaces"):
        for x in rec[part]:
            del x["id"]
    return rec


def test_a_record_comes_back_as_it_was_stored_and_is_replaced_whole(tmp_path):
    a, b = record(), record("file:///it's b.md", 1)
    for r in (b, a):
        mapstore.put(tmp_path, r, Flat)
    assert [bare(r) for r in mapstore.records(tmp_path)] == [a, b]
    before = mapstore.state(tmp_path)
    a2 = record(n=1, role="changed")
    mapstore.put(tmp_path, a2, Flat)
    assert [bare(r) for r in mapstore.records(tmp_path)] == [a2, b] and mapstore.state(tmp_path) != before
    mapstore.put(tmp_path, record("file:///empty.md", components=[], facts=[], interfaces=[]), Flat)
    mapstore.remove(tmp_path, ["file:///it's b.md", "file:///empty.md"])
    mapstore.compact(tmp_path, older_than=0)
    assert [bare(r) for r in mapstore.records(tmp_path)] == [a2]
    assert mapstore._open(tmp_path, mapstore.CLAIMS).count_rows() == 3


def test_what_a_join_decided_comes_back(tmp_path):
    assert mapstore.joined(tmp_path) == {} and mapstore.triage(tmp_path) == {}
    one, two = ({"about": x, "ids": ["F1", "F2"], "what": "4 or 5"} for x in ("Pump", "Tank"))
    data = {"variants": [{"name": "Rig A", "aliases": ["rig_a"], "summary": "first"}],
            "components": [{"name": "Pump", "aliases": [], "parent": "Rig"}], "system": "A rig.", "main": ["Pump"],
            "key_documents": [{"document": "a.md", "for": "parts"}], "not_covered": ["mass"], "conflicts": [one, two],
            "conflict_cache": {"k1": [one, two], "k2": []}, "built_at": "2026", "state": "x"}
    for _ in range(2):
        mapstore.set_joined(tmp_path, data)
        assert mapstore.joined(tmp_path) == data
    mapstore.set_triage(tmp_path, "pumps", {"u1": "read", "u2": "off"})
    assert mapstore.triage(tmp_path) == {"subject": "pumps", "documents": {"u1": "read", "u2": "off"}}


def test_a_claim_links_to_its_line_and_nothing_else_of_the_store_touches_the_map(rig):  # noqa: F811
    _, db, kb, _, _ = rig
    ds = lance.dataset(str(db / "store" / f"{mapstore.CLAIMS}.lance"))
    rows = ds.to_table(columns=["uri", "line", "claim", "vector"]).to_pylist()
    data = [d for _, d in ds.read_blobs("content", indices=list(range(len(rows))))]
    assert len(rows) >= 5
    for r, got in zip(rows, data):
        whole = store.uri_path(r["uri"]).read_bytes()
        line = whole.split(b"\n")[r["line"] - 1]
        assert got == (whole if line.startswith(b"#") else line) and r["vector"]  # a heading is in no passage
    assert sum(b"\n" not in d for d in data) >= 3
    before = [bare(r) for r in mapstore.records(db)]
    _run(kb.delete_points([p["id"] for p in kb._nodes_where(types=["DocPassage"])]))
    kb.compact()
    assert [bare(r) for r in mapstore.records(db)] == before


def test_links_of_converted_files_tables_and_text_that_is_not_utf8():
    p = {"path": "Rows of a.csv", "line": 1, "status": "ok", "offset": 10, "extractor": ""}
    text = "Row 7: ä | 1\nRow 9: b | 2"
    links = sysmap.line_links("file:///a.csv", [{**p, "text": text, "length": len(text.encode())}])
    assert links.pop(0) == ("file:///a.csv", None, None)
    assert links == {7: ("file:///a.csv", 10, 13), 9: ("file:///a.csv", 24, 12)}
    assert sysmap.line_links("file:///a.pdf", [{**p, "path": "x", "text": "abc", "length": 3, "extractor": "pdf-text/1"}]) \
        == dict.fromkeys((0, 1), ("file:///a.pdf", None, None))
    assert sysmap.line_links("file:///a.md", [{**p, "path": "x", "text": "a\ufffd\nb", "length": 4}])[2] == ("file:///a.md", 10, 4)
    assert sysmap.line_links("https://wiki.example/x", [{**p, "path": "x", "text": "abc", "length": 3}]) == {}


@pytest.mark.parametrize("new", [False, True], ids=["changed", "new"])
def test_a_write_cut_off_anywhere_leaves_the_old_or_the_new_record(tmp_path, monkeypatch, new):
    """Stop after each commit in turn."""
    old, now = record(), record(n=5, role="changed")
    for stop in range(1, 5):
        db = tmp_path / str(stop)
        mapstore.put(db, record("file:///other.md"), Flat)
        if not new:
            mapstore.put(db, old, Flat)
        real_write, real_delete, done = mapstore._write, mapstore._delete, []

        def counted(real):
            def call(*a, **k):
                if len(done) == stop:
                    raise KeyboardInterrupt
                done.append(real(*a, **k))
            return call

        with monkeypatch.context() as m:
            m.setattr(mapstore, "_write", counted(real_write))
            m.setattr(mapstore, "_delete", counted(real_delete))
            try:
                mapstore.put(db, now, Flat)
            except KeyboardInterrupt:
                pass
        found = [bare(r) for r in mapstore.records(db) if r["uri"] == now["uri"]]
        assert found in ([] if new else [old], [now])
        mapstore.clean(db)
        claims = mapstore._rows(mapstore._open(db, mapstore.CLAIMS), ["record"])
        assert {c["record"] for c in claims} == {r["record"] for r in mapstore.records(db)}
        mapstore.put(db, now, Flat)
        assert [bare(r) for r in mapstore.records(db)] == [now, record("file:///other.md")]


def test_a_reader_always_sees_whole_records(tmp_path):
    versions = [record(n=n, role=str(n)) for n in (2, 9)]
    mapstore.put(tmp_path, versions[0], Flat)
    stop, wrong, reads = threading.Event(), [], []

    def reading():
        while not stop.is_set():
            got = [bare(r) for r in mapstore.records(tmp_path)]
            reads.append(1)
            if got not in ([versions[0]], [versions[1]]):
                wrong.append(got)

    threads = [threading.Thread(target=reading) for _ in range(2)]
    for t in threads:
        t.start()
    for i in range(40):
        mapstore.put(tmp_path, versions[i % 2], Flat)
    mapstore.compact(tmp_path)
    stop.set()
    for t in threads:
        t.join(20)
    assert len(reads) > 20 and not wrong


def test_additions_of_several_threads_are_all_kept_in_order(tmp_path):
    def add(i):
        for j in range(5):
            mapstore.add(tmp_path, {"id": f"A{i}{j}", "kind": "fact", "about": "Pump", "text": "x", "variants": ["Mk 3"],
                                    "target": "", "searched": [], "ts": f"2026-{j}",
                                    "sources": [{"uri": "u", "doc_sha256": "", "label": "l", "at": "l:1"}] * i}, Flat)

    threads = [threading.Thread(target=add, args=(i,)) for i in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(30)
    found = mapstore.added(tmp_path)
    assert len({a["id"] for a in found}) == len(found) == 20
    assert [a["ts"] for a in found] == sorted(a["ts"] for a in found)
    assert all(len(a["sources"]) == int(a["id"][1]) for a in found)
    assert next(a for a in found if a["sources"])["sources"][0] == {"uri": "u", "doc_sha256": "", "label": "l", "at": "l:1"}


# ---------------------------------------------------------------- meaning


def _add(kb, db, text, **kw):
    h = _run(surf.find(kb, "CAB-204", session="r", no_learn=True))["hits"][0]["handle"]
    _run(surf.read_target(kb, h, session="r", no_learn=True))
    got = _run(sysmap.add(kb, text, session="r", **{"about": "Camera cable", "handles": [h], **kw}))
    return got["added"]


def test_find_gives_the_nearest_claims_with_their_ids_and_sources(rig):  # noqa: F811
    _, db, kb, _, _ = rig
    first = _run(sysmap.find(kb, "Camera cable: rating: 4.5 A"))[0]
    fid = next(f["id"] for f in sysmap.cards(db)["Camera cable"]["facts"])
    assert first.startswith(f"- {fid} Camera cable: rating: 4.5 A") and "`corpus/harness.md:" in first
    everything = "\n".join(_run(sysmap.find(kb, "power", 99)))
    assert "camera power: Power Distribution Unit → MulticamSplitter (24V, CAB-204)" in everything  # the joined name

    mine = _add(kb, db, "CAB-204 goes to the MulticamSplitter")
    assert _run(sysmap.find(kb, "Camera cable: CAB-204 goes to the MulticamSplitter"))[0].startswith(f"- {mine} Camera cable: ")
    _add(kb, db, "The harness says otherwise", about="", kind="wrong", target=fid)
    left = "\n".join(_run(sysmap.find(kb, "Camera cable: rating: 4.5 A", 99)))
    assert fid not in left and "otherwise" not in left and mine in left
    assert mine not in "\n".join(_run(sysmap.find(kb, "CAB-204", 99, {mine})))


def test_find_and_a_missed_card_on_the_command_line(rig, monkeypatch, capsys):  # noqa: F811
    _, db, kb, _, _ = rig
    monkeypatch.setattr(sysmap.store, "configure", lambda *a, **k: None)
    monkeypatch.setattr(sysmap.store, "kb_", lambda: kb)
    sysmap.main(["find", "--db", str(db), "-n", "2", "what", "limits the current"])
    assert len(capsys.readouterr().out.splitlines()) == 2
    sysmap.main(["show", "--db", str(db), "electric wiring"])
    out = capsys.readouterr().out
    assert "No component 'electric wiring'" in out and "Nearest in meaning" in out and "`corpus/" in out
    (db / "map" / "docs").mkdir(parents=True)
    sysmap.main(["show", "--db", str(db)])
    assert "older docmem" not in capsys.readouterr().err


def test_a_map_of_an_older_docmem_is_named_not_ignored(tmp_path, monkeypatch, capsys):
    kb = kb_mod.KB(tmp_path, type("E", (Flat,), {"dims": 4}))
    monkeypatch.setattr(sysmap.store, "configure", lambda *a, **k: None)
    monkeypatch.setattr(sysmap.store, "kb_", lambda: kb)
    (tmp_path / "map" / "docs").mkdir(parents=True)
    sysmap.main(["show", "--db", str(tmp_path)])
    got = capsys.readouterr()
    assert "No system map yet" in got.out and "build it again" in got.err and "added.jsonl" in got.err
    sysmap.main(["find", "--db", str(tmp_path), "pump"])
    assert "the map is empty" in capsys.readouterr().out


def test_a_document_whose_claims_could_not_be_embedded_is_read_again(rig, monkeypatch):  # noqa: F811
    _, db, kb, _, _ = rig
    before = [bare(r) for r in mapstore.records(db)]

    class Down(type(kb.embedder)):
        def embed(self, texts, **k):
            raise ConnectionError("embedding server down")

    with monkeypatch.context() as m:
        m.setattr(kb, "embedder", Down())
        st = _run(sysmap.build(kb, FakeChat(), workers=2, force=True, join=False, log=lambda *a: None))
    assert (st["read"], st["failed"]) == (0, 2) and [bare(r) for r in mapstore.records(db)] == before
    mapstore.remove(db, [before[0]["uri"]])
    assert _run(sysmap.build(kb, FakeChat(), workers=2, log=lambda *a: None))["read"] == 1


def test_docmem_compact_shrinks_the_map_too(rig, monkeypatch, capsys):  # noqa: F811
    _, db, kb, _, _ = rig
    for _ in range(5):
        mapstore.put(db, mapstore.records(db)[0], kb.embedder)
    before = [bare(r) for r in mapstore.records(db)]
    monkeypatch.setattr(store, "configure", lambda *a, **k: None)
    monkeypatch.setattr(store, "kb_", lambda: kb)
    kb_mod.compact_main(["--db", str(db), "--no-ontology"])
    json.loads(capsys.readouterr().out)
    assert len(lance.dataset(str(db / "store" / f"{mapstore.CLAIMS}.lance")).versions()) == 1
    assert [bare(r) for r in mapstore.records(db)] == before


def test_vectors_have_the_index_dimensions(tmp_path):
    mapstore.put(tmp_path, record(), Flat)
    vectors = mapstore._rows(mapstore._open(tmp_path, mapstore.CLAIMS), ["vector"])
    assert all(np.asarray(v["vector"]).shape == (4,) for v in vectors)
