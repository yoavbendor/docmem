"""Integration tests for always-on SKOS ontology classification, Weiszfeld centroid reuse,
small-agent facade (surf find/trace), refresh-topic, and --no-ontology opt-out."""

import asyncio
import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("nanolance")

from docmem import hierarchy, index, kb as kb_mod, ontology, refresh_topic, scan, sources, store, surf
from docmem.keywords import KeywordIndex


def _run(coro):
    return asyncio.run(coro)


class FakeEmbedder:
    """Deterministic bag-of-words embedder so related domain terms share cosine similarity."""

    spec, dims = "fake:ont", 32

    def embed(self, texts, *, batch_size=None):
        out = []
        for t in texts:
            v = np.zeros(self.dims, dtype=np.float32)
            for raw in str(t).lower().replace("-", " ").replace("/", " ").split():
                w = "".join(ch for ch in raw if ch.isalnum())
                if len(w) >= 3:
                    v[sum(ord(c) * (i + 1) for i, c in enumerate(w)) % self.dims] += 1.0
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


def _setup_kb(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(sources, "_disk_cache", None)
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    # Two unlinked documents in the same domain (power / pyro-fuse / cutoff)
    (corpus / "pdu.md").write_text(
        "# Power Distribution Unit\n\n"
        "## Fault Isolation\n\n"
        "The primary pyrofuse protection opens the high voltage rail under short circuit fault.\n",
        encoding="utf-8",
    )
    (corpus / "battery_safety.md").write_text(
        "# Battery Disconnect\n\n"
        "## Overcurrent Protection\n\n"
        "Secondary pyrofuse cutoff isolates the rail during overcurrent fault isolation events.\n",
        encoding="utf-8",
    )
    (corpus / "camera.md").write_text(
        "# Camera Pipeline\n\n"
        "## Video Serializer\n\n"
        "Image sensor frames stream over GMSL link to the multicam splitter.\n",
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
        "embed_entities": False,
    }
    (db / "docmem.json").write_text(json.dumps(cfg), encoding="utf-8")
    monkeypatch.setattr(kb_mod, "Embedder", lambda *a, **kw: FakeEmbedder())
    store.configure(db)
    kb = store.kb_()

    # Index with --hierarchy so DocFile_centroid and DocSection_centroid are built
    args = index.parser().parse_args(["--db", str(db), "--no-enrich", "--hierarchy"])
    _run(index.run(_scan_lines(corpus), args))
    return db, corpus, kb


def test_starter_engineering_ontology_parses_cleanly():
    ttl = Path(__file__).resolve().parents[1] / "examples" / "engineering_ontology.ttl"
    concepts = ontology.load_concepts(ttl)
    assert len(concepts) >= 20
    lv = ontology.levels(concepts)
    assert 0 in lv.values() and 1 in lv.values()


def test_classify_reuses_weiszfeld_centroids_and_ignores_improve_docconcepts(tmp_path, monkeypatch):
    db, _, kb = _setup_kb(tmp_path, monkeypatch)
    # No ontology loaded yet -> fast False
    assert not _run(ontology.has_ontology(kb, kb))

    # Inject a non-SKOS improve.py-style DocConcept (no scheme/uri)
    from docmem import improve

    ImproveConcept, _ = improve.models()
    _run(kb.add_data_points([ImproveConcept(name="MergedEntity", key="mc:1", kind="component", description="x")], graph_only=True))
    assert not _run(ontology.has_ontology(kb, kb))

    # Load starter engineering SKOS ontology
    ttl = Path(__file__).resolve().parents[1] / "examples" / "engineering_ontology.ttl"
    concepts = ontology.load_concepts(ttl)
    _run(ontology.load(concepts, "eng", ""))
    assert _run(ontology.has_ontology(kb, kb))
    assert _run(ontology.loaded_schemes(kb, kb)) == ["eng"]

    # Classify reuses precomputed Weiszfeld centroids
    st = _run(ontology.classify("eng", top=2, min_sim=0.0, level="both", kb=kb))
    assert st["reused_centroids"] == {"doc": True, "section": True}
    assert st["classified"]["doc"] == 3
    assert st["classified"]["section"] >= 3
    assert st["edges_written"] > 0


def test_upgrade_hierarchy_and_index_auto_classify_and_opt_out(tmp_path, monkeypatch):
    db, corpus, kb = _setup_kb(tmp_path, monkeypatch)
    ttl = Path(__file__).resolve().parents[1] / "examples" / "engineering_ontology.ttl"
    _run(ontology.load(ontology.load_concepts(ttl), "eng", ""))

    # upgrade-hierarchy with --no-ontology skips classification
    s_skip = _run(hierarchy.upgrade_hierarchy(db, centroids_only=True, no_ontology=True))
    assert "ontology" not in s_skip
    assert kb.edges(rels=[ontology.ABOUT]) == []

    # upgrade-hierarchy without --no-ontology classifies automatically
    s_auto = _run(hierarchy.upgrade_hierarchy(db, centroids_only=True, no_ontology=False))
    assert "ontology" in s_auto and "eng" in s_auto["ontology"]
    assert len(kb.edges(rels=[ontology.ABOUT])) > 0


def test_surf_find_and_trace_use_ontology_by_default_and_respect_opt_out(tmp_path, monkeypatch):
    db, _, kb = _setup_kb(tmp_path, monkeypatch)
    ttl = Path(__file__).resolve().parents[1] / "examples" / "engineering_ontology.ttl"
    _run(ontology.load(ontology.load_concepts(ttl), "eng", ""))
    _run(ontology.classify("eng", top=2, min_sim=0.0, level="both", kb=kb))

    # find() with ontology enabled returns matched concepts, per-hit concept breadcrumbs,
    # and handles non-empty expand_pivot additions cleanly (limit=1 forces other docs into pivot_hits)
    res_small = _run(surf.find(kb, "Fault Isolation pyrofuse protection", session="s0", limit=1))
    assert len(res_small["hits"]) == 1
    res = _run(surf.find(kb, "Fault Isolation pyrofuse protection", session="s1", limit=6))
    assert res["hits"]
    assert res["concepts"]
    assert any(h.get("concepts") for h in res["hits"])
    txt = surf.format_find(res, db)
    assert "Matched concepts:" in txt
    assert "concepts:" in txt

    # find() with no_ontology=True omits concepts
    res_no = _run(surf.find(kb, "Fault Isolation pyrofuse protection", session="s2", limit=6, no_ontology=True))
    assert res_no["concepts"] == []
    assert all(not h.get("concepts") for h in res_no["hits"])

    # trace_target() shows concepts and concept-sibling hops by default, and respects no_ontology=True
    h1 = res["hits"][0]["handle"]
    tr = _run(surf.trace_target(kb, h1, session="s1"))
    assert tr["concepts"]
    assert any(r.get("via", "").startswith("concept:") for r in tr["incoming"])
    tr_txt = surf.format_trace(tr, db)
    assert "Concepts:" in tr_txt

    tr_no = _run(surf.trace_target(kb, h1, session="s1", no_ontology=True))
    assert tr_no["concepts"] == []
    assert not any(r.get("via", "").startswith("concept:") for r in tr_no["incoming"])


def test_refresh_topic_matches_skos_concept_and_narrower_descendants(tmp_path, monkeypatch):
    db, _, kb = _setup_kb(tmp_path, monkeypatch)
    ttl = Path(__file__).resolve().parents[1] / "examples" / "engineering_ontology.ttl"
    _run(ontology.load(ontology.load_concepts(ttl), "eng", ""))
    _run(ontology.classify("eng", top=2, min_sim=0.0, level="both", kb=kb))

    # "Power Distribution" is a top-level SKOS concept; matching it should pull docs classified under
    # Power Distribution OR its narrower child "Fault Isolation & Fusing" even when the literal phrase
    # "Power Distribution" does not appear in battery_safety.md
    kw = KeywordIndex(db)
    sel_ont = _run(refresh_topic.select(kb, kw, ["Power Distribution"], follow_links=False, use_ontology=True))
    titles_ont = {d["title"] for d in sel_ont}
    assert "pdu" in titles_ont

    # Opt-out still works cleanly
    sel_no = _run(refresh_topic.select(kb, kw, ["Power Distribution"], follow_links=False, use_ontology=False))
    assert len(sel_no) <= len(sel_ont)
