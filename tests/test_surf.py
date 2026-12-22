"""Tests for the small-agent researcher facade (docmem find / read / trace / note) and CLI typo hints."""

import asyncio
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
import pytest

pytest.importorskip("nanolance")

from docmem import catalog, index, kb as kb_mod, scan, sources, store, surf


def _run(coro):
    return asyncio.run(coro)


class FakeEmbedder:
    spec, dims = "fake:surf", 16

    def embed(self, texts, *, batch_size=None):
        out = []
        for t in texts:
            v = np.zeros(self.dims, dtype=np.float32)
            for w in str(t).lower().split():
                v[sum(map(ord, w)) % self.dims] += 1.0
            n = float(np.linalg.norm(v))
            out.append(v / (n or 1.0))
        return out


def _scan_lines(root: Path) -> list[str]:
    out = [json.dumps({"type": "scan_start", "protocol": 1})]
    uris = []
    for p in sorted(root.rglob("*.md")):
        uri = p.resolve().as_uri()
        uris.append(uri)
        raw = p.read_bytes()
        doc = {
            "uri": uri,
            "sha256": hashlib.sha256(raw).hexdigest(),
            "size": len(raw),
            "mtime": p.stat().st_mtime,
            "title": p.stem,
        }
        for rec in scan.scan_bytes(raw, doc, p.stem, 180, 320):
            out.append(json.dumps(rec, ensure_ascii=False))
    out.append(json.dumps({"type": "scan_end", "roots": [root.resolve().as_uri()], "uris": uris}))
    return out


def _build_corpus_kb(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(sources, "_disk_cache", None)
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    (corpus / "pdu.md").write_text(
        "# Power Distribution Unit\n\n"
        "## Fault Isolation\n\n"
        "The primary pyro-fuse (ITM-5001) shall open within 12 ms under short-circuit fault.\n"
        "It feeds the MulticamSplitter via CAB-204.\n",
        encoding="utf-8",
    )
    (corpus / "harness.md").write_text(
        "# Harness ICD\n\n"
        "## Camera Bus\n\n"
        "Cable CAB-204 carries 24V power (max 4.5 A) from ITM-5001 to the MulticamSplitter.\n",
        encoding="utf-8",
    )
    db = tmp_path / "kb"
    db.mkdir()
    cfg = {
        "protocol": 1,
        "store": store.STORE_FORMAT,
        "embed": FakeEmbedder.spec,
        "dims": FakeEmbedder.dims,
        "id_prefixes": list(store.DEFAULT_ID_PREFIXES),
        "embed_entities": True,
    }
    (db / "docmem.json").write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    monkeypatch.setattr(store, "_cfg", cfg)
    rec_kb = kb_mod.KB(db, FakeEmbedder())
    monkeypatch.setattr(store, "_kb", rec_kb)

    a_idx = index.parser().parse_args(["--db", str(db), "--no-enrich", "--no-keywords"])
    _run(index.run(_scan_lines(corpus), a_idx))
    return db, rec_kb


def test_find_read_trace_note_flow_and_zero_uri_reads(tmp_path, monkeypatch):
    db, kb = _build_corpus_kb(tmp_path, monkeypatch)

    # 1. find() must NEVER read source URIs
    orig_read = sources.read_span
    monkeypatch.setattr(sources, "read_span", lambda *a, **kw: (_ for _ in ()).throw(AssertionError("no URI")))

    res = _run(surf.find(kb, "ITM-5001", session="s1"))
    assert res["hits"]
    assert res["hits"][0]["handle"] == "H1"
    assert res["hits"][0]["already_read"] is False
    txt = surf.format_find(res, db)
    assert "H1" in txt and "docmem read" in txt

    # 2. trace() must also NEVER read source URIs and should find CAB-204 + linked harness passage
    tr = _run(surf.trace_target(kb, "H1", session="s1"))
    assert any(o["name"] == "CAB204" for o in tr["outgoing"])
    assert tr["incoming"]  # linked passage in harness.md via shared CAB-204 / ITM-5001
    tr_txt = surf.format_trace(tr, db)
    assert "CAB204" in tr_txt and "docmem read" in tr_txt

    # 3. read() verifies from source, marks handle as already_read, and learns the query
    monkeypatch.setattr(sources, "read_span", orig_read)
    rd = _run(surf.read_target(kb, "H1", session="s1"))
    assert rd["status"] == "ok"
    assert "12 ms" in rd["text"] or "24V" in rd["text"]
    rd_txt = surf.format_read(rd, db)
    assert "[status: ok]" in rd_txt and "docmem note" in rd_txt

    # Calling find again marks H1 as (already read)
    monkeypatch.setattr(sources, "read_span", lambda *a, **kw: (_ for _ in ()).throw(AssertionError("no URI")))
    res2 = _run(surf.find(kb, "ITM-5001", session="s1"))
    assert res2["hits"][0]["already_read"] is True
    assert "(already read)" in surf.format_find(res2, db)

    # 4. note() pins verified facts with citations
    n1 = surf.add_or_show_notes(db, session="s1", fact="Pyro-fuse cutoff <= 12 ms", from_handle="H1")
    assert len(n1["notes"]) == 1
    assert n1["notes"][0]["citation"]["status"] == "ok"
    assert "Pyro-fuse cutoff <= 12 ms" in surf.format_notes(n1)


def test_read_of_a_hit_deep_in_a_long_section_shows_the_hit(tmp_path, monkeypatch):
    db, kb = _build_corpus_kb(tmp_path, monkeypatch)
    filler = "".join(f"Row {i}: an unremarkable line of a long table section.\n" for i in range(120))
    (tmp_path / "corpus" / "long.md").write_text(
        "# Flight Log\n\n## All flights\n\n" + filler
        + "Row 121: vehicle ITM-7777 flew the deep mission.\n" + filler,
        encoding="utf-8",
    )
    a_idx = index.parser().parse_args(["--db", str(db), "--no-enrich", "--no-keywords"])
    _run(index.run(_scan_lines(tmp_path / "corpus"), a_idx))

    res = _run(surf.find(kb, "ITM-7777", session="s2", no_learn=True))
    assert res["hits"] and res["hits"][0]["path"].endswith("All flights"), res["hits"]
    rd = _run(surf.read_target(kb, "H1", session="s2", max_bytes=1500, no_learn=True))
    assert rd["status"] == "ok"
    assert "ITM-7777 flew the deep mission" in rd["text"]
    assert rd["text"].startswith("[... section starts earlier ...]\nRow ")
    assert rd["text"].endswith("[... section continues; pass --max-bytes N or --full ...]")
    assert len(rd["text"].encode()) <= 1500 + 100

    whole = _run(surf.read_target(kb, "H1", session="s2", max_bytes=100_000, no_learn=True))
    assert "section" not in whole["text"].split("\n")[0] and "Row 0:" in whole["text"]


def test_unknown_command_suggests_core_research_verb():
    proc = subprocess.run(
        [sys.executable, "-m", "docmem", "search"],
        capture_output=True,
        text=True,
    )
    assert proc.returncode != 0
    assert "Did you mean `docmem find`?" in proc.stderr


def test_find_folds_hits_of_one_section_and_shows_file_and_line(tmp_path, monkeypatch):
    db, kb = _build_corpus_kb(tmp_path, monkeypatch)
    para = "The valve block holds pressure sensor number {} on the manifold and reports it over the valve bus line.\n\n"
    (tmp_path / "corpus" / "valve.md").write_text(
        "# Valve\n\n## Block\n\n" + "".join(para.format(i) * 3 for i in range(9)), encoding="utf-8")
    a_idx = index.parser().parse_args(["--db", str(db), "--no-enrich", "--no-keywords"])
    _run(index.run(_scan_lines(tmp_path / "corpus"), a_idx))
    res = _run(surf.find(kb, "valve block pressure sensor", session="f", no_learn=True, snippets=True))
    views = [(h["uri"], h["path"]) for h in res["hits"]]
    assert len(views) == len(set(views)), views
    top = res["hits"][0]
    assert top["doc"] == "corpus/valve.md" and top["also_lines"] and "pressure sensor" in top["snippet"]
    assert "corpus/valve.md" in surf.format_find(res, db) and "also lines" in surf.format_find(res, db)


def test_read_shortens_long_urls_and_takes_a_cited_line(tmp_path, monkeypatch):
    db, kb = _build_corpus_kb(tmp_path, monkeypatch)
    url = "https://img.example.org/" + "x" * 300
    (tmp_path / "corpus" / "pic.md").write_text(f"# Pic\n\n![]({url})\n\nThe rotor turns at 90 rpm in the picture.\n")
    a_idx = index.parser().parse_args(["--db", str(db), "--no-enrich", "--no-keywords"])
    _run(index.run(_scan_lines(tmp_path / "corpus"), a_idx))
    rd = _run(surf.read_target(kb, "corpus/pic.md:5", session="u", no_learn=True))
    assert rd["status"] == "ok" and "90 rpm" in rd["text"] and "https://img.example.org/…" in rd["text"]
    assert url in _run(surf.read_target(kb, "corpus/pic.md:5", session="u", no_learn=True, raw=True))["text"]


def test_a_document_name_opens_the_whole_document(tmp_path, monkeypatch):
    db, kb = _build_corpus_kb(tmp_path, monkeypatch)
    (tmp_path / "corpus" / "two.md").write_text("# Two\n\n## First\n\nThe rotor is red.\n\n## Second\n\nThe stator is blue.\n")
    a_idx = index.parser().parse_args(["--db", str(db), "--no-enrich", "--no-keywords"])
    _run(index.run(_scan_lines(tmp_path / "corpus"), a_idx))
    whole = _run(surf.read_target(kb, "corpus/two.md", session="w", no_learn=True))
    assert whole["status"] == "ok" and "red" in whole["text"] and "blue" in whole["text"]
    assert "blue" not in _run(surf.read_target(kb, "corpus/two.md:5", session="w", no_learn=True))["text"]
    assert "error" in _run(surf.read_target(kb, "corpus/none.md", session="w", no_learn=True))
