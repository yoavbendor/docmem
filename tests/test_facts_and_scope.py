"""Tests for `docmem scope`, scoped `docmem find`, `docmem outline`, multi-handle `docmem read`,
and verified modeling fact generation (`docmem next-fact`)."""

import asyncio
import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("nanolance")

from docmem import facts, index, kb as kb_mod, scan, sources, store, surf, trace_log


def _run(coro):
    return asyncio.run(coro)


class FakeEmbedder:
    spec, dims = "fake:facts", 16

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
            "title": p.stem.replace("_", " "),
        }
        for rec in scan.scan_bytes(raw, doc, doc["title"], 180, 320):
            out.append(json.dumps(rec, ensure_ascii=False))
    out.append(json.dumps({"type": "scan_end", "roots": [root.resolve().as_uri()], "uris": uris}))
    return out


def _build_apollo_kb(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(sources, "_disk_cache", None)
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    (corpus / "Apollo_11.md").write_text(
        "# Apollo 11\n\n"
        "## Spacecraft\n\n"
        "Apollo 11 flew Command Module Columbia and Lunar Module Eagle (LM-5).\n"
        "The descent stage carried 8200 kg of propellant.\n",
        encoding="utf-8",
    )
    (corpus / "Apollo_13.md").write_text(
        "# Apollo 13\n\n"
        "## Cryogenic Oxygen Incident\n\n"
        "Oxygen Tank 2 ruptured 55 hours after launch, causing Service Module fuel cell failure.\n"
        "The crew powered down Odyssey and used Lunar Module Aquarius (LM-7) as a lifeboat.\n",
        encoding="utf-8",
    )
    (corpus / "Apollo_12.md").write_text(
        "# Apollo 12\n\n"
        "## Lightning Strike\n\n"
        "Apollo 12 was struck by lightning twice 36.5 seconds after liftoff.\n"
        "Flight controller John Aaron ordered SCE to AUX.\n",
        encoding="utf-8",
    )
    (corpus / "Saturn_V.md").write_text(
        "# Saturn V\n\n"
        "## First Stage S-IC\n\n"
        "The S-IC first stage uses five F-1 rocket engines producing 34.5 MN total thrust.\n"
        "Stage mass at liftoff is 2290000 kg.\n",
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
    monkeypatch.setattr(store, "configure", lambda *a, **kw: None)

    a_idx = index.parser().parse_args(["--db", str(db), "--no-enrich", "--no-keywords"])
    _run(index.run(_scan_lines(corpus), a_idx))
    return db, rec_kb


def test_scope_save_show_list_delete_and_hard_filter_find(tmp_path, monkeypatch, capsys):
    db, kb = _build_apollo_kb(tmp_path, monkeypatch)
    capsys.readouterr()

    # scope save must NEVER read source URIs
    monkeypatch.setattr(sources, "read_span", lambda *a, **kw: (_ for _ in ()).throw(AssertionError("no URI")))

    facts.scope_main(
        [
            "--db",
            str(db),
            "save",
            "apollo_11_13",
            "--title",
            "Apollo",
            "--title",
            "Saturn V",
            "--exclude-title",
            "Apollo 12",
        ]
    )
    saved = json.loads(capsys.readouterr().out)
    titles = {d["title"] for d in saved["documents"]}
    assert titles == {"Apollo 11", "Apollo 13", "Saturn V"}
    assert "Apollo 12" not in titles

    facts.scope_main(["--db", str(db), "list"])
    assert "apollo_11_13" in json.loads(capsys.readouterr().out)["scopes"]

    # Scoped find must NEVER return Apollo 12 even when querying its exact terms
    res_scoped = _run(surf.find(kb, "lightning SCE AUX Apollo 12", session="s_scope", scope="apollo_11_13"))
    assert all("Apollo_12" not in h["uri"] for h in res_scoped["hits"])

    # Unscoped find DOES see Apollo 12
    res_all = _run(surf.find(kb, "lightning SCE AUX Apollo 12", session="s_all"))
    assert any("Apollo_12" in h["uri"] for h in res_all["hits"])

    facts.scope_main(["--db", str(db), "delete", "apollo_11_13"])
    assert not facts.scope_path(db, "apollo_11_13").exists()


def test_outline_and_multi_handle_read(tmp_path, monkeypatch, capsys):
    db, kb = _build_apollo_kb(tmp_path, monkeypatch)

    orig_read = sources.read_span
    monkeypatch.setattr(sources, "read_span", lambda *a, **kw: (_ for _ in ()).throw(AssertionError("no URI")))

    res = _run(surf.find(kb, "Saturn V F-1", session="s_out"))
    h1 = res["hits"][0]["handle"]

    # outline must NEVER read source URIs and assigns handles for sections with passages
    out = _run(surf.outline_target(kb, h1, session="s_out"))
    assert out["sections"]
    with_p = [s for s in out["sections"] if s["passages"] > 0]
    assert with_p and all(s["handle"].startswith("H") for s in with_p)
    txt = surf.format_outline(out, db)
    assert "Outline:" in txt and "docmem read" in txt

    # Multi-handle read works via CLI entry point
    monkeypatch.setattr(sources, "read_span", orig_read)
    res2 = _run(surf.find(kb, "Apollo 11 Eagle", session="s_out"))
    h2 = res2["hits"][0]["handle"]
    surf.read_main(["--db", str(db), "--session", "s_out", h1, h2])
    captured = capsys.readouterr().out
    assert "[status: ok]" in captured
    assert captured.count("[status: ok]") >= 2


def test_quote_and_number_verification_guards():
    src = "The S-IC stage has 5 F-1 engines producing 34.5 MN (34500 kN) and mass 2,290,000 kg."
    assert facts.verify_quote_in_text("5 F-1 engines producing 34.5 MN", src)
    assert facts.verify_quote_in_text("5   F-1   engines\nproducing 34.5 mn", src)
    assert not facts.verify_quote_in_text("six F-1 engines", src)
    assert not facts.verify_quote_in_text("short", src)

    assert facts.verify_numbers_in_text({"value": 34.5, "unit": "MN"}, src) == (True, None)
    assert facts.verify_numbers_in_text({"value": 2290000, "unit": "kg"}, src) == (True, None)
    # Metric scaling: 34.5 MN == 34500 kN == 34500000 N
    assert facts.verify_numbers_in_text({"value": 34500000, "unit": "N"}, src) == (True, None)
    ok, bad = facts.verify_numbers_in_text({"value": 99.9, "unit": "MN"}, src)
    assert not ok and bad == "99.9"

    # Comma-formatted strings in fields and spelled-out English number words in prose
    src_words = "The S-IC was powered by five F-1 engines producing 7,500,000 lbf with one odd-parity bit."
    assert facts.verify_numbers_in_text({"thrust": "7,500,000 lbf", "engines": 5, "parity": 1}, src_words) == (True, None)

    # Passage windowing keeps each LLM call <= max_window_chars
    wins = facts._group_passage_windows(
        [{"text": "a" * 700}, {"text": "b" * 700}, {"text": "c" * 400}],
        max_window_chars=1200,
    )
    assert [len(w) for w in wins] == [1, 2]

    # Uncovered measurements detector flags missed spec values
    spec_txt = "Mass: 22,783 lb. Propellant: 18,000 lb. Thrust: 10,125 lbf. Isp: 311 s."
    missing = facts._uncovered_measurements(spec_txt, [{"claim": "Mass is 22,783 lb", "evidence_quote": "", "fields": {}}])
    assert len(missing) == 3

    # Truncated JSON array from a small/thinking model hitting max_tokens salvages complete facts
    truncated = (
        '{"facts": [\n'
        '  {"kind": "part", "subject": "Eagle", "claim": "Eagle has a descent stage.", '
        '"fields": {}, "evidence_quote": "descent stage"},\n'
        '  {"kind": "attribute", "subject": "Incomplete'
    )
    recovered = facts._parse_json_response(truncated)
    assert len(recovered["facts"]) == 1
    assert recovered["facts"][0]["subject"] == "Eagle"

    # Gemma 4 E2B style: one wrapper per fact, then bare fact objects with stray `]}` (seen on the
    # Saturn V S-IC section); every complete fact must survive, truncated tails are dropped.
    multi = (
        '{"facts": [{"kind": "part", "subject": "S-IC", "claim": "a", "fields": {}, "evidence_quote": "q1"}]}\n'
        '{"facts": [{"kind": "connection", "subject": "skirt", "claim": "b", "fields": {"to": "S-II"}, "evidence_quote": "q2"}]}\n'
        '{"kind": "part", "subject": "fuel tank", "claim": "c", "fields": {"shape": "cylindrical"}, "evidence_quote": "q3"}]}\n'
        '{"kind": "attribute", "subject": "skin", "claim": "d", "fields": {}, "evidence_quote": "q4"}]}\n'
        '{"kind": "part", "subject": "thrust structure", "claim": "e", "fields": {"x": "trunc'
    )
    recovered = facts._parse_json_response(multi)
    assert [f["subject"] for f in recovered["facts"]] == ["S-IC", "skirt", "fuel tank", "skin"]
    assert recovered["facts"][1]["fields"] == {"to": "S-II"}


class FakeChat:
    """Deterministic fake LLM returning a mix of valid facts, a hallucinated quote, and a hallucinated number."""

    def __init__(self):
        self.calls = 0

    def complete(self, system: str, user: str, max_tokens: int = 1200) -> str:
        self.calls += 1
        if "Apollo 11" in user:
            return json.dumps(
                {
                    "facts": [
                        {
                            "kind": "part",
                            "subject": "Apollo 11",
                            "scope_tag": "Apollo 11",
                            "claim": "Apollo 11 flew Command Module Columbia and Lunar Module Eagle.",
                            "fields": {"name": "Eagle", "id": "LM-5"},
                            "evidence_quote": "Apollo 11 flew Command Module Columbia and Lunar Module Eagle (LM-5).",
                        },
                        {
                            "kind": "attribute",
                            "subject": "Lunar Module Eagle",
                            "scope_tag": "Apollo 11",
                            "claim": "The descent stage carried 8200 kg of propellant.",
                            "fields": {"name": "propellant_mass", "value": 8200, "unit": "kg"},
                            "evidence_quote": "The descent stage carried 8200 kg of propellant.",
                        },
                        {
                            # Hallucinated quote -> must be rejected
                            "kind": "attribute",
                            "subject": "Lunar Module Eagle",
                            "scope_tag": "Apollo 11",
                            "claim": "Eagle carried 999 kg of helium.",
                            "fields": {"name": "helium_mass", "value": 999, "unit": "kg"},
                            "evidence_quote": "This quote does not exist anywhere in the passage.",
                        },
                        {
                            # Real quote, hallucinated number -> must be rejected
                            "kind": "attribute",
                            "subject": "Lunar Module Eagle",
                            "scope_tag": "Apollo 11",
                            "claim": "The descent stage carried 9500 kg of propellant.",
                            "fields": {"name": "propellant_mass", "value": 9500, "unit": "kg"},
                            "evidence_quote": "The descent stage carried 8200 kg of propellant.",
                        },
                    ]
                }
            )
        if "Apollo 13" in user:
            return json.dumps(
                {
                    "facts": [
                        {
                            "kind": "state",
                            "subject": "Apollo 13",
                            "scope_tag": "Apollo 13",
                            "claim": "After Oxygen Tank 2 ruptured, the crew used Lunar Module Aquarius as a lifeboat.",
                            "fields": {"on_event": "Oxygen Tank 2 ruptured", "to_state": "Lifeboat"},
                            "evidence_quote": "The crew powered down Odyssey and used Lunar Module Aquarius (LM-7) as a lifeboat.",
                        }
                    ]
                }
            )
        if "Saturn V" in user:
            return json.dumps(
                {
                    "facts": [
                        {
                            "kind": "attribute",
                            "subject": "Saturn V S-IC",
                            "scope_tag": "common",
                            "claim": "The S-IC first stage produces 34.5 MN total thrust from five F-1 engines.",
                            "fields": {"name": "total_thrust", "value": 34.5, "unit": "MN"},
                            "evidence_quote": "The S-IC first stage uses five F-1 rocket engines producing 34.5 MN total thrust.",
                        }
                    ]
                }
            )
        return json.dumps({"facts": []})


def test_next_fact_verification_cursor_dedup_export_and_trace(tmp_path, monkeypatch):
    db, kb = _build_apollo_kb(tmp_path, monkeypatch)

    trace_file = tmp_path / "trace.jsonl"
    trace_log.configure(trace_level=2, log_path=trace_file)
    try:
        # Save scope excluding Apollo 12
        scope_data = _run(
            facts.build_scope(kb, titles=["Apollo", "Saturn V"], exclude_titles=["Apollo 12"])
        )
        scope_data["name"] = "apollo_11_13"
        facts._write_private_json(facts.scope_path(db, "apollo_11_13"), scope_data)

        chat = FakeChat()

        # Pull facts 1 by 1 until done
        collected = []
        for _ in range(10):
            res = _run(facts.next_fact(kb, "apollo_11_13", chat, batch=1))
            collected.extend(res["facts"])
            if res["done"]:
                break

        assert res["done"] is True
        # Expect 4 verified facts across Apollo 11 (2), Apollo 13 (1), Saturn V (1); 0 from Apollo 12
        assert len(collected) == 4
        assert [f["fact_id"] for f in collected] == ["F1", "F2", "F3", "F4"]
        assert all(f["provenance"]["status"] == "ok" for f in collected)
        assert all("Apollo_12" not in f["provenance"]["uri"] for f in collected)
        # 2 hallucinated facts (bad quote + bad number) rejected
        assert res["progress"]["rejected_facts"] == 2

        # Export to rsysdsl reconcile KgExport format
        kg_out = tmp_path / "apollo_kg.json"
        exp = facts.export_kg_json(db, "apollo_11_13", kg_out)
        assert exp["facts"] == 4
        kg_data = json.loads(kg_out.read_text(encoding="utf-8"))
        assert isinstance(kg_data["entities"], dict) and "Apollo 11" in kg_data["entities"]
        assert isinstance(kg_data["conflicts_and_gaps"], list) and len(kg_data["facts"]) == 4

        # Trace log recorded mine_section and emit events
        events = [json.loads(line)["event"] for line in trace_file.read_text(encoding="utf-8").splitlines()]
        assert "facts.mine_section" in events
        assert "facts.emit" in events
    finally:
        trace_log.configure(trace_level=0)


def test_designator_numbers_resolved_from_title_context():
    text = "The command module Columbia carried the crew while Eagle landed."
    # "Apollo 11" is a designator from the document title, not a claimed measurement
    assert facts.verify_numbers_in_text({"parent": "Apollo 11"}, text, "Apollo 11 Apollo 11 › Mission")[0]
    # without context (old behaviour) or with a different title it is still rejected
    assert not facts.verify_numbers_in_text({"parent": "Apollo 11"}, text)[0]
    assert not facts.verify_numbers_in_text({"parent": "Apollo 12"}, text, "Apollo 11 Apollo 11 › Mission")[0]
    # measured values are never resolved from the title
    assert not facts.verify_numbers_in_text({"value": 11, "unit": "kg"}, text, "Apollo 11")[0]
