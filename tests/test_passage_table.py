"""The passages table: a row per passage with its fields, its vector and a Lance blob link to its source."""

import asyncio
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import threading

import numpy as np
import pytest

pytest.importorskip("nanolance")

import nanolance.lance as lance

from docmem import ask, index, kb as kb_mod, office, readers, scan, sources, store

DIMS = 16
run = asyncio.run


class Embedder:
    """A vector made from the text's hash; "nothing" gets a zero vector."""

    dims = DIMS

    def embed(self, texts, batch_size=None):
        return [np.zeros(DIMS, "f4") if "nothing" in t else np.random.default_rng(
            int(hashlib.sha256(t.encode()).hexdigest()[:8], 16)).standard_normal(DIMS, dtype="f4") for t in texts]


@pytest.fixture
def open_kb(tmp_path, monkeypatch):
    def opened(name="kb"):
        monkeypatch.setattr(kb_mod, "Embedder", lambda *a, **k: Embedder())
        store.configure(tmp_path / name, "openai:test", DIMS, create=True)
        return store.kb_()

    monkeypatch.setattr(store, "_kb", None)
    monkeypatch.setattr(store, "_cfg", None)
    return opened


def index_lines(kb, lines, *args):
    a = index.parser().parse_args(["--db", str(kb.root), "--no-enrich", "--no-ontology", *args])
    return run(index.run([x if isinstance(x, str) else json.dumps(x) for x in lines], a))


def index_files(kb, *files, args=()):
    lines = [{"type": "scan_start", "protocol": 1}]
    for f in files:
        lines += scan.scan_file(f, 40, 80, reader=readers.for_path(f, readers.all_readers()))
    roots = [files[0].parent.as_uri()] if files else []
    return index_lines(kb, [*lines, {"type": "scan_end", "roots": roots, "uris": [f.as_uri() for f in files]}], *args)


def linked(kb):
    """[(row, the bytes its blob link leads to)], read by nanolance alone; None without a link."""
    ds = lance.dataset(kb._path(store.PASSAGES))
    rows = ds.to_table(columns=["id", "name", "offset", "length", "sha256", "extractor", "content"],
                       blob_handling="all_descriptions").to_pylist()
    return [(r, data) for r, (_, data) in zip(rows, ds.read_blobs("content", indices=list(range(len(rows)))))]


def passages(kb):
    return kb._nodes_where(types=["DocPassage"])


# ---------------------------------------------------------------- what is stored


@pytest.mark.parametrize("name", ["plain.md", "two words & 100%#1.md", "משאבה.md"])
def test_a_text_files_link_is_exactly_the_passage(tmp_path, open_kb, name):
    f = tmp_path / name
    f.write_text("# Größe\n\nPumpe – 5 °C.\n\n## Teil\n\nDichtung alle 2000 h wechseln.\n", encoding="utf-8")
    kb = open_kb()
    index_files(kb, f)
    rows = linked(kb)
    assert len(rows) >= 2
    for r, data in rows:
        assert data == f.read_bytes()[r["offset"]:r["offset"] + r["length"]]
        assert hashlib.sha256(data).hexdigest() == r["sha256"]
        assert (r["content"]["kind"], r["content"]["position"], r["content"]["size"]) == (3, r["offset"], r["length"])


@pytest.mark.parametrize("reader", [r for r in readers.all_readers() if r.sample], ids=lambda r: r.short)
def test_a_converted_files_link_is_the_file_and_offsets_count_in_its_text(tmp_path, open_kb, reader):
    """PDF, Word, Visio, ...: read the whole file, convert it, and cut offset and length out of the text."""
    name, raw = reader.sample()
    f = tmp_path / name
    f.write_bytes(raw)
    kb = open_kb()
    index_files(kb, f)
    rows = linked(kb)
    assert rows
    for r, data in rows:
        assert data == raw and r["extractor"] == reader.name
        text = readers.get(r["extractor"]).render(data, f).encode()
        assert hashlib.sha256(text[r["offset"]:r["offset"] + r["length"]]).hexdigest() == r["sha256"]
    for p in passages(kb):
        text, status = sources.read_span(p["name"], p["offset"], p["length"], p["sha256"], p["extractor"], p["doc_sha256"])
        assert status == "ok" and text


def test_which_sources_have_a_link():
    wiki = "https://en.wikipedia.org/w/index.php?oldid=7"
    assert store.source_link(wiki, 5, 9, "wikiplain/3") == (wiki + "&action=raw", None, None)
    assert store.source_link("file:///a.pdf", 5, 9, "pdf-text/1") == ("file:///a.pdf", None, None)
    assert store.source_link("file:///a.md", 5, 9, "") == ("file:///a.md", 5, 9)
    assert store.source_link("file:///a.md", 5, 0, "") is None
    assert store.source_link("docmem-docx://x", 5, 9, "docx/1") is None  # behind a bridge


def test_no_text_is_in_the_store(tmp_path, open_kb):
    f = tmp_path / "a.md"
    f.write_text("# Title\n\nThe zebra regulator is sealed.\n")
    kb = open_kb()
    index_files(kb, f, args=["--hierarchy"])
    held = b"".join(x.read_bytes() for x in (kb.root / "store").rglob("*") if x.is_file())
    assert f.as_uri().encode() in held and b"zebra" not in held


def test_an_index_of_an_older_docmem_is_refused(tmp_path, open_kb):
    (tmp_path / "old").mkdir()
    (tmp_path / "old" / "docmem.json").write_text(json.dumps({"store": "kb1", "embed": "openai:test", "dims": DIMS}))
    with pytest.raises(SystemExit, match="older docmem.*new --db"):
        open_kb("old")


# ---------------------------------------------------------------- reading


def test_a_file_changed_or_deleted_after_a_read_is_noticed(tmp_path, open_kb):
    """An editor saves by replacing the file; the same process must not go on reading the one it had open."""
    f = tmp_path / "a.md"
    f.write_text("# T\n\nThe limit is 24 V.\n")
    kb = open_kb()
    index_files(kb, f)
    hit = run(ask.retrieve("limit", 1))[0][0]
    assert ask.span(hit, hit["offset"], hit["length"], hit["sha256"])[1] == "ok"
    (tmp_path / "new").write_text("# T\n\nThe limit is 99 V.\n")
    os.replace(tmp_path / "new", f)
    assert ask.span(hit, hit["offset"], hit["length"], hit["sha256"])[1] == "changed"
    f.unlink()
    assert ask.span(hit, hit["offset"], hit["length"], hit["sha256"]) == ("", "missing")


class _Wiki(BaseHTTPRequestHandler):
    page, asked, status = b"", [], 200

    def do_GET(self):
        self.asked.append(self.path)
        self.send_response(self.status)
        self.send_header("Content-Length", str(len(self.page)))
        self.end_headers()
        self.wfile.write(self.page)

    def log_message(self, *args):
        pass


@pytest.fixture
def wiki(open_kb, monkeypatch):
    """An indexed wiki page whose links lead to a local server, and no other way to fetch it."""
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    monkeypatch.delenv("DOCMEM_CA_BUNDLE", raising=False)
    monkeypatch.setattr(_Wiki, "page", "'''Pump''' moves [[water]].\n\n== Größe ==\nIt is 5 m long.\n".encode())
    monkeypatch.setattr(_Wiki, "asked", [])
    monkeypatch.setattr(_Wiki, "status", 200)
    web = ThreadingHTTPServer(("127.0.0.1", 0), _Wiki)
    threading.Thread(target=web.serve_forever, daemon=True).start()
    monkeypatch.setattr(sources, "wikipedia_raw_url", lambda uri: f"http://127.0.0.1:{web.server_port}/{uri[-1]}")
    kb = open_kb()
    uri = "https://en.wikipedia.org/w/index.php?oldid=7"
    md = sources.RENDERERS["wikiplain/3"]("Pump", _Wiki.page.decode())[0].encode()
    doc = {"uri": uri, "sha256": hashlib.sha256(_Wiki.page).hexdigest(), "title": "Pump", "size": len(md), "mtime": 0,
           "extractor": "wikiplain/3"}
    index_lines(kb, ['{"type": "scan_start", "protocol": 1}', *scan.scan_bytes(md, doc, "Pump", 5, 20, links=[])])
    sources.clear_read_cache()
    sources._wikipedia_raw.cache_clear()
    yield kb, uri
    sources._wikipedia_raw.cache_clear()
    web.shutdown()
    web.server_close()


def _spans(kb):
    return [sources.read_span(p["name"], p["offset"], p["length"], p["sha256"], p["extractor"], p["doc_sha256"], "Pump")
            for p in passages(kb)]


def test_a_wiki_page_is_read_once_through_its_link(wiki, monkeypatch):
    kb, uri = wiki
    monkeypatch.setattr(sources, "fetch", lambda url, **k: pytest.skip("this nanolance is built without http"))
    got = _spans(kb)
    assert len(got) > 1 and all(status == "ok" for _, status in got)
    assert len(_Wiki.asked) == 1


def test_a_wiki_page_that_is_gone_is_missing(wiki, monkeypatch):
    kb, uri = wiki
    monkeypatch.setattr(_Wiki, "status", 404)
    assert {status for _, status in _spans(kb)} == {"missing"}


def test_a_busy_wiki_is_left_to_fetch_which_waits(wiki, monkeypatch):
    kb, uri = wiki
    monkeypatch.setattr(_Wiki, "status", 429)
    fetched = []
    monkeypatch.setattr(sources, "fetch", lambda url, **k: fetched.append(url) or _Wiki.page)
    assert {status for _, status in _spans(kb)} == {"ok"}
    assert len(fetched) == 1 and len(_Wiki.asked) <= 1


def test_a_nanolance_without_http_leaves_the_wiki_to_fetch(wiki, monkeypatch):
    from nanolance.lance._errors import NotSupportedError

    kb, uri = wiki

    def refused(*args):
        raise NotSupportedError("cannot size external blob http://x: unsupported URI scheme")

    monkeypatch.setattr(kb, "linked_bytes", refused)
    fetched = []
    monkeypatch.setattr(sources, "fetch", lambda url, **k: fetched.append(url) or _Wiki.page)
    assert {status for _, status in _spans(kb)} == {"ok"} and len(fetched) == 1


# ---------------------------------------------------------------- searching


def _brute_force(kb, query, n):
    rows = kb._db.open_table(store.PASSAGES).query().limit(None).select(["id", "vector"]).to_arrow().to_pylist()
    q = np.asarray(query)
    found = [(1 - float(q @ v / (np.linalg.norm(q) * (np.linalg.norm(v) or 1))), r["id"])
             for r in rows if r["vector"] is not None for v in [np.asarray(r["vector"])]]
    return sorted(found)[:n]


@pytest.mark.parametrize("in_memory", [True, False])
def test_search_stays_exact_while_the_table_changes(tmp_path, open_kb, monkeypatch, in_memory):
    if not in_memory:
        monkeypatch.setattr(kb_mod, "_VECTORS_IN_MEMORY", 0)
    files = [tmp_path / f"d{i}.md" for i in range(6)]
    for i, f in enumerate(files):
        f.write_text(f"# D{i}\n\n" + "\n\n".join(f"## S{j}\n\nitem {i} {j}" for j in range(9)))
    kb = open_kb()

    def check():
        for q in ("pump", "valve"):
            vector = kb.embedder.embed([q])[0]
            for n in (1, 7, 500):
                hits = run(kb.search(store.PASSAGES, query_vector=vector, limit=n, nodes=True))
                want = _brute_force(kb, vector, n)
                assert [h.id for h in hits] == [i for _, i in want]
                assert np.allclose([h.score for h in hits], [d for d, _ in want], atol=1e-5)
                assert [h.payload for h in hits] == sorted(run(kb.get_nodes([h.id for h in hits])),
                                                            key=lambda r: [h.id for h in hits].index(r["id"]))

    index_files(kb, *files)
    check()
    files[2].write_text("# D2\n\nall new\n")
    index_files(kb, *files)
    check()
    kb.compact()
    check()
    other = kb_mod.KB(kb.root, Embedder())  # another process deletes and compacts
    run(other.delete_points([p["id"] for p in passages(other)[:20]]))
    other.compact()
    check()


def test_an_empty_vector_matches_nothing_well_and_a_missing_one_not_at_all(open_kb):
    kb = open_kb()
    DocFile, DocSection, DocPassage, *_ = store.models()
    f = DocFile(name="file:///a", key="f", title="t", sha256="", size=1, mtime=0)
    s = DocSection(name="file:///a", key="s", path="p", level=1, offset=0, length=1, line=1, doc=f)

    def passage(key, text):
        return DocPassage(name="file:///a", key=key, path="p", offset=3, length=1, line=1, end_line=1, sha256="",
                          section_offset=0, section_length=1, section=s, embed_text=text)

    run(kb.add_data_points([passage("1", "pump"), passage("2", "nothing")], graph_only_points=[passage("3", "x")]))
    ids = {k: passage(k, "").id for k in "123"}
    hits = run(kb.search(store.PASSAGES, query_vector=kb.embedder.embed(["pump"])[0], limit=9))
    assert [h.id for h in hits] == [ids["1"], ids["2"]] and hits[1].score == pytest.approx(1)
    assert set(kb.all_vectors(store.PASSAGES)) == {ids["1"], ids["2"]}
    assert kb.count_nodes("DocPassage") == 3


# ---------------------------------------------------------------- writing


def test_a_passage_that_only_moved_keeps_its_vector_and_gets_a_new_link(tmp_path, open_kb):
    f = tmp_path / "a.md"
    f.write_text("# T\n\n## A\n\nfirst part\n\n## B\n\nsecond part\n")
    kb = open_kb()
    index_files(kb, f)
    b = next(p for p in passages(kb) if p["path"].endswith("B"))
    vector = kb.all_vectors(store.PASSAGES)[b["id"]]
    f.write_text("# T\n\n## A\n\nfirst part, now a good deal longer\n\n## B\n\nsecond part\n")
    assert index_files(kb, f)["passages_kept"] == 1
    moved = next(p for p in passages(kb) if p["id"] == b["id"])
    assert moved["offset"] > b["offset"] and moved["doc_sha256"] != b["doc_sha256"]
    assert np.array_equal(kb.all_vectors(store.PASSAGES)[b["id"]], vector)
    assert all(data == f.read_bytes()[r["offset"]:r["offset"] + r["length"]] for r, data in linked(kb))
    assert len({p["id"] for p in passages(kb)}) == len(passages(kb)) == 2


def _cut(monkeypatch, kb, what, *files):
    """Index files, stopped just before the file rows are written."""
    with monkeypatch.context() as m:
        def upsert(table, key, rows, schema, original=kb._upsert):
            if schema is kb_mod._NODE_SCHEMA and rows:
                raise KeyboardInterrupt
            return original(table, key, rows, schema)

        m.setattr(kb, "_upsert", upsert)
        with pytest.raises(KeyboardInterrupt):
            index_files(kb, *files)
    assert passages(kb) and not kb.count_nodes("DocFile"), what


def test_a_new_document_cut_off_after_its_passages_is_done_again(tmp_path, open_kb, monkeypatch):
    f = tmp_path / "a.md"
    f.write_text("# T\n\nfirst part\n")
    kb = open_kb()
    _cut(monkeypatch, kb, "first run", f)
    assert index_files(kb, f)["passages_embedded"] == 1
    assert len(passages(kb)) == kb.count_nodes("DocFile") == 1
    assert index_files(kb, f)["docs_unchanged"] == 1


def test_prune_finds_the_passages_of_a_cut_off_document_that_was_then_deleted(tmp_path, open_kb, monkeypatch):
    docs = tmp_path / "docs"
    docs.mkdir()
    gone, stays = docs / "gone.md", docs / "stays.md"
    gone.write_text("# T\n\nfirst part\n")
    stays.write_text("# T\n\nother part\n")
    kb = open_kb()
    _cut(monkeypatch, kb, "first run", gone)
    index_files(kb, stays, args=["--prune"])
    assert {p["name"] for p in passages(kb)} == {stays.as_uri()}


def test_word_styles_decide_headings_and_lists_whatever_their_names():
    name, raw = office.docx_sample()
    text = office.docx_markdown(raw, name)
    assert text.startswith("# Pump P40\n\nThe pump moves cooling water at 5 °C.\n\n## Parts\n\n- Impeller, cast bronze\n- S")
    assert "[P20 page](https://example.org/p20). (note: Out of production.)" in text and "Old text" not in text
    assert "| Model | Flow |\n| --- | --- |\n| P40 | 40 m³/h |" in text


def test_a_visio_page_lists_its_shapes_and_connections():
    from pathlib import Path

    name, raw = office.vsdx_sample()
    text = office.vsdx_markdown(raw, Path(name))
    assert text.startswith("## Kühlkreis\n\n- Pump P40 with motor\n")
    assert "Connections:\n\n- Pump P40 with motor -> Heat exchanger, 7.5 kW: coolant\n" in text


@pytest.mark.parametrize("render", [office.docx_markdown, office.vsdx_markdown])
def test_a_damaged_or_protected_office_file_is_refused_with_a_reason(render):
    with pytest.raises(ValueError, match="password"):
        render(b"\xd0\xcf\x11\xe0 not a zip", None)
