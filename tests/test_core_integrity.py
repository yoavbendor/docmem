"""What the core promises whatever happens to the files or the process: an index updated step by step equals one
built afresh, an interrupted or concurrent write loses nothing, and nothing is read back as "ok" unverified."""

import argparse
import asyncio
import hashlib
import json
import random
from collections import Counter
from dataclasses import replace

import numpy as np
import pytest

pytest.importorskip("nanolance")

import nanolance.lance as lance

from docmem import ask, catalog, identifiers, index, kb as kb_mod, links, readers, scan
from docmem import section_cursor, sources, store, surf
from docmem.keywords import KeywordIndex

run = asyncio.run


class FakeEmbedder:
    spec, dims = "fake:core", 32

    def __init__(self):
        self.down, self.texts = False, []

    def embed(self, texts, *, batch_size=None):
        if self.down:
            raise RuntimeError("embedding server down")
        self.texts += texts
        out = []
        for t in texts:
            v = np.zeros(self.dims, dtype=np.float32)
            for w in str(t).lower().split():
                v[int(hashlib.md5(w.encode()).hexdigest(), 16) % self.dims] += 1
            out.append(v / (np.linalg.norm(v) or 1))
        return out


@pytest.fixture(autouse=True)
def _no_source_cache(monkeypatch):
    monkeypatch.setattr(sources, "_disk_cache", None)
    monkeypatch.setattr(store, "_kb", None)
    monkeypatch.setattr(store, "_cfg", {"embed": "fake", "dims": 32, "embed_entities": True})


def open_kb(db):
    db.mkdir(parents=True, exist_ok=True)
    store._kb = kb_mod.KB(db, FakeEmbedder())
    return store._kb


def do_index(corpus, db, *options):
    lines, uris = [json.dumps({"type": "scan_start", "protocol": 1})], []
    for path in sorted(corpus.rglob("*.md")):
        uris.append(path.resolve().as_uri())
        lines += [json.dumps(r) for r in scan.scan_file(path, 40, 80)]
    lines.append(json.dumps({"type": "scan_end", "roots": [corpus.resolve().as_uri()], "uris": uris}))
    return run(index.run(lines, index.parser().parse_args(["--db", str(db), "--no-enrich", "--prune", *options])))


@pytest.fixture
def corpus(tmp_path):
    c = tmp_path / "corpus"
    c.mkdir()
    return c


# ---------------------------------------------------------------- incremental == fresh


WORDS = "pump valve motor seal REQ-12 bolt frame sensor bus ITM-77 rotor cable".split()


def _paragraph(r):
    text = " ".join(r.choice(WORDS) for _ in range(r.randint(8, 45))) + "."
    return text + (f" See [x](d{r.randint(0, 4)}.md).\n" if r.random() < 0.4 else "\n")


def _document(r, i):
    out = [f"# Doc {i}\n"]
    for _ in range(r.randint(1, 4)):
        out += [f"## Sec {r.randint(0, 3)}\n", *(_paragraph(r) for _ in range(r.randint(1, 3)))]
    return out


def _edit(r, docs):
    i = r.choice(sorted(docs))
    d = docs[i]
    op = r.randint(0, 5)
    if op == 0:
        d.insert(1, _paragraph(r))
    elif op == 1 and len(d) > 2:
        d.pop(r.randint(1, len(d) - 1))
    elif op == 2:
        docs[i] = [d[0]] + r.sample(d[1:], len(d) - 1)
    elif op == 3:
        docs[i] = [x.replace("## Sec", "## Part") for x in d]
    elif op == 4 and len(docs) > 2:
        del docs[i]
    else:
        docs[max(docs) + 1] = _document(r, max(docs) + 1)


def _contents(kb, db):
    edges = {r["ekey"]: r["props"] for r in kb._rows(kb._edges)}
    linked = {end for key in edges for end in key.split("|")[::2]}
    nodes = {}
    for n in kb._nodes_where():
        if n["type"] != "DocTarget" or n["id"] in linked:  # a target nobody links to any more is harmless
            nodes[n["id"]] = {k: v for k, v in n.items() if k != "mtime"}
    vectors = {
        name: {r["id"]: np.round(r["vector"], 3).tolist() for r in kb._rows(kb._db.open_table(name))}
        for name in kb._db.table_names(limit=None) if name not in (kb_mod.NODES, kb_mod.EDGES)
    }
    kw = KeywordIndex(db)
    found = {q: sorted((p, round(s, 5)) for p, s in kw.search(q, None)) for q in ("pump", "valve seal", "req-12")}
    links = {r["id"]: r["content"] for name in (store.PASSAGES, store.UNITS) if name in vectors
             for r in lance.dataset(kb._path(name)).to_table(
                 columns=["id", "content"], blob_handling="all_descriptions").to_pylist()}
    return {"nodes": nodes, "edges": edges, "vectors": vectors, "links": links, "keywords": found}


@pytest.mark.parametrize("indexed", [False, True], ids=["plain", "scalar-indexes"])
@pytest.mark.parametrize("seed", range(6))
def test_an_index_updated_step_by_step_equals_a_fresh_one(corpus, tmp_path, monkeypatch, seed, indexed):
    if indexed:  # lookups through the scalar indexes, which small tables do not have
        monkeypatch.setattr(kb_mod, "_INDEX_FROM", 1, raising=False)
        monkeypatch.setattr(kb_mod, "_REINDEX_ROWS", 7, raising=False)
    r = random.Random(seed)
    docs = {i: _document(r, i) for i in range(4)}

    def write_files():
        for p in corpus.glob("*.md"):
            p.unlink()
        for i, d in docs.items():
            (corpus / f"d{i}.md").write_text("\n".join(d), encoding="utf-8")

    write_files()
    kb = open_kb(tmp_path / "steps")
    do_index(corpus, kb.root, "--hierarchy")
    for step in range(4):
        _edit(r, docs)
        write_files()
        do_index(corpus, kb.root)
        if step == 1:
            kb.compact()
            KeywordIndex(kb.root).compact()
    stepped = _contents(kb, kb.root)
    kb = open_kb(tmp_path / "fresh")
    do_index(corpus, kb.root, "--hierarchy")
    fresh = _contents(kb, kb.root)
    for part in fresh:
        assert stepped[part] == fresh[part], part


def test_a_changed_document_embeds_only_what_changed(corpus, tmp_path):
    doc = corpus / "a.md"
    doc.write_text("# A\n\n## One\n\nPump text one.\n\n## Two\n\nValve text two.\n")
    kb = open_kb(tmp_path / "kb")
    do_index(corpus, kb.root, "--hierarchy")
    kb.embedder.texts.clear()
    doc.write_text("# A\n\nAn added lead shifts all that follows.\n\n## One\n\nPump text one.\n\n## Two\n\nValve text two.\n")
    do_index(corpus, kb.root)
    assert not [t for t in kb.embedder.texts if "Pump" in t or "Valve" in t]
    unit = next(u for u in run(store.nodes_of(kb, "DocUnit", [doc.as_uri()])) if u["path"].endswith("Two"))
    assert sources.read_span(doc.as_uri(), unit["offset"], unit["length"], unit["sha256"]) == ("Valve text two.", "ok")


def test_the_same_document_twice_in_one_stream_leaves_its_last_version(tmp_path):
    def version(text):
        raw = text.encode()
        doc = {"uri": "file:///a.md", "sha256": hashlib.sha256(raw).hexdigest(), "size": len(raw), "mtime": 0}
        return [json.dumps(r) for r in scan.scan_bytes(raw, doc, "a", 40, 80)]

    kb = open_kb(tmp_path / "kb")
    lines = ['{"type": "scan_start", "protocol": 1}', *version("# A\n\nold pump\n"), *version("# A\n\nnew valve\n")]
    run(index.run(lines, index.parser().parse_args(["--db", str(kb.root), "--no-enrich"])))
    assert kb.count_nodes("DocPassage") == 1
    assert not KeywordIndex(kb.root).search("pump") and KeywordIndex(kb.root).search("valve")


# ---------------------------------------------------------------- interrupted and concurrent writes


def _section(kb, doc, heading):
    """The stored section whose path ends in ``heading``, as a DataPoint."""
    DocFile, DocSection, *_ = store.models()
    uri = doc.as_uri()
    f = run(store.nodes_of(kb, "DocFile", [uri]))[0]
    s = next(n for n in run(store.nodes_of(kb, "DocSection", [uri])) if n["path"].endswith(heading))
    fields = {k: v for k, v in s.items() if k in DocSection.model_fields}
    return DocSection(**fields, doc=DocFile(**{k: v for k, v in f.items() if k in DocFile.model_fields}))


def kb_nodes(kb, corpus, type_):
    return run(store.nodes_of(kb, type_, [p.as_uri() for p in corpus.glob("*.md")]))


def _searchable(kb):
    return kb.counts().get(store.PASSAGES, 0), len(KeywordIndex(kb.root).search("pump"))


def test_a_failed_embedding_leaves_the_store_as_it_was_and_a_rerun_completes_it(corpus, tmp_path):
    (corpus / "a.md").write_text("# A\n\npump one\n")
    kb = open_kb(tmp_path / "kb")
    kb.embedder.down = True
    with pytest.raises(RuntimeError):
        do_index(corpus, kb.root)
    assert kb.count_nodes("DocFile") == 0
    kb.embedder.down = False
    assert do_index(corpus, kb.root)["docs_new"] == 1
    assert _searchable(kb) == (1, 1)

    (corpus / "a.md").write_text("# A\n\npump two\n")
    kb.embedder.down = True
    with pytest.raises(RuntimeError):
        do_index(corpus, kb.root)
    assert _searchable(kb) == (1, 1)  # the version indexed before is still there
    kb.embedder.down = False
    assert do_index(corpus, kb.root)["docs_changed"] == 1
    assert _searchable(kb) == (1, 1)


@pytest.mark.parametrize("then", ["same", "reverted"])
def test_a_run_cut_off_after_any_commit_is_completed_by_the_next(corpus, tmp_path, monkeypatch, then):
    """Stop the update of a document before its first, second, ... table commit, until one gets through."""
    doc = corpus / "a.md"
    before = "# A\n\n## S\n\npump one\n\n## T\n\npump two\n"
    edited = "# A\n\n## S\n\npump three\n\n## U\n\npump two\n"
    last = edited if then == "same" else before
    doc.write_text(last)
    kb = open_kb(tmp_path / "fresh")
    do_index(corpus, kb.root, "--hierarchy")
    fresh = _contents(kb, kb.root)
    table = type(kb._nodes)
    ids = {name: set(rows) for name, rows in fresh["vectors"].items()}

    for cut in range(60):
        doc.write_text(before)
        kb = open_kb(tmp_path / f"kb{cut}")
        do_index(corpus, kb.root, "--hierarchy")
        summary = store.models()[4](name=doc.as_uri(), key="s", text="about T", part=0, section=_section(kb, doc, "T"))
        run(kb.add_data_points([summary], graph_only=True))
        doc.write_text(edited)
        commits = Counter()

        def counted(method):
            def call(self, *args, **kwargs):
                if commits["n"] == cut:
                    raise KeyboardInterrupt
                commits["n"] += 1
                return method(self, *args, **kwargs)
            return call

        done = False
        with monkeypatch.context() as m:
            for name in ("merge_insert", "delete", "add", "update"):
                m.setattr(table, name, counted(getattr(table, name)))
            append = lance.write_dataset
            m.setattr(lance, "write_dataset", counted(lambda self, *a, **k: append(self, *a, **k)))
            try:
                do_index(corpus, kb.root)
                done = True
            except KeyboardInterrupt:
                pass
        doc.write_text(last)
        kb = open_kb(kb.root)
        do_index(corpus, kb.root)
        after = _contents(kb, kb.root)
        after["nodes"].pop(summary.id, None) if last == before else None
        after["edges"] = {k: v for k, v in after["edges"].items() if summary.id not in k or last == edited}
        if then == "same":
            assert after["nodes"] == fresh["nodes"], cut
            assert after["edges"] == fresh["edges"], cut
            for name, rows in ids.items():
                assert set(after["vectors"][name]) == rows, (cut, name)
        else:  # rows the cut run had added stay behind, unreachable; all that belongs there is there
            assert after["nodes"] == fresh["nodes"], cut
            assert fresh["edges"].items() <= after["edges"].items(), cut
            for name, rows in ids.items():
                assert rows <= set(after["vectors"][name]), (cut, name)
        found = {p for p, _ in KeywordIndex(kb.root).search("pump", None)}
        wanted = {p for p, _ in fresh["keywords"]["pump"]}
        assert found == wanted if then == "same" else found & fresh["nodes"].keys() == wanted, cut
        if done:
            assert cut > 8
            return
    raise AssertionError("the update never got through")


def test_two_keyword_writers_do_not_share_passage_numbers(tmp_path):
    a, b = KeywordIndex(tmp_path, create=True), KeywordIndex(tmp_path, create=True)
    a.add("p1", "pump")
    b.add("p2", "valve")
    a.flush()
    b.flush()
    a.delete(["p1"])
    a.add("p3", "pump rotor")
    a.flush()
    kw = KeywordIndex(tmp_path)
    assert [p for p, _ in kw.search("pump")] == ["p3"]
    assert [p for p, _ in kw.search("valve")] == ["p2"]


def test_force_repairs_a_keyword_index_two_processes_mixed_up(corpus, tmp_path):
    (corpus / "a.md").write_text("# A\n\npump\n")
    (corpus / "b.md").write_text("# B\n\nvalve\n")
    kb = open_kb(tmp_path / "kb")
    do_index(corpus, kb.root, "--no-keywords")
    ids = {n["path"]: n["id"] for n in kb_nodes(kb, corpus, "DocPassage")}
    for path, text in (("A", "pump"), ("B", "valve")):  # both take number 0, as two processes did in older versions
        kw = KeywordIndex(kb.root, create=True)
        kw._load()
        kw._next_num = 0
        kw.add(ids[path], text)
        kw.flush()
    assert len(KeywordIndex(kb.root).search("pump")) == 1
    do_index(corpus, kb.root, "--force")
    kw = KeywordIndex(kb.root)
    pump, valve = ([p for p, _ in kw.search(q)] for q in ("pump", "valve"))
    assert pump == [ids["A"]] and valve == [ids["B"]]


def test_keyword_rows_without_postings_are_written_again(tmp_path, monkeypatch):
    kw = KeywordIndex(tmp_path, create=True)
    kw.add("kept", "valve")
    kw.flush()
    kw.add("torn", "pump")
    add = type(kw._postings).add

    def fail_on_postings(self, data, *args, **kwargs):
        if "term" in data.column_names:
            raise OSError("disk full")
        return add(self, data, *args, **kwargs)

    with monkeypatch.context() as m:
        m.setattr(type(kw._postings), "add", fail_on_postings)
        with pytest.raises(OSError):
            kw.flush()
    kw = KeywordIndex(tmp_path)
    assert kw.add("torn", "pump") and not kw.add("kept", "valve")
    kw.flush()
    assert [p for p, _ in kw.search("pump")] == ["torn"] and [p for p, _ in kw.search("valve")] == ["kept"]


def test_keyword_statistics_merge_segments_and_an_empty_index_works(tmp_path):
    kw = KeywordIndex(tmp_path, create=True)
    assert kw.search("pump") == [] and kw.postings() == {} and kw.rare_terms(["a"]) == []
    kw.compact()
    for pid, text in (("a", "pump zebra"), ("b", "pump yak"), ("c", "pump")):
        kw.add(pid, text)
        kw.flush()
    terms = [t for t, _ in kw.rare_terms(["a", "b"])]
    assert sorted(terms) == ["pump", "yak", "zebra"] and terms[-1] == "pump"  # the one every passage has


# ---------------------------------------------------------------- what is removed


def test_prune_removes_all_that_was_derived_from_the_document(corpus, tmp_path):
    (corpus / "a.md").write_text("# A\n\n## S\n\npump\n")
    (corpus / "b.md").write_text("# B\n\nvalve\n")
    kb = open_kb(tmp_path / "kb")
    do_index(corpus, kb.root, "--hierarchy")
    _, _, _, DocEntity, DocSummary, *_ = store.models()

    def derive(doc):
        uri = doc.as_uri()
        entity = DocEntity(name="Pump", key="e" + uri, kind="part", description="", doc_uri=uri)
        summary = DocSummary(name=uri, key="s" + uri, text="about", part=0, section=_section(kb, doc, ""))
        run(kb.add_data_points([summary, entity]))

    derive(corpus / "a.md")
    derive(corpus / "b.md")
    (corpus / "a.md").unlink()
    do_index(corpus, kb.root)
    assert {t: kb.count_nodes(t) for t in ("DocFile", "DocSummary", "DocEntity")} == \
           {"DocFile": 1, "DocSummary": 1, "DocEntity": 1}
    ids = {n["id"] for n in kb._nodes_where()}
    for name in kb._db.table_names(limit=None):
        assert {r["id"] for r in kb._rows(kb._db.open_table(name), columns=["ekey" if name == kb_mod.EDGES else "id"])
                if "id" in r} <= ids, name

    (corpus / "b.md").unlink()
    do_index(corpus, kb.root)
    counts = kb.counts()
    assert counts[store.FILE_CENTROIDS] == counts[store.SECTION_CENTROIDS] == counts[store.PASSAGES] == 0


def test_no_embed_entities_is_obeyed(tmp_path):
    kb = open_kb(tmp_path / "kb")
    DocFile, DocSection, DocPassage, DocEntity, *_ = store.models()
    f = DocFile(name="u", key="f", title="t", sha256="", size=1, mtime=0)
    s = DocSection(name="u", key="s", path="p", level=1, offset=0, length=1, line=1, doc=f)
    e = DocEntity(name="Pump", key="e", kind="part", description="", doc_uri="u")
    p = DocPassage(name="u", key="p", path="p", offset=0, length=1, line=1, end_line=1, sha256="", section_offset=0,
                   section_length=1, embed_text="x", section=s, mentions=[e])
    run(index.write([p], [e], [], index.Stats()))
    assert kb.count_nodes("DocEntity") == 1
    assert kb.counts().get(store.ENTITIES, 0) == 0 and kb.counts()[store.PASSAGES] == 1


def test_a_failed_enrichment_upgrade_keeps_the_earlier_one(corpus, tmp_path, monkeypatch):
    (corpus / "a.md").write_text("# A\n\npump\n")
    kb = open_kb(tmp_path / "kb")
    do_index(corpus, kb.root)
    uri = (corpus / "a.md").as_uri()
    DocFile, *_ = store.models()
    old = run(store.nodes_of(kb, "DocFile", [uri]))[0]
    entity = store.models()[3](name="Pump", key="e", kind="part", description="", doc_uri=uri)
    run(kb.add_data_points([DocFile(**{**{k: old[k] for k in DocFile.model_fields if k in old}, "file_name": "Orig.docx"}),
                            entity], graph_only=True))
    reply = {"rec": None}

    class Enricher:
        version = "enrich/3:test"

        def __init__(self, *args, **kwargs):
            self.budget = args[4]

        async def group(self, *args):
            return reply["rec"], "server down"

        async def close(self):
            pass

    monkeypatch.setattr(catalog.en, "Enricher", Enricher)
    monkeypatch.setattr(store, "configure", lambda *args, **kwargs: None)
    monkeypatch.setattr(sources, "enable_disk_cache", lambda db: None)
    assert run(catalog.upgrade_enrichment(kb.root))["docs_failed"] == 1
    assert kb.count_nodes("DocEntity") == 1
    reply["rec"] = {"summaries": [], "entities": [], "relations": [], "topics": []}
    assert run(catalog.upgrade_enrichment(kb.root))["docs_upgraded"] == 1
    f = run(store.nodes_of(kb, "DocFile", [uri]))[0]
    assert f["enriched_by"] == "enrich/3:test" and f["file_name"] == "Orig.docx"


# ---------------------------------------------------------------- read-back


def test_a_section_of_an_edited_file_is_not_ok(corpus, tmp_path):
    doc = corpus / "a.md"
    doc.write_text("# A\n\nThe limit is 24 V.\n")
    kb = open_kb(tmp_path / "kb")
    do_index(corpus, kb.root)
    uri = doc.as_uri()
    assert run(surf.read_target(kb, uri))["status"] == "ok"
    doc.write_text("# A\n\nThe limit is 99 V.\n")
    res = run(surf.read_target(kb, uri))
    assert res["status"] == "changed" and "99" not in res["text"]
    assert run(section_cursor.all_sections(kb, uri, 0))["sections"][0]["status"] == "changed"
    doc.unlink()
    assert run(surf.read_target(kb, uri))["status"] == "missing"


def test_a_rendered_document_is_rendered_once_until_its_file_changes(tmp_path):
    page = tmp_path / "p.html"
    page.write_text("<h1>T</h1><h2>A</h2><p>one</p><h2>B</h2><p>two</p>")
    original, renders = readers.get("html"), []
    reader = readers.register(replace(original, render=lambda raw, p: renders.append(1) or original.render(raw, p)))
    try:
        records = list(scan.scan_file(page, 40, 80, reader=reader))
        passages = [r for r in records if r["type"] == "passage"]
        renders.clear()

        def statuses():
            return {sources.read_span(p["uri"], p["offset"], p["length"], p["sha256"], extractor=reader.name,
                                      doc_sha256=records[0]["sha256"])[1] for p in passages}

        assert len(passages) == 2 and statuses() == {"ok"} and len(renders) == 1
        page.write_text("<h1>T</h1><p>something else</p>")
        assert statuses() == {"changed"}
    finally:
        readers.register(original)


# ---------------------------------------------------------------- scanning


def _scan(tmp_path, raw: bytes):
    path = tmp_path / "x.md"
    path.write_bytes(raw)
    records = list(scan.scan_file(path, 40, 80))
    for r in records:
        if r["type"] == "passage":
            assert hashlib.sha256(raw[r["offset"]:r["offset"] + r["length"]]).hexdigest() == r["sha256"]
            assert r["line"] == 1 + raw.count(b"\n", 0, r["offset"])
    return records


def test_text_right_after_front_matter_is_scanned(tmp_path):
    records = _scan(tmp_path, b"---\ntitle: X\n---\nFirst paragraph.\n\nSecond.\n")
    assert records[0]["title"] == "X"
    assert [r["text"] for r in records if r["type"] == "passage"] == ["First paragraph.\n\nSecond."]


@pytest.mark.parametrize("raw, paths", [
    (b"# T\n\n````md\n```sh\n# not a heading\n```\n````\n\nafter\n", [["T"]]),
    (b"# T\n\n```inline```\n\n## Real\n\nx\n", [["T"], ["T", "Real"]]),
    (b"\xef\xbb\xbf# Title\n\nx\n", [["Title"]]),
    (b"\xef\xbb\xbf---\ntitle: X\n---\n# Title\n\nx\n", [["Title"]]),
    (b"# Learn C#\n\nx\n\n## Closed ##\n\nx\n", [["Learn C#"], ["Learn C#", "Closed"]]),
])
def test_headings(tmp_path, raw, paths):
    assert [r["path"] for r in _scan(tmp_path, raw) if r["type"] == "section"] == paths


def test_links_and_headings_agree_on_where_code_ends():
    text = b"````\n```\n[a](https://in.example/)\n```\n````\n\n[b](https://out.example/)\n"
    assert [r["target"] for r in links.markdown_links(text, "file:///x.md")] == ["https://out.example/"]


def test_sections_end_at_the_next_heading_of_their_level_or_higher(tmp_path):
    r = random.Random(3)
    raw = "".join(f"{'#' * r.randint(1, 5)} H{i}\n\ntext {i}\n\n" for i in range(200)).encode()
    sections = [x for x in _scan(tmp_path, raw) if x["type"] == "section"]
    for i, s in enumerate(sections):
        end = next((t["offset"] for t in sections[i + 1:] if t["level"] <= s["level"]), len(raw))
        assert s["offset"] + s["length"] == end


def test_a_file_that_cannot_be_read_does_not_stop_the_scan_or_lose_its_index(tmp_path, capsys):
    bad = tmp_path / "bad.html"
    bad.write_text("<p>x</p>")
    (tmp_path / "good.md").write_text("# G\n\nx\n")
    original = readers.get("html")

    def broken(raw, path):
        raise ValueError("damaged")

    readers.register(replace(original, render=broken))
    try:
        scan.main([str(tmp_path), "--reader", "html"])
    finally:
        readers.register(original)
    out, err = capsys.readouterr()
    records = [json.loads(line) for line in out.splitlines()]
    assert [r["title"] for r in records if r["type"] == "doc"] == ["G"]
    assert bad.resolve().as_uri() in records[-1]["uris"]  # so --prune does not take it for deleted
    assert "bad.html" in err and "damaged" in err


def test_identifier_offsets_count_bytes():
    text = "Größe ITM-1 – dann °REQ 22, µ CAB-3"
    raw = text.encode()
    found = identifiers.mentions(text)
    assert [raw[m["offset"]:m["offset"] + m["length"]].decode() for m in found] == ["ITM-1", "REQ 22", "CAB-3"]


# ---------------------------------------------------------------- retrieval


def test_ask_with_links_and_an_answer(corpus, tmp_path):
    (corpus / "a.md").write_text("# A\n\npump, see [b](b.md)\n")
    (corpus / "b.md").write_text("# B\n\nvalve\n")
    kb = open_kb(tmp_path / "kb")
    do_index(corpus, kb.root)

    class Chat:
        usage = {"calls": 0}

        def complete(self, *args, **kwargs):
            self.usage["calls"] += 1
            return "It is so [1]."

    ap = argparse.ArgumentParser()
    ask.add_common(ap)
    a = ap.parse_args(["--db", str(kb.root), "--links", "2"])
    a.decider = None
    res = run(ask.ask_one("pump", a, Chat()))
    assert res["answer"] == "It is so [1]." and res["calls"] == 1
    assert [h["rank"] for h in res["hits"]] == list(range(1, len(res["hits"]) + 1))


def test_a_scoped_search_finds_what_ranks_low_in_the_whole_kb(corpus, tmp_path, monkeypatch):
    from docmem import facts

    for i in range(80):
        (corpus / f"d{i}.md").write_text(f"# D{i}\n\npump flow rate pump\n")
    target = corpus / "target.md"
    target.write_text("# Target\n\nThe pump flow rate here, among many other words that dilute the match, is 40.\n")
    kb = open_kb(tmp_path / "kb")
    do_index(corpus, kb.root)
    monkeypatch.setattr(facts, "load_scope_uris", lambda db, name: {target.as_uri()})
    hits = run(surf.find(kb, "pump flow rate", scope="s"))["hits"]
    assert [h["uri"] for h in hits] == [target.as_uri()]


def test_a_failed_search_is_not_shown_as_no_match(corpus, tmp_path):
    (corpus / "a.md").write_text("# A\n\npump\n")
    kb = open_kb(tmp_path / "kb")
    do_index(corpus, kb.root)
    kb.embedder.down = True
    text = surf.format_find(run(surf.find(kb, "pump")), kb.root)
    assert "search failed" in text and "embedding server down" in text and "No matches" not in text
    kb.embedder.down = False
    assert "WARNING" not in surf.format_find(run(surf.find(kb, "pump")), kb.root)
