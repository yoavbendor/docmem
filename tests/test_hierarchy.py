"""Tests for multi-level hierarchical embeddings (atomic units, free centroids, in-place upgrade,
zero-text invariant, prune/edit cleanup, and Confluence/PDF vision origin separation)."""

import asyncio
import hashlib
import json
from pathlib import Path

import pytest

from docmem import ask, hierarchy, index, scan, store, units


def _run(coro):
    return asyncio.run(coro)


def _scan_lines(root: Path) -> list[str]:
    out = []
    out.append(json.dumps({"type": "scan_start", "protocol": 1}))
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


# ---------------------------------------------------------------- 1. Deterministic atomic unit cutting


def test_cut_units_prose_abbreviations_and_exact_byte_offsets():
    text = (
        "The bus runs at 3.5 V (see Fig. 2, Sec. 4.1, e.g. v1.2.3). "
        "It shall cut off within 15 ms under fault! "
        "Check U.S. standard No. 5 for details."
    )
    base = 100
    raw = text.encode("utf-8")
    out = hierarchy.cut_units(text, base, "Spec › Power")
    assert len(out) == 3
    for u in out:
        assert u["kind"] == "sentence"
        assert u["origin"] == "source_extraction"
        sliced = raw[u["offset"] - base : u["offset"] - base + u["length"]]
        assert hashlib.sha256(sliced).hexdigest() == u["sha256"]
        assert sliced.decode("utf-8") in u["embed_text"]
        assert u["embed_text"].startswith("Spec › Power\n\n")
    assert "3.5 V" in raw[out[0]["offset"] - base : out[0]["offset"] - base + out[0]["length"]].decode()
    assert "15 ms" in raw[out[1]["offset"] - base : out[1]["offset"] - base + out[1]["length"]].decode()
    assert "No. 5" in raw[out[2]["offset"] - base : out[2]["offset"] - base + out[2]["length"]].decode()


def test_cut_units_markdown_table_rows_keep_header_in_embed_text_only():
    text = (
        "| Signal | Voltage | Max Current |\n"
        "| --- | --- | --- |\n"
        "| VCC_MAIN | 12.0 V | 4.5 A |\n"
        "| CAN_TX | 3.3 V | 0.1 A |\n"
    )
    base = 50
    raw = text.encode("utf-8")
    out = hierarchy.cut_units(text, base, "ICD › Pins")
    assert len(out) == 2
    assert all(u["kind"] == "table_row" for u in out)
    row0 = raw[out[0]["offset"] - base : out[0]["offset"] - base + out[0]["length"]].decode()
    assert row0 == "| VCC_MAIN | 12.0 V | 4.5 A |"
    assert hashlib.sha256(row0.encode()).hexdigest() == out[0]["sha256"]
    # Header is prepended to embed_text for semantic recall, but NOT part of raw byte range.
    assert "| Signal | Voltage | Max Current |" in out[0]["embed_text"]
    assert "| Signal | Voltage | Max Current |" not in row0


def test_cut_units_list_code_json_and_confluence_vision_blocks():
    text = (
        "- REQ-01: Cutoff latency shall be <= 10 ms.\n"
        "- REQ-02: Operating temperature is -40 C to +85 C.\n\n"
        "```c\nint x = a.b.c; // 3.5 V\n```\n\n"
        "### Visual content — power_arch.png (vision)\n\n"
        "The diagram shows an isolated DC-DC converter feeding the MCU rail. "
        "A TVS diode protects the input bus.\n"
    )
    raw = text.encode("utf-8")
    out = hierarchy.cut_units(text, 0, "Confluence › Power Architecture")
    kinds = [(u["kind"], u["origin"]) for u in out]
    assert kinds == [
        ("list_item", "source_extraction"),
        ("list_item", "source_extraction"),
        ("code", "source_extraction"),
        ("vision", "generated_vision"),
        ("vision", "generated_vision"),
    ]
    for u in out:
        sliced = raw[u["offset"] : u["offset"] + u["length"]]
        assert hashlib.sha256(sliced).hexdigest() == u["sha256"]

    # Also verify docmem.units.vision_ranges works on Confluence-style ## headings.
    conf_md = (
        "## Power Architecture\n\nNative prose.\n\n"
        "### Visual content — power_arch.png (vision)\n\nDiagram text.\n\n"
        "## Thermal Limits\n\nMore native prose.\n"
    ).encode("utf-8")
    vr = units.vision_ranges(conf_md)
    assert len(vr) == 1
    assert b"Diagram text." in conf_md[vr[0][0] : vr[0][1]]
    assert b"More native prose." not in conf_md[vr[0][0] : vr[0][1]]


# ---------------------------------------------------------------- 2. End-to-end in-place upgrade, zero-text, prune, and retrieval


def test_inplace_upgrade_idempotent_zero_text_and_prune(tmp_path, monkeypatch):
    from docmem import sources

    monkeypatch.setattr(sources, "_disk_cache", None)
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    doc_a = corpus / "power_spec.md"
    doc_a.write_text(
        "# Power Subsystem\n\n"
        "## Overview\n\n"
        "This document describes the power distribution unit for the mobile robot. "
        "It covers mechanical mounting, enclosure sealing, connector keying, and harness routing across the chassis. "
        "The enclosure uses anodized aluminum and stainless steel fasteners for vibration resistance. "
        "During emergency fault isolation, the primary pyro-fuse cutoff latency shall not exceed 12 ms.\n\n"
        "## Pin Table\n\n"
        "| Pin | Rail | Limit |\n"
        "| --- | --- | --- |\n"
        "| P1 | 24V_ACT | 18 A |\n"
        "| P2 | 5V_MCU | 2.5 A |\n",
        encoding="utf-8",
    )
    doc_b = corpus / "thermal_spec.md"
    doc_b.write_text(
        "# Thermal Subsystem\n\n"
        "## Cooling Loop\n\n"
        "The radiator fan spins up at 65 C. Maximum coolant pressure is 1.8 bar.\n\n"
        "### Visual content — thermal_loop.png (vision)\n\n"
        "The schematic diagram shows a dual-pass heat exchanger connected to the inverter cold plate.\n",
        encoding="utf-8",
    )

    db = tmp_path / "kb"
    store.configure(db, create=True)
    # Step 1: Index WITHOUT --hierarchy (simulating an existing database that has no units).
    a_idx = index.parser().parse_args(["--db", str(db), "--no-enrich"])
    _run(index.run(_scan_lines(corpus), a_idx))

    kb = store.kb_()
    assert kb.count_nodes("DocPassage") >= 3
    assert kb.count_nodes("DocUnit") == 0
    assert not _run(kb.has_collection(store.UNITS))

    # Step 2: Upgrade in place with upgrade-hierarchy.
    up1 = _run(hierarchy.upgrade_hierarchy(db))
    assert up1["docs_processed"] == 2
    assert up1["units_written"] >= 7
    assert up1["batches"] == 1
    assert up1["centroids"]["sections"] >= 3
    assert up1["centroids"]["files"] == 2

    # Step 3: Re-running upgrade-hierarchy is idempotent (0 new units).
    up2 = _run(hierarchy.upgrade_hierarchy(db))
    assert up2["docs_processed"] == 0
    assert up2["docs_skipped_done"] == 2
    assert up2["units_written"] == 0
    assert up2["batches"] == 0

    # Step 4: Zero-text-in-DB invariant: sentence prose must NOT appear in any store file.
    secret_phrase = b"primary pyro-fuse cutoff latency shall not exceed 12 ms"
    for p in (db / "store").rglob("*"):
        if p.is_file():
            assert secret_phrase not in p.read_bytes(), f"passage text leaked into {p}"

    # Step 5: Hierarchical retrieval finds the buried sentence with exact byte-range provenance
    # AND separates vision origin on the thermal diagram query.
    graph, vector = _run(store.engines())
    hits, timing = _run(hierarchy.hierarchical_retrieve(graph, vector, "pyro-fuse cutoff latency ms", k=3))
    assert hits
    top = hits[0]
    assert "best_unit" in top
    bu = top["best_unit"]
    assert bu["origin"] == "source_extraction"
    span_text, status = store.read_span(top["uri"], bu["offset"], bu["length"], bu["sha256"])
    assert status == "ok"
    assert "12 ms" in span_text
    assert bu["length"] < top["length"]  # atomic sentence span is tighter than enclosing passage

    vhits, _ = _run(hierarchy.hierarchical_retrieve(graph, vector, "dual-pass heat exchanger inverter cold plate", k=3))
    assert vhits
    assert vhits[0]["best_unit"]["origin"] == "generated_vision"

    # Step 6: Prune deletes DocUnits of removed document and updates centroids cleanly.
    doc_b.unlink()
    a_prune = index.parser().parse_args(["--db", str(db), "--no-enrich", "--prune"])
    _run(index.run(_scan_lines(corpus), a_prune))
    assert kb.count_nodes("DocFile") == 1
    remaining_units = kb._rows(kb._nodes, "type = 'DocUnit'")
    assert all("thermal_spec.md" not in r["name"] for r in remaining_units)
    assert kb._vectors(store.FILE_CENTROIDS).count_rows() == 1


def test_index_hierarchy_batches_passages_and_units_together(tmp_path, monkeypatch):
    import numpy as np
    from docmem import kb as kb_mod
    from docmem import sources

    monkeypatch.setattr(sources, "_disk_cache", None)
    embed_calls = []

    class RecordingEmbedder:
        spec, dims = "fake:batch", 8

        def embed(self, texts, *, batch_size=None):
            embed_calls.append(list(texts))
            out = []
            for t in texts:
                v = np.zeros(self.dims, dtype=np.float32)
                for w in t.lower().split():
                    v[sum(map(ord, w)) % self.dims] += 1.0
                out.append(v / (np.linalg.norm(v) or 1.0))
            return out

    corpus = tmp_path / "corpus"
    corpus.mkdir()
    (corpus / "a.md").write_text(
        "# Alpha\n\nFirst sentence of alpha. Second sentence of alpha.\n", encoding="utf-8"
    )
    (corpus / "b.md").write_text(
        "# Beta\n\nFirst sentence of beta. Second sentence of beta.\n", encoding="utf-8"
    )
    db = tmp_path / "kb"
    db.mkdir()
    (db / "docmem.json").write_text(
        json.dumps({"protocol": 1, "store": store.STORE_FORMAT, "embed": "fake:batch", "dims": 8}),
        encoding="utf-8",
    )
    rec_kb = kb_mod.KB(db, RecordingEmbedder())
    monkeypatch.setattr(store, "_kb", rec_kb)

    v_nodes_0 = len(rec_kb._nodes.list_versions())
    v_edges_0 = len(rec_kb._edges.list_versions())
    a_idx = index.parser().parse_args(["--db", str(db), "--no-enrich", "--no-keywords", "--hierarchy"])
    st = _run(index.run(_scan_lines(corpus), a_idx))

    assert st["batches"] == 1
    assert st["units_embedded"] == 4
    # Passages, sections, titles, AND atomic units were embedded together in one single batch call
    # and written in one graph_nodes commit + one graph_edges commit.
    assert len(embed_calls) == 1
    assert len(rec_kb._nodes.list_versions()) == v_nodes_0 + 1
    assert len(rec_kb._edges.list_versions()) == v_edges_0 + 1


def test_robust_centroid_resists_outliers():
    import numpy as np

    core = [
        np.array([1.0, 0.02, 0.0, 0.0], dtype=np.float32),
        np.array([1.0, -0.02, 0.01, 0.0], dtype=np.float32),
        np.array([1.0, 0.0, -0.01, 0.02], dtype=np.float32),
        np.array([1.0, 0.01, 0.02, -0.01], dtype=np.float32),
        np.array([1.0, -0.01, 0.0, 0.01], dtype=np.float32),
    ]
    outliers = [
        np.array([0.0, 1.0, 0.0, 0.0], dtype=np.float32),
        np.array([0.0, 0.0, 1.0, 0.0], dtype=np.float32),
    ]
    clean = np.mean(core, axis=0)
    clean /= np.linalg.norm(clean)

    noisy = core + outliers
    plain = np.mean([v / np.linalg.norm(v) for v in noisy], axis=0)
    plain /= np.linalg.norm(plain)
    robust = hierarchy._mean_unit_vec(noisy)

    plain_drift = 1.0 - float(np.dot(plain, clean))
    robust_drift = 1.0 - float(np.dot(robust, clean))
    assert robust_drift < plain_drift * 0.5

