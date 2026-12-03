"""Tests for the engineering catalog, configurable controlled-part prefixes, demand-driven learned
index (with automatic scanning on new/re-examined texts, hit counting, and pruning), DocEntity
embeddings, and in-place enrich/2 upgrade."""

import asyncio
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

pytest.importorskip("nanolance")

from docmem import ask, catalog, enrich, identifiers, index, kb as kb_mod, scan, sources, store


def _run(coro):
    return asyncio.run(coro)


class FakeEmbedder:
    spec, dims = "fake:catalog", 16

    def embed(self, texts, *, batch_size=None):
        out = []
        for t in texts:
            v = np.zeros(self.dims, dtype=np.float32)
            for w in str(t).lower().split():
                v[sum(map(ord, w)) % self.dims] += 1.0
                for ch in w:
                    v[ord(ch) % self.dims] += 0.25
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


def _make_kb(tmp_path: Path, monkeypatch, *, id_prefixes=None, embed_entities=True):
    monkeypatch.setattr(sources, "_disk_cache", None)
    db = tmp_path / "kb"
    db.mkdir(parents=True, exist_ok=True)
    cfg = {
        "protocol": 1,
        "store": store.STORE_FORMAT,
        "embed": FakeEmbedder.spec,
        "dims": FakeEmbedder.dims,
        "id_prefixes": list(store.DEFAULT_ID_PREFIXES if id_prefixes is None else id_prefixes),
        "embed_entities": embed_entities,
    }
    (db / "docmem.json").write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    monkeypatch.setattr(store, "_cfg", cfg)
    rec_kb = kb_mod.KB(db, FakeEmbedder())
    monkeypatch.setattr(store, "_kb", rec_kb)
    return db, rec_kb


def test_docmem_json_defaults_and_configurable_id_prefixes(tmp_path, monkeypatch):
    # Default config written by configure(create=True) includes id_prefixes and embed_entities
    monkeypatch.setattr(store, "_cfg", None)
    monkeypatch.setattr(store, "_kb", None)
    monkeypatch.setattr(kb_mod, "Embedder", lambda *a, **kw: FakeEmbedder())
    monkeypatch.setattr(store, "embed_dims", lambda *a, **kw: FakeEmbedder.dims)
    db = tmp_path / "fresh_kb"
    cfg = store.configure(db, create=True)
    saved = json.loads((db / "docmem.json").read_text(encoding="utf-8"))
    assert "REQ" in saved["id_prefixes"] and "ITM" in saved["id_prefixes"]
    assert saved["embed_entities"] is True
    assert cfg["id_prefixes"] == saved["id_prefixes"]

    # Hyphen/space normalization works with default prefixes
    found = identifiers.mentions("See ITM-1042, REQ 007, and PCB99.")
    assert [m["target"] for m in found] == ["ITM1042", "REQ007", "PCB99"]

    # User customizes id_prefixes in docmem.json: add HW, remove REQ
    saved["id_prefixes"] = ["ITM", "HW"]
    (db / "docmem.json").write_text(json.dumps(saved, indent=2) + "\n", encoding="utf-8")
    store.configure(db)
    custom = identifiers.mentions("See ITM-1042, REQ 007, and HW-55.")
    assert [m["target"] for m in custom] == ["ITM1042", "HW55"]


def test_catalog_lookup_zero_uri_reads_and_learned_term_auto_scans_new_texts(tmp_path, monkeypatch):
    db, kb = _make_kb(tmp_path, monkeypatch)
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    doc1 = corpus / "harness.md"
    doc1.write_text(
        "# Harness Spec\n\nCable CAB-402 connects to ECU-12 via ITM-9001.\n",
        encoding="utf-8",
    )
    a_idx = index.parser().parse_args(["--db", str(db), "--no-enrich", "--no-keywords"])
    _run(index.run(_scan_lines(corpus), a_idx))

    # Pin "MulticamSplitter" AFTER DB creation
    passages = _run(store.nodes_of(kb, "DocPassage", [doc1.resolve().as_uri()]))
    assert passages
    catalog.record_learned(db, "MulticamSplitter", [passages[0]["id"]], source="pin")

    # Now add a brand-new document containing "MulticamSplitter" and index it
    doc2 = corpus / "camera_hub.md"
    doc2.write_text(
        "# Camera Hub\n\nThe MulticamSplitter fans out four CSI-2 streams to the logger.\n",
        encoding="utf-8",
    )
    _run(index.run(_scan_lines(corpus), a_idx))

    # Strictly forbid any URI reads during catalog.lookup()
    def forbid_read(*args, **kwargs):
        raise AssertionError("catalog.lookup must never read source URIs")

    monkeypatch.setattr(sources, "read_span", forbid_read)

    # Controlled ID lookup finds doc1 locally
    res_id = _run(catalog.lookup(kb, "ITM-9001"))
    assert res_id["hits"]
    assert res_id["hits"][0]["match_source"] == "controlled_id"
    assert res_id["hits"][0]["uri"] == doc1.resolve().as_uri()

    # Learned term lookup finds BOTH doc1 (pinned) and doc2 (auto-scanned on ingest!)
    res_mc = _run(catalog.lookup(kb, "MulticamSplitter"))
    found_uris = {h["uri"] for h in res_mc["hits"]}
    assert doc1.resolve().as_uri() in found_uris
    assert doc2.resolve().as_uri() in found_uris


def test_ask_learns_by_default_respects_no_learn_and_prunes_rarely_used_terms(tmp_path, monkeypatch):
    db, kb = _make_kb(tmp_path, monkeypatch)
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    doc = corpus / "splitter.md"
    doc.write_text(
        "# Video Bus\n\nThe MulticamSplitter board isolates camera power rails.\n",
        encoding="utf-8",
    )
    a_idx = index.parser().parse_args(["--db", str(db), "--no-enrich", "--no-keywords"])
    _run(index.run(_scan_lines(corpus), a_idx))

    def make_ask_args(no_learn: bool):
        return SimpleNamespace(
            db=db,
            k=3,
            rerank=0,
            keywords=False,
            hierarchy=False,
            split=0,
            pivot=0,
            pivot_scheme=None,
            pivot_concepts=3,
            terms=0,
            concepts=0,
            concept_scheme=None,
            links=0,
            link_max_degree=20,
            link_weights="det",
            link_lambda=0.5,
            decider=None,
            decision_log=None,
            context="passage",
            max_bytes=6000,
            with_model=None,
            with_prose=None,
            hops=0,
            no_learn=no_learn,
        )

    v_edges_before = len(kb._edges.list_versions())

    # 1. With --no-learn, nothing is recorded to learned_index.jsonl
    _run(ask.ask_one("MulticamSplitter", make_ask_args(no_learn=True), chat=None))
    assert not (db / catalog.SIDECAR_NAME).exists()

    # 2. Default (no_learn=False) records verified hit with ZERO Lance commits
    _run(ask.ask_one("MulticamSplitter", make_ask_args(no_learn=False), chat=None))
    assert (db / catalog.SIDECAR_NAME).exists()
    assert len(kb._edges.list_versions()) == v_edges_before

    # 3. Also pin a rarely used term and search MulticamSplitter twice more to bump its hit count
    pids = [n["id"] for n in _run(store.nodes_of(kb, "DocPassage", [doc.resolve().as_uri()]))]
    catalog.record_learned(db, "RareOneOffTerm", pids, source="pin")
    _run(catalog.lookup(kb, "MulticamSplitter"))
    _run(catalog.lookup(kb, "MulticamSplitter"))

    # 4. Flush into Lance in one single batched commit
    flushed = _run(catalog.flush(kb))
    assert flushed["flushed_terms"] == 2
    assert len(kb._edges.list_versions()) == v_edges_before + 1
    assert not (db / catalog.SIDECAR_NAME).exists()

    # 5. Prune terms with fewer than 2 hits: RareOneOffTerm goes, MulticamSplitter stays
    stats_before = catalog.catalog_stats(kb)
    hits_by_norm = {t["norm"]: t["hits"] for t in stats_before["learned_terms"]}
    assert hits_by_norm["multicamsplitter"] >= 3
    assert hits_by_norm["rareoneoffterm"] == 1

    pruned = _run(catalog.prune_learned(kb, min_hits=2))
    assert pruned["pruned_terms"] == ["rareoneoffterm"]
    active = catalog.active_terms(db, kb)
    assert "multicamsplitter" in active
    assert "rareoneoffterm" not in active


def test_upgrade_enrichment_rereads_upgrades_to_enrich2_embeds_entities_and_scans_terms(
    tmp_path, monkeypatch
):
    db, kb = _make_kb(tmp_path, monkeypatch, embed_entities=True)
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    doc = corpus / "pdu.md"
    doc.write_text(
        "# Power Distribution\n\n"
        "The PyroFuseController (ITM-5555) monitors MulticamSplitter rail current.\n",
        encoding="utf-8",
    )
    a_idx = index.parser().parse_args(["--db", str(db), "--no-enrich", "--no-keywords"])
    _run(index.run(_scan_lines(corpus), a_idx))

    # Add "MulticamSplitter" to learned index after initial ingest
    pids = [n["id"] for n in _run(store.nodes_of(kb, "DocPassage", [doc.resolve().as_uri()]))]
    catalog.record_learned(db, "MulticamSplitter", pids, source="pin")

    # Stub Enricher so upgrade_enrichment runs offline without an external LLM
    class StubEnricher:
        def __init__(self, *args, **kwargs):
            self.model = "stub-eng"
            self.version = f"{enrich.ENRICH_SCHEMA_VERSION}:{self.model}"
            self.budget = enrich.Budget()
            self.client = SimpleNamespace(close=self._close)

        async def _close(self):
            return None

        async def group(self, title, group, passages):
            path, part, idx = group[0]
            return (
                {
                    "summaries": [{"path": path, "part": part, "text": "PDU rail monitoring."}],
                    "entities": [
                        {
                            "name": "PyroFuseController",
                            "type": "assembly",
                            "description": "monitors rail current",
                            "passages": [idx[0]],
                        }
                    ],
                    "relations": [],
                    "topics": ["Power Distribution"],
                },
                None,
            )

    monkeypatch.setattr(enrich, "Enricher", StubEnricher)
    # Keep our fake KB when upgrade_enrichment calls store.configure(db)
    monkeypatch.setattr(store, "configure", lambda *a, **kw: store.config())

    up = _run(catalog.upgrade_enrichment(db, api_base="http://stub", model="stub-eng"))
    assert up["docs_upgraded"] == 1
    assert up["entities"] == 1
    assert up["id_links"] >= 1
    assert up["learned_links"] >= 1
    assert _run(kb.has_collection(store.ENTITIES))

    # File is marked enrich/2; second run without --force selects 0 docs
    f_nodes = _run(store.nodes_of(kb, "DocFile", [doc.resolve().as_uri()]))
    assert f_nodes[0]["enriched_by"] == "enrich/2:stub-eng"
    up2 = _run(catalog.upgrade_enrichment(db, api_base="http://stub", model="stub-eng"))
    assert up2["docs_selected"] == 0

    # Zero-URI-read catalog lookup finds the engineering entity via exact & vector match
    monkeypatch.setattr(sources, "read_span", lambda *a, **kw: (_ for _ in ()).throw(AssertionError("no URI")))
    res = _run(catalog.lookup(kb, "PyroFuseController"))
    assert res["hits"]
    assert res["hits"][0]["match_source"] == "entity"
    assert res["hits"][0]["entity_kind"] == "assembly"
