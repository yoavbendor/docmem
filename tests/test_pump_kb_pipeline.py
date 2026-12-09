"""Offline end-to-end tests of the KB side on a small, invented pump product line:
scan -> index -> scope -> next-fact -> export, plus the `docmem scope` / `docmem next-fact` CLIs.

No API keys, no network, no real model: embeddings are a deterministic hash and the LLM is a fake
that turns every sentence of the verified text it is shown into a fact (plus one invented fact that
the verifier must reject)."""

import asyncio
import hashlib
import json
import re
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("nanolance")

from docmem import document_cursor, export, facts, identifiers, index, kb as kb_mod, scan, section_cursor, sources, store, surf, trace_log

CORPUS = {
    "datasheets/P40_Pump.md": (
        "# P40 Pump\n\n"
        "## Hydraulics\n\n"
        "The P40 pump delivers 40 m3/h at 3.5 bar.\n"
        "The P40 impeller diameter is 180 mm.\n\n"
        "## Motor\n\n"
        "The P40 motor is rated at 5.5 kW.\n"
        "The P40 motor connects to controller CTL-200.\n"
    ),
    "datasheets/P60_Pump.md": (
        "# P60 Pump\n\n"
        "## Hydraulics\n\n"
        "The P60 pump delivers 60 m3/h at 4.2 bar.\n\n"
        "## Motor\n\n"
        "The P60 motor is rated at 7.5 kW.\n"
    ),
    "datasheets/Pump_Line_Overview.md": (
        "# Pump Line Overview\n\n"
        "## Shared parts\n\n"
        "Every pump in the line uses controller part ITM-4100.\n"
    ),
    "notes/Service_Log.md": (
        "# Service Log\n\n"
        "## Visits\n\n"
        "A technician replaced the shaft seal on site.\n"
    ),
}


def _run(coro):
    return asyncio.run(coro)


class HashEmbedder:
    spec, dims = "fake:pump", 16

    def embed(self, texts, *, batch_size=None):
        out = []
        for t in texts:
            v = np.zeros(self.dims, dtype=np.float32)
            for w in str(t).lower().split():
                v[sum(map(ord, w)) % self.dims] += 1.0
            out.append(v / (float(np.linalg.norm(v)) or 1.0))
        return out


class SentenceChat:
    """Fake extractor: one `attribute` fact per sentence (one per line in this corpus) in the VERIFIED TEXT block, with the first
    number as its value, plus one invented fact whose quote is not in the source."""

    def __init__(self, fenced: bool = False):
        self.calls = 0
        self.fenced = fenced

    def complete(self, system, user, max_tokens=None):
        self.calls += 1
        assert "VERIFIED TEXT" in user
        body = user.split("--- VERIFIED TEXT ---", 1)[1].split("--- END ---", 1)[0]
        items = []
        for sentence in (line.strip() for line in body.splitlines()):
            if not sentence.endswith("."):
                continue
            subject = " ".join(sentence.split()[1:3])
            fields = {"name": "spec"}
            num = re.search(r"(?<![A-Za-z0-9.])\d+(?:\.\d+)?", sentence)  # skip designators like P40
            if num:
                fields["value"] = float(num.group()) if "." in num.group() else int(num.group())
            items.append({"kind": "attribute", "subject": subject, "scope_tag": "common",
                          "claim": sentence, "fields": fields, "evidence_quote": sentence})
        items.append({"kind": "attribute", "subject": "invented", "claim": "It hums at 99 Hz.",
                      "fields": {"value": 99, "unit": "Hz"}, "evidence_quote": "The pump hums at exactly 99 Hz."})
        text = json.dumps({"facts": items})
        return f"```json\n{text}\n```" if self.fenced else text


def _scan_lines(root: Path) -> list[str]:
    out = [json.dumps({"type": "scan_start", "protocol": 1})]
    uris = []
    for p in sorted(root.rglob("*.md")):
        uri = p.resolve().as_uri()
        uris.append(uri)
        raw = p.read_bytes()
        doc = {"uri": uri, "sha256": hashlib.sha256(raw).hexdigest(), "size": len(raw),
               "mtime": p.stat().st_mtime, "title": p.stem.replace("_", " ")}
        for rec in scan.scan_bytes(raw, doc, doc["title"], 180, 320):
            out.append(json.dumps(rec, ensure_ascii=False))
    out.append(json.dumps({"type": "scan_end", "roots": [root.resolve().as_uri()], "uris": uris}))
    return out


@pytest.fixture
def pump_kb(tmp_path, monkeypatch):
    monkeypatch.setattr(sources, "_disk_cache", None)
    corpus = tmp_path / "corpus"
    for rel, text in CORPUS.items():
        p = corpus / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    db = tmp_path / "kb"
    db.mkdir()
    cfg = {"protocol": 1, "store": store.STORE_FORMAT, "embed": HashEmbedder.spec, "dims": HashEmbedder.dims,
           "id_prefixes": list(store.DEFAULT_ID_PREFIXES), "embed_entities": True}
    (db / "docmem.json").write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    monkeypatch.setattr(store, "_cfg", cfg)
    kb = kb_mod.KB(db, HashEmbedder())
    monkeypatch.setattr(store, "_kb", kb)
    monkeypatch.setattr(store, "configure", lambda *a, **kw: None)
    args = index.parser().parse_args(["--db", str(db), "--no-enrich", "--no-keywords"])
    _run(index.run(_scan_lines(corpus), args))
    return db, kb, corpus


def _save_scope(db, kb, name, **selectors):
    data = _run(facts.build_scope(kb, **selectors))
    data["name"] = name
    facts._write_private_json(facts.scope_path(db, name), data)
    return data


def _drain(kb, scope, chat, *, until_empty=False, **kw):
    """Pull facts until `done` (or, with ``until_empty``, until a call returns none)."""
    out = []
    for _ in range(50):
        res = _run(facts.next_fact(kb, scope, chat, batch=3, **kw))
        out.extend(res["facts"])
        if res["done"] or (until_empty and not res["facts"]):
            return out, res
    raise AssertionError("next_fact never finished")


def test_document_cursor_is_independent_and_pins_scope(pump_kb):
    db, kb, _ = pump_kb
    _save_scope(db, kb, "line", titles=["pump"])

    def get(caller, cursor=""):
        return _run(document_cursor.next_document(kb, db, caller, "line", cursor))

    alice = get("alice")
    bob = get("bob", "0")
    assert alice["document"] == bob["document"]
    assert alice["document"]["status"] == "ok"
    assert "40 m3/h" in alice["document"]["passages"][0]["text"]
    assert alice["next_cursor"] != bob["next_cursor"]
    with pytest.raises(ValueError, match="different caller"):
        get("bob", alice["next_cursor"])

    _save_scope(db, kb, "line", titles=["log"])
    second = get("alice", alice["next_cursor"])
    assert second == get("alice", alice["next_cursor"])
    assert second["document"] == get("bob", bob["next_cursor"])["document"]
    assert second["document"]["title"] == "P60 Pump"
    third = get("alice", second["next_cursor"])
    assert third["document"]["title"] == "Pump Line Overview"
    assert get("alice", third["next_cursor"]) == {"document": None, "next_cursor": None, "done": True}
    assert get("alice")["document"]["title"] == "Service Log"


def test_document_cursor_order_and_missing_documents(pump_kb):
    db, kb, _ = pump_kb
    entries = [
        ("other", "file:///other.txt"),
        ("confluence", "https://confluence.example/spaces/PRJ/pages/12?version=3"),
        ("PolarionItem/PRJ/PRJ-9", "http://127.0.0.1:8000/w/index.php?oldid=6"),
        ("SharePoint/site.sharepoint.com/docs/test.pptx", "http://127.0.0.1:8000/w/index.php?oldid=5"),
        ("manual.pdf", "https://example.test/manual.pdf"),
        ("SharePoint/site.sharepoint.com/docs/test%2Exlsx", "http://127.0.0.1:8000/w/index.php?oldid=3"),
        ("SharePoint/site.sharepoint.com/docs/test.docx", "http://127.0.0.1:8000/w/index.php?oldid=2"),
        ("File:a drawing.vsdx", "http://127.0.0.1:8000/w/index.php?oldid=1"),
    ]
    facts._write_private_json(facts.scope_path(db, "line"), {
        "documents": [{"doc_id": str(i), "title": title, "uri": uri} for i, (title, uri) in enumerate(entries)],
    })
    cursor = ""
    ordered = []
    for _ in entries:
        page = _run(document_cursor.next_document(kb, db, "caller", "line", cursor))
        ordered.append(page["document"]["source_type"])
        assert page["document"]["status"] == "missing"
        cursor = page["next_cursor"]
    assert ordered == ["visio", "sharepoint-docx", "excel", "pdf", "sharepoint", "polarion", "confluence", "other"]


def test_document_cursor_cli_keeps_duplicate_titles_and_signals_end(pump_kb, capsys):
    db, _, _ = pump_kb
    facts._write_private_json(facts.scope_path(db, "duplicates"), {
        "documents": [
            {"doc_id": uri, "title": "Same name", "uri": uri}
            for uri in ("file:///b.md", "file:///a.md")
        ],
    })
    args = ["--db", str(db), "--metadata-only", "reader", "duplicates"]
    document_cursor.main(args)
    first = json.loads(capsys.readouterr().out)
    assert first["document"]["uri"] == "file:///a.md"
    assert first["document"]["status"] == "metadata_only"
    document_cursor.main([*args, first["next_cursor"]])
    second = json.loads(capsys.readouterr().out)
    assert second["document"]["uri"] == "file:///b.md"
    with pytest.raises(SystemExit) as end:
        document_cursor.main([*args, second["next_cursor"]])
    assert end.value.code == 1
    assert json.loads(capsys.readouterr().out)["document"] is None
    with pytest.raises(SystemExit) as error:
        document_cursor.main([*args, "bad-cursor"])
    assert error.value.code == 2
    assert not capsys.readouterr().out


def test_section_cursor_matches_agent_read_and_visits_every_heading(pump_kb):
    db, kb, corpus = pump_kb
    uri = (corpus / "datasheets/P40_Pump.md").as_uri()
    outline = _run(surf.outline_target(kb, uri, session="outline"))
    bulk = _run(section_cursor.all_sections(kb, uri, 6000))["sections"]
    cursor = ""
    actual = []
    while True:
        page = _run(section_cursor.next_section(kb, db, "reader", uri, cursor, max_bytes=6000))
        if page["done"]:
            assert page["section"] is None
            break
        actual.append(page["section"])
        cursor = page["next_cursor"]
    assert actual == bulk
    assert [s["path"] for s in actual] == [s["path"] for s in outline["sections"]]
    for section, item in zip(actual, outline["sections"]):
        if not item["handle"]:
            assert section["status"] == "no_passages"
            continue
        read = _run(surf.read_target(kb, item["handle"], session="outline", no_learn=True))
        assert (section["status"], section["text"]) == (read["status"], read["text"])
    assert _run(section_cursor.all_sections(kb, "file:///nonexistent", 0))["document_status"] == "missing"


def _export(db, scope, out, *extra):
    try:
        export.main(["--db", str(db), "--quiet", *extra, scope, str(out)])
    except SystemExit as exc:
        return exc.code
    return 0


def test_export_reads_every_section_once_and_matches_section_cursor(pump_kb, tmp_path, capsys):
    db, kb, corpus = pump_kb
    _save_scope(db, kb, "line", titles=["pump"])
    out = tmp_path / "export"
    assert _export(db, "line", out) == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["documents"] == 3 and summary["documents_ok_pct"] == 100.0
    docs = [json.loads(line) for line in (out / "documents.jsonl").read_text().splitlines()]
    assert [d["number"] for d in docs] == [1, 2, 3]
    assert all(d["status"] == "ok" for d in docs)
    sections = [json.loads(line) for line in (out / "sections.jsonl").read_text().splitlines()]
    for doc in docs:
        expected = _run(section_cursor.all_sections(kb, doc["uri"], 0))["sections"]
        assert [s for s in sections if s["uri"] == doc["uri"]] == expected
        assert doc["sections"] == len(expected)
    p40 = next(d for d in docs if d["title"] == "P40 Pump")
    text = Path(p40["text_path"]).read_text(encoding="utf-8")
    assert "40 m3/h" in text and "5.5 kW" in text and "\n\n\n" not in text
    cov = json.loads((out / "coverage.json").read_text())
    assert cov["sections"]["total"] == len(sections)
    assert cov["sections"]["by_status"]["ok"] == sum(s["status"] == "ok" for s in sections)
    assert cov["problems"] == []
    assert (out / "links.tsv").read_text().startswith("source_title\tsource_uri\t")
    assert "# Coverage: line" in (out / "coverage.md").read_text()


def test_export_is_deterministic_across_worker_counts(pump_kb, tmp_path, capsys):
    db, kb, _ = pump_kb
    _save_scope(db, kb, "line", titles=["pump"])
    outputs = []
    for workers in ("1", "4"):
        out = tmp_path / f"w{workers}"
        assert _export(db, "line", out, "--workers", workers) == 0
        outputs.append(tuple((out / name).read_text().replace(str(out), "OUT")
                             for name in ("documents.jsonl", "sections.jsonl", "links.json"))
                       )
    strip = lambda text: re.sub(r'"seconds": [0-9.]+', '"seconds": 0', text)
    assert [strip(t) for t in outputs[0]] == [strip(t) for t in outputs[1]]


def test_export_check_only_reports_missing_documents_and_thresholds(pump_kb, tmp_path, capsys):
    db, kb, corpus = pump_kb
    data = _save_scope(db, kb, "line", titles=["pump"])
    data["documents"].append({"doc_id": "gone", "title": "Gone", "uri": "file:///gone.md"})
    facts._write_private_json(facts.scope_path(db, "line"), data)
    out = tmp_path / "check"
    assert _export(db, "line", out, "--check-only", "--min-documents-ok", "100") == 3
    assert not (out / "assets").exists()
    sections = [json.loads(line) for line in (out / "sections.jsonl").read_text().splitlines()]
    assert sections and all("text" not in s and "chars" in s for s in sections)
    cov = json.loads((out / "coverage.json").read_text())
    assert cov["documents"]["by_status"] == {"missing": 1, "ok": 3}
    assert [p["title"] for p in cov["problems"]] == ["Gone"]
    assert "`missing` Gone" in (out / "coverage.md").read_text()
    assert _export(db, "line", tmp_path / "check2", "--check-only", "--min-documents-ok", "75") == 0


def test_export_resume_finishes_an_interrupted_export_from_its_pinned_plan(pump_kb, tmp_path, capsys):
    db, kb, _ = pump_kb
    _save_scope(db, kb, "line", titles=["pump"])
    full, cut = tmp_path / "full", tmp_path / "cut"
    assert _export(db, "line", full) == 0
    assert _export(db, "line", cut) == 0
    assert _export(db, "line", cut) == 2  # not empty without --resume
    docs = (cut / "documents.jsonl").read_text().splitlines()
    (cut / "documents.jsonl").write_text(docs[0] + "\n" + docs[1][:20])  # crash mid-record
    _save_scope(db, kb, "line", titles=["log"])  # the scope changes; the pinned plan does not
    assert _export(db, "line", cut, "--resume") == 0
    norm = lambda out, name: re.sub(r'"seconds": [0-9.]+', "", (out / name).read_text().replace(str(out), "OUT"))
    for name in ("documents.jsonl", "sections.jsonl", "links.json"):
        assert norm(cut, name) == norm(full, name)
    assert sorted(p.name for p in (cut / "assets").iterdir()) == ["000001", "000002", "000003"]


def test_export_match_saves_a_scope_when_none_exists(pump_kb, tmp_path, capsys):
    db, _, _ = pump_kb
    assert _export(db, "pumps", tmp_path / "nomatch") == 2
    assert _export(db, "pumps", tmp_path / "m", "--match", "pump") == 0
    assert facts.load_scope(db, "pumps")["documents"]


def test_section_inventories_equal_one_document_at_a_time(pump_kb):
    db, kb, corpus = pump_kb
    uris = sorted(p.resolve().as_uri() for p in corpus.rglob("*.md")) + ["file:///nonexistent"]
    bulk = _run(section_cursor.section_inventories(kb, uris))
    for uri in uris:
        assert bulk[uri] == _run(section_cursor.section_inventory(kb, uri))


# ---------------------------------------------------------------- scan


def test_scan_cuts_sections_and_passages_with_exact_offsets():
    raw = CORPUS["datasheets/P40_Pump.md"].encode()
    doc = {"uri": "file:///p40.md", "sha256": hashlib.sha256(raw).hexdigest(), "size": len(raw), "mtime": 0,
           "title": "P40 Pump"}
    recs = list(scan.scan_bytes(raw, doc, "P40 Pump", 180, 320))
    secs = [r for r in recs if r["type"] == "section"]
    passages = [r for r in recs if r["type"] == "passage"]
    assert [s["path"] for s in secs] == [["P40 Pump"], ["P40 Pump", "Hydraulics"], ["P40 Pump", "Motor"]]
    assert [s["line"] for s in secs] == [1, 3, 8]
    assert [p["path"][-1] for p in passages] == ["Hydraulics", "Motor"]
    assert recs[-1]["type"] == "end" and recs[-1]["passages"] == len(passages)
    for p in passages:
        span = raw[p["offset"]:p["offset"] + p["length"]]
        assert hashlib.sha256(span).hexdigest() == p["sha256"]
    # Every sentence of the source lands in some passage
    joined = b"\n".join(raw[p["offset"]:p["offset"] + p["length"]] for p in passages).decode()
    assert "5.5 kW" in joined and "180 mm" in joined


# ---------------------------------------------------------------- scope


def test_scope_selectors_and_exclusions(pump_kb):
    db, kb, corpus = pump_kb
    titles = lambda d: sorted(x["title"] for x in d["documents"])  # noqa: E731

    by_title = _run(facts.build_scope(kb, titles=["pump"], exclude_titles=["P60"]))
    assert titles(by_title) == ["P40 Pump", "Pump Line Overview"]
    assert by_title["section_count"] >= 3

    notes_prefix = (corpus / "notes").resolve().as_uri()
    by_prefix = _run(facts.build_scope(kb, uri_prefixes=[notes_prefix]))
    assert titles(by_prefix) == ["Service Log"]
    assert by_prefix["documents"][0]["basis"] == f"uri_prefix:{notes_prefix}"

    p60 = (corpus / "datasheets/P60_Pump.md").resolve().as_uri()
    by_uri = _run(facts.build_scope(kb, uris=[p60]))
    assert titles(by_uri) == ["P60 Pump"]
    sheets = _run(facts.build_scope(kb, uri_prefixes=[(corpus / "datasheets").resolve().as_uri()], exclude_uris=[p60]))
    assert titles(sheets) == ["P40 Pump", "Pump Line Overview"]

    assert _run(facts.build_scope(kb, titles=["no such doc"]))["document_count"] == 0

    with pytest.raises(SystemExit, match="unknown scope"):
        facts.load_scope(db, "missing")


# ---------------------------------------------------------------- next-fact


def test_next_fact_verifies_every_fact_and_persists_cursor(pump_kb):
    db, kb, _ = pump_kb
    _save_scope(db, kb, "line", titles=["pump"])
    chat = SentenceChat(fenced=True)  # fenced JSON must parse too

    collected, res = _drain(kb, "line", chat)
    claims = [f["claim"] for f in collected]
    assert "The P40 motor is rated at 5.5 kW." in claims
    assert "The P60 pump delivers 60 m3/h at 4.2 bar." in claims
    assert "Every pump in the line uses controller part ITM-4100." in claims
    assert not any("seal" in c for c in claims)  # Service Log is out of scope
    assert not any(f["subject"] == "invented" for f in collected)
    assert res["progress"]["rejected_facts"] == res["progress"]["llm_calls"] >= 5  # one invented fact per section
    assert [f["fact_id"] for f in collected] == [f"F{i}" for i in range(1, len(collected) + 1)]
    for f in collected:
        prov = f["provenance"]
        assert prov["status"] == "ok" and prov["uri"].startswith("file://") and prov["sha256"]
        assert f["evidence_quote"] in Path(prov["uri"].removeprefix("file://")).read_text(encoding="utf-8")

    # The cursor is persisted: another call mines nothing and calls no model
    calls = chat.calls
    again = _run(facts.next_fact(kb, "line", chat, batch=5))
    assert again["facts"] == [] and again["done"] and chat.calls == calls

    # reset starts over from F1
    fresh = _run(facts.next_fact(kb, "line", SentenceChat(), batch=1, reset=True))
    assert fresh["facts"][0]["fact_id"] == "F1"

    # Export to the KgExport shape rsysdsl reads
    out = db.parent / "kg.json"
    summary = facts.export_kg_json(db, "line", out)
    kg = json.loads(out.read_text(encoding="utf-8"))
    assert summary["facts"] == len(kg["facts"]) >= 1
    assert set(kg) == {"engine", "entities", "conflicts_and_gaps", "facts"}


def test_next_fact_section_prefix_variant_and_kind_filters(pump_kb):
    db, kb, _ = pump_kb
    _save_scope(db, kb, "line", titles=["pump"])

    motor, _ = _drain(kb, "line", SentenceChat(), until_empty=True,
                       section_prefixes=["P40 Pump › Motor"])
    assert motor and all(f["provenance"]["section_path"].startswith("P40 Pump › Motor") for f in motor)
    assert {f["claim"] for f in motor} == {"The P40 motor is rated at 5.5 kW.",
                                           "The P40 motor connects to controller CTL-200."}

    _save_scope(db, kb, "line2", titles=["pump"])
    p40, _ = _drain(kb, "line2", SentenceChat(), until_empty=True, variants=["P40", "P60"],
                    only_variant="P40")
    tags = {f["scope_tag"] for f in p40}
    assert "P60" not in tags and "P40" in tags
    assert all(f["scope_tag_basis"] in ("structure", "model") for f in p40)
    assert any(f["scope_tag"] == "common" for f in p40)  # the overview names no single variant

    _save_scope(db, kb, "line3", titles=["pump"])
    parts, res = _drain(kb, "line3", SentenceChat(), kind="part")
    assert parts == [] and res["done"]  # the fake only emits attributes

    with pytest.raises(ValueError, match="batch"):
        _run(facts.next_fact(kb, "line3", SentenceChat(), batch=0))


@pytest.mark.parametrize("filters", [{"section_prefixes": ["P40 Pump › Motor"]},
                                     {"variants": ["P40", "P60"], "only_variant": "P40"}])
def test_next_fact_reports_done_when_filtered_work_is_exhausted(pump_kb, filters):
    db, kb, _ = pump_kb
    _save_scope(db, kb, "line", titles=["pump"])
    _, res = _drain(kb, "line", SentenceChat(), **filters)  # raises if `done` never turns true
    assert res["done"] and res["facts"] == []
    # Work outside the filter is still there for an unfiltered call
    rest, _ = _drain(kb, "line", SentenceChat())
    assert rest


def test_extract_handles_bad_json_and_runs_coverage_followup():
    passages = [{"uri": "file:///x.md", "offset": 0, "length": 10, "line": 1, "sha256": "h",
                 "text": "Flow is 40 m3/h. Head is 32 m. Power is 5.5 kW. Mass is 61 kg. Speed is 2900 rpm."}]

    class Replies:
        def __init__(self, replies):
            self.replies, self.users = list(replies), []

        def complete(self, system, user, max_tokens=None):
            self.users.append(user)
            return self.replies.pop(0)

    bad = Replies(["this is not json at all"])
    v, r = facts._extract_facts_from_section(bad, doc_title="D", section_path="D › S", passages=passages)
    assert v == [] and r[0]["reason"].startswith("json_parse_error")

    first = {"facts": [{"kind": "attribute", "subject": "pump", "claim": "Flow is 40 m3/h.",
                        "fields": {"value": 40}, "evidence_quote": "Flow is 40 m3/h."}]}
    follow = {"facts": [{"kind": "attribute", "subject": "pump", "claim": "Mass is 61 kg.",
                         "fields": {"value": 61, "unit": "kg"}, "evidence_quote": "Mass is 61 kg."},
                        {"kind": "bogus", "subject": "pump", "claim": "x", "evidence_quote": "Mass is 61 kg."}]}
    chat = Replies([json.dumps(first), json.dumps(follow)])
    v, r = facts._extract_facts_from_section(chat, doc_title="D", section_path="D › S", passages=passages)
    assert [f["claim"] for f in v] == ["Flow is 40 m3/h.", "Mass is 61 kg."]
    assert [x["reason"] for x in r] == ["invalid_kind:bogus"]
    assert len(chat.users) == 2 and "were missed" in chat.users[1]  # >= 3 measurements left uncovered

    off = Replies([json.dumps(first)])
    facts._extract_facts_from_section(off, doc_title="D", section_path="D › S", passages=passages,
                                      enable_coverage_followup=False)
    assert len(off.users) == 1


def test_parse_json_response_salvages_small_model_output():
    fact = {"kind": "part", "subject": "P40", "claim": "c", "evidence_quote": "q"}
    two_wrappers = json.dumps({"facts": [fact]}) + "\n" + json.dumps({"facts": [dict(fact, subject="P60")]})
    assert [f["subject"] for f in facts._parse_json_response(two_wrappers)["facts"]] == ["P40", "P60"]
    truncated = '{"facts": [' + json.dumps(fact) + ', {"kind": "part", "subj'
    assert facts._parse_json_response(truncated)["facts"] == [fact]
    bare = json.dumps(fact) + "\n" + json.dumps(dict(fact, subject="P60")) + "]}"
    assert len(facts._parse_json_response(bare)["facts"]) == 2
    assert facts._parse_json_response('```json\n{"facts": []}\n```') == {"facts": []}
    with pytest.raises(json.JSONDecodeError):
        facts._parse_json_response("nothing here")


# ---------------------------------------------------------------- CLIs


def test_scope_and_next_fact_cli(pump_kb, capsys, monkeypatch):
    db, kb, _ = pump_kb
    facts.scope_main(["--db", str(db), "save", "sheets", "--title", "pump", "--exclude-title", "overview"])
    saved = json.loads(capsys.readouterr().out)
    assert saved["name"] == "sheets" and saved["document_count"] == 2

    facts.scope_main(["--db", str(db), "list"])
    assert json.loads(capsys.readouterr().out) == {"scopes": ["sheets"]}
    facts.scope_main(["--db", str(db), "show", "sheets"])
    assert json.loads(capsys.readouterr().out)["document_count"] == 2
    facts.scope_main(["--db", str(db), "sections", "sheets"])
    secs = json.loads(capsys.readouterr().out)["sections"]
    assert any("5.5 kW" in s["text"] for s in secs)

    import docmem.llm as llm_mod
    monkeypatch.setattr(llm_mod, "open_chat", lambda *a, **kw: SentenceChat())
    facts.next_fact_main(["--db", str(db), "--scope", "sheets", "--batch", "2", "--json"])
    res = json.loads(capsys.readouterr().out)
    assert len(res["facts"]) == 2 and res["facts"][0]["fact_id"] == "F1"

    facts.next_fact_main(["--db", str(db), "--scope", "sheets", "--batch", "1"])
    text = capsys.readouterr().out
    assert "=== F3 [attribute]" in text and "Quote:" in text and "Progress:" in text

    out = db.parent / "sheets_kg.json"
    facts.next_fact_main(["--db", str(db), "--scope", "sheets", "--export-kg", str(out)])
    assert json.loads(capsys.readouterr().out)["facts"] >= 3 and out.exists()

    facts.scope_main(["--db", str(db), "delete", "sheets"])
    removed = json.loads(capsys.readouterr().out)["files_removed"]
    assert len(removed) == 2 and not facts.scope_path(db, "sheets").exists()


def test_next_fact_emits_trace_events(pump_kb, tmp_path):
    db, kb, _ = pump_kb
    _save_scope(db, kb, "line", titles=["P60"])
    trace_file = tmp_path / "trace.jsonl"
    trace_log.configure(trace_level=2, log_path=trace_file)
    try:
        _drain(kb, "line", SentenceChat())
    finally:
        trace_log.configure(trace_level=0)
    events = [json.loads(line)["event"] for line in trace_file.read_text(encoding="utf-8").splitlines()]
    assert events.count("facts.mine_section") == 2 and "facts.emit" in events


# ---------------------------------------------------------------- identifiers


def test_identifier_pattern_custom_prefixes_and_byte_offsets():
    text = "Pumpe – ITM-4100 und CTL 200; not XITM-1 or ITM-12a."
    rows = identifiers.mentions(text, prefixes=["ITM", "CTL"])
    assert [r["anchor"] for r in rows] == ["ITM-4100", "CTL 200"]
    assert [r["target"] for r in rows] == ["ITM4100", "CTL200"]
    raw = text.encode("utf-8")
    for r in rows:
        assert raw[r["offset"]:r["offset"] + r["length"]].decode() == r["anchor"]

    # Longer prefixes win over shorter ones that share a start
    assert [r["anchor"] for r in identifiers.mentions("see ABC12 and AB 7", prefixes=["AB", "ABC"])] == ["ABC12", "AB 7"]
    # An empty prefix list matches nothing
    assert identifiers.mentions("ITM-4100", prefixes=[]) == []


def test_export_assets_visio_text_downloads_and_rendered_extraction(tmp_path, monkeypatch):
    payload = {"http://bridge/original": b"vsdx", "http://bridge/preview": b"png?"}
    monkeypatch.setattr(export, "visio_attachments", lambda row: [
        {"kind": "original", "uri": "http://bridge/original", "size": 4},
        {"kind": "preview", "uri": "http://bridge/preview", "size": 9},  # wrong size: must fail
    ] if row["source_type"] == "visio" else [])
    monkeypatch.setattr(export.sources, "fetch", lambda url, *a, **kw: payload[url])
    sections = [
        {"path": "D › Shapes", "status": "ok", "text": "Pump\nValve\n"},
        {"path": "D › Connections", "status": "ok", "text": "Pump -> Valve\n"},
        {"path": "D › AI-generated description", "status": "ok", "text": "A pump feeds a valve.\n"},
        {"path": "D › Page 2", "status": "changed", "text": "stale"},
    ]
    record = {"title": "File:D.vsdx", "uri": "http://127.0.0.1/w/index.php?oldid=1", "source_type": "visio"}
    export.write_assets(record, sections, tmp_path / "v")
    assert set(record["visio_text_paths"]) == {"shapes", "connectors", "vision"}
    assert Path(record["visio_text_paths"]["connectors"]).read_text() == "# D › Connections\n\nPump -> Valve\n"
    assert "stale" not in Path(record["text_path"]).read_text()
    original, preview = record["attachments"]
    assert original["download_status"] == "saved" and Path(original["local_path"]).read_bytes() == b"vsdx"
    assert preview["download_status"] == "failed" and not (tmp_path / "v" / "preview.png").exists()

    def extract(uri, target):
        if uri.endswith("gone"):
            return "missing"
        target.mkdir()
        (target / "doc.md").write_text("![fig](media/f.png)")
        return "ok"

    monkeypatch.setattr(export.docx_pdf, "extract_assets", extract)
    docx = {"title": "Spec", "uri": "docmem-docx://abc", "source_type": "sharepoint-docx"}
    export.write_assets(docx, [], tmp_path / "d")
    assert docx["rendered_assets"]["status"] == "saved" and "text_path" not in docx
    gone = {"title": "Old", "uri": "docmem-docx://gone", "source_type": "sharepoint-docx"}
    export.write_assets(gone, [], tmp_path / "g")
    assert gone["rendered_assets"] == {"status": "missing"}
    cov = export.coverage("s", [
        {**r, "number": i, "status": "ok", "section_status": {}} for i, r in enumerate((record, docx, gone), 1)
    ], [], False)
    assert cov["assets"] == {"failed": 2, "saved": 2}


def test_export_target_url_points_links_at_their_original_page():
    def link(kind, target, source, fragment=""):
        return {"kind": kind, "target": target, "fragment": fragment, "source_uri": source}
    wp = "https://en.wikipedia.org/w/index.php?oldid=1384618215"
    assert export.target_url(link("wiki", "S-IVB", wp)) == "https://en.wikipedia.org/wiki/S-IVB"
    assert export.target_url(link("wiki", "Apollo 1", wp, "Command module redesign")) == \
        "https://en.wikipedia.org/wiki/Apollo_1#Command_module_redesign"
    assert export.target_url(link("wiki", "Spacecraft–lunar module adapter", wp)) == \
        "https://en.wikipedia.org/wiki/Spacecraft%E2%80%93lunar_module_adapter"
    assert export.target_url(link("wiki", "Pump P40", "https://wiki.example/w/index.php?oldid=7")) == \
        "https://wiki.example/w/index.php?title=Pump_P40"
    assert export.target_url(link("wiki", "Drawing", "http://127.0.0.1:8000/w/index.php?oldid=5")) is None
    assert export.target_url(link("url", "https://example.test/x", "file:///a.md")) == "https://example.test/x"
    assert export.target_url(link("wiki", "Other", "file:///a.md")) is None
    assert export.target_url(link("id", "CAB-123", wp)) is None


def test_export_index_terms_split_merged_and_ontology_concepts():
    class Graph:  # no catalog (no root): learned terms are empty
        async def get_filtered_graph_data(self, filters, include_edges=False):
            return [
                {"id": "m1", "type": "DocConcept", "name": "Pump", "kind": "device", "aliases": '["pumps"]',
                 "n_docs": 2},
                {"id": "o1", "type": "DocConcept", "name": "Hydraulics", "scheme": "eng", "uri": "http://o/1",
                 "level": 1, "definition": "Fluid power."},
                {"id": "o2", "type": "DocConcept", "name": "Unused", "scheme": "eng", "uri": "http://o/2"},
            ], []

        def edges(self, rels=None, src=None, **kw):
            assert rels == ["about_concept"]
            return [(s, "o1", "about_concept", {"score": sc}) for s, sc in (("d1", 0.7), ("s1", 0.6), ("x", 0.9))
                    if s in src]

    terms = asyncio.run(export.index_terms(Graph(), {"d1": {"uri": "file:///a"}, "s1": {"section_id": "s1"}}))
    assert terms["learned"] == []
    assert terms["concepts"] == [{"name": "Pump", "kind": "device", "aliases": ["pumps"], "n_docs": 2}]
    assert terms["ontology"] == [{"name": "Hydraulics", "scheme": "eng", "level": 1, "definition": "Fluid power.",
                                  "items": [{"uri": "file:///a", "score": 0.7}, {"section_id": "s1", "score": 0.6}]}]


def test_export_then_vault_passes_the_vault_check(pump_kb, tmp_path, capsys):
    from docmem import vault
    db, kb, _ = pump_kb
    _save_scope(db, kb, "line", titles=["pump"])
    assert _export(db, "line", tmp_path / "export") == 0
    result = vault.write_vault(tmp_path / "export", tmp_path / "vault")
    assert result["notes"] == 3
    note = (tmp_path / "vault" / "line" / "P40 Pump.md").read_text()
    assert "## Hydraulics" in note and "40 m3/h" in note and "source: file://" in note
    # a section's indexed span holds its subsections; the note writes each part once
    assert note.count("## Hydraulics") == 1 and note.count("40 m3/h") == 1, note
    terms = json.loads((tmp_path / "export" / "terms.json").read_text())
    assert set(terms) == {"id_prefixes", "learned", "concepts", "ontology"} and "REQ" in terms["id_prefixes"]
    pages = sorted(p.name for p in (tmp_path / "vault" / "line" / "_index").iterdir())
    assert pages == ["line identifiers.md", "line indexes.md"] and result["index_identifiers"] == 1
    check = vault.check_vault(tmp_path / "vault")
    assert check["ok"], check["problems"]
    assert check["front_matter_ok"] == 3 + len(pages) - 1  # the notes and every index page but the hub
