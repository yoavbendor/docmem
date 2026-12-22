"""Focused unit tests for sysmap, librarian, gather, and surf hardening fixes."""

import asyncio
import hashlib
import json
import os
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from docmem import gather, librarian, local_llm, sources, surf, sysmap


def _run(coro):
    return asyncio.run(coro)


class _FakeKB:
    """Minimal in-memory KB stub for sysmap/librarian/gather/surf unit tests without nanolance."""

    def __init__(self, root: Path, files: dict[str, dict] | None = None, passages: dict[str, list[dict]] | None = None):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self._nodes = "nodes"
        self.files = files or {}       # uri -> DocFile props
        self.passages = passages or {} # uri -> list[DocPassage props]

    def _rows(self, table, where=None):
        if where == "type = 'DocFile'":
            return [{"name": uri, **props} for uri, props in self.files.items()]
        return []

    async def get_nodes(self, ids):
        by_id = {}
        for uri, p in self.files.items():
            by_id[str(p.get("id", uri))] = {"id": str(p.get("id", uri)), "props": {"type": "DocFile", "name": uri, **p}}
        for uri, ps in self.passages.items():
            for p in ps:
                by_id[str(p["id"])] = {"id": str(p["id"]), "props": {"type": "DocPassage", "name": uri, **p}}
        return [by_id[str(i)] for i in ids if str(i) in by_id]

    def edges(self, rels=None, src=None, dst=None, src_type=None):
        return []

    async def get_filtered_graph_data(self, filters, include_edges=False):
        out = []
        for f in filters:
            types = f.get("type") or []
            names = set(f.get("name") or [])
            if "DocFile" in types:
                for u, p in self.files.items():
                    if not names or u in names:
                        out.append({"id": p.get("id", u), "props": {"type": "DocFile", "name": u, **p}})
            if "DocPassage" in types:
                for u, ps in self.passages.items():
                    if not names or u in names:
                        for p in ps:
                            out.append({"id": p["id"], "props": {"type": "DocPassage", "name": u, **p}})
        return out, []

    async def has_collection(self, name):
        return False

    async def embed_text(self, texts):
        out = []
        for t in texts:
            v = np.zeros(128, dtype=np.float32)
            for w in str(t).lower().replace(";", " ").replace("=", " ").split():
                idx = int(hashlib.md5(w.encode()).hexdigest()[:8], 16) % 128
                v[idx] += 1.0
            n = float(np.linalg.norm(v))
            out.append(v / (n or 1.0))
        return out


@pytest.fixture
def fake_nodes_of(monkeypatch):
    async def _nodes_of(kb, ntype, names):
        if isinstance(kb, _FakeKB):
            if ntype == "DocFile":
                return [{"id": kb.files[u].get("id", u), "name": u, **kb.files[u]} for u in names if u in kb.files]
            if ntype == "DocPassage":
                return [{"name": u, **p} for u in names for p in kb.passages.get(u, [])]
        return []

    monkeypatch.setattr(sysmap.store, "nodes_of", _nodes_of)
    monkeypatch.setattr(surf.store, "nodes_of", _nodes_of)


# ---------------------------------------------------------------- 1. sysmap.build() concurrency, errors, joined.json


def test_sysmap_build_clamps_workers_to_1_for_local_chat(tmp_path, monkeypatch, fake_nodes_of):
    kb = _FakeKB(tmp_path / "kb", files={})
    lc = local_llm.LocalChat()
    seen_workers = []

    class _RecordingExecutor:
        def __init__(self, max_workers=None):
            seen_workers.append(max_workers)

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(sysmap, "ThreadPoolExecutor", _RecordingExecutor)
    _run(sysmap.build(kb, lc, workers=8, log=lambda *a: None))
    assert seen_workers == [1]


def test_sysmap_build_resilience_on_transient_errors_and_source_unavailable(tmp_path, monkeypatch, fake_nodes_of):
    import openai

    Files = {
        "file:///doc_ok.md": {"name": "file:///doc_ok.md", "title": "OK Doc", "sha256": "s1", "size": 100},
        "file:///doc_src_err.md": {"name": "file:///doc_src_err.md", "title": "Src Err", "sha256": "s2", "size": 100},
        "file:///doc_src_one.md": {"name": "file:///doc_src_one.md", "title": "Src One", "sha256": "s2b", "size": 100},
        "file:///doc_net_err.md": {"name": "file:///doc_net_err.md", "title": "Net Err", "sha256": "s3", "size": 100},
        "file:///doc_io_err.md": {"name": "file:///doc_io_err.md", "title": "IO Err", "sha256": "s4", "size": 100},
    }
    kb = _FakeKB(tmp_path / "kb", files=Files)

    from docmem import documents

    async def fake_document(g, uri):
        if uri == "file:///doc_src_err.md":
            raise sources.SourceUnavailable("bridge down")
        return {
            "title": uri,
            "uri": uri,
            "passages": [
                {
                    "path": "Section",
                    "line": 1,
                    "status": "ok",
                    "text": "The Pump P1 runs at 24 V and 5 A continuously without overheating.",
                }
            ],
        }

    monkeypatch.setattr(documents, "document", fake_document)

    stages = []

    class _FlakyChat:
        def __init__(self):
            self.usage = {"calls": 0}

        def complete(self, system, user, max_tokens=None, reasoning_effort=None):
            self.usage["calls"] += 1
            if system == sysmap.EXTRACT:
                doc_hdr = next((ln for ln in user.splitlines() if ln.startswith("Document: ")), "")
                if "doc_src_one" in doc_hdr:
                    raise sources.SourceUnavailable("source gone during extract")
                if "doc_net_err" in doc_hdr:
                    raise openai.APIConnectionError(request=SimpleNamespace(headers={}))
                if "doc_io_err" in doc_hdr:
                    raise OSError("socket reset")
                return json.dumps(
                    {
                        "role": "pump spec",
                        "components": [{"name": "Pump P1", "kind": "part", "line": 1}],
                        "facts": [{"about": "Pump P1", "attribute": "voltage", "value": "24 V", "line": 1}],
                    }
                )
            if system == sysmap.JOIN:
                stages.append("join")
                return json.dumps({"variants": [], "components": []})
            if system == sysmap.OVERVIEW:
                stages.append("overview")
                return json.dumps({"system": "Pump system", "main": ["Pump P1"], "key_documents": [], "not_covered": []})
            stages.append("conflicts")
            return json.dumps({"conflicts": []})

    logs = []
    st = _run(sysmap.build(kb, _FlakyChat(), workers=2, log=logs.append))
    assert st["read"] == 1
    assert st["failed"] == 4
    assert stages[:2] == ["join", "overview"]
    assert (sysmap._dir(kb.root) / "joined.json").exists()
    assert any("bridge down" in ln for ln in logs)
    assert any("source gone during extract" in ln for ln in logs)

    # AuthenticationError is NOT swallowed as a transient error
    class _AuthFailChat:
        usage = {"calls": 0}

        def complete(self, *a, **k):
            err = openai.AuthenticationError.__new__(openai.AuthenticationError)
            Exception.__init__(err, "invalid api key")
            raise err

    kb_auth = _FakeKB(tmp_path / "kb_auth", files={"file:///doc_ok.md": Files["file:///doc_ok.md"]})
    with pytest.raises(openai.AuthenticationError):
        _run(sysmap.build(kb_auth, _AuthFailChat(), workers=1, log=lambda *a: None))


def test_sysmap_build_rebuilds_joined_when_doc_json_is_newer(tmp_path, monkeypatch, fake_nodes_of):
    db = tmp_path / "kb"
    uri = "file:///a.md"
    kb = _FakeKB(db, files={uri: {"name": uri, "title": "A", "sha256": "s1", "size": 50}})
    doc_path = sysmap._doc_file(db, uri)
    rec = {
        "uri": uri,
        "label": "a.md",
        "sha256": "s1",
        "version": sysmap.VERSION,
        "role": "spec",
        "authority_for": [],
        "variants": [],
        "components": [{"name": "Valve", "kind": "part", "parent": "", "variants": [], "line": 1, "count": None}],
        "facts": [{"about": "Valve", "attribute": "pressure", "value": "10 bar", "variants": [], "line": 1}],
        "interfaces": [],
        "open": [],
        "rejected": 0,
    }
    sysmap._write(doc_path, rec)
    joined_path = sysmap._dir(db) / "joined.json"
    sysmap._write(joined_path, {"variants": [], "components": [], "system": "old", "main": [], "key_documents": [], "not_covered": [], "conflicts": []})

    # Make doc_path newer than joined_path while sha256/version are unchanged
    old_ns = joined_path.stat().st_mtime_ns
    os.utime(joined_path, ns=(old_ns - 5_000_000_000, old_ns - 5_000_000_000))
    os.utime(doc_path, ns=(old_ns, old_ns))

    calls = []

    class _JoinChat:
        usage = {"calls": 0}

        def complete(self, system, user, *a, **k):
            self.usage["calls"] += 1
            calls.append(system[:10])
            if system == sysmap.JOIN:
                return json.dumps({"variants": [], "components": []})
            if system == sysmap.OVERVIEW:
                return json.dumps({"system": "rebuilt", "main": ["Valve"], "key_documents": [], "not_covered": []})
            return json.dumps({"conflicts": []})

    st = _run(sysmap.build(kb, _JoinChat(), workers=1, log=lambda *a: None))
    assert st["unchanged"] == 1 and st["read"] == 0
    assert calls  # joined.json was rebuilt even with 0 reads/removals
    assert sysmap._read(joined_path, {})["system"] == "rebuilt"

    # Subsequent build with older docs/*.json does NOT rebuild joined.json
    calls.clear()
    st2 = _run(sysmap.build(kb, _JoinChat(), workers=1, log=lambda *a: None))
    assert st2["unchanged"] == 1 and not calls


# ---------------------------------------------------------------- 2. librarian.py provider parity & error handling


def test_claude_init_passes_ca_bundle_and_wraps_auth_errors(tmp_path, monkeypatch):
    import anthropic

    pem = tmp_path / "corp-ca.pem"
    pem.write_text("dummy", encoding="utf-8")
    monkeypatch.setenv("DOCMEM_CA_BUNDLE", str(pem))
    monkeypatch.setattr("docmem.llm.ca_context", lambda: "CUSTOM_TLS_CTX")

    captured = {}

    class _DummyClient:
        pass

    def fake_default_httpx_client(**kw):
        captured["httpx_kw"] = kw
        return "CUSTOM_HTTP_CLIENT"

    def fake_anthropic(**kw):
        captured["anthropic_kw"] = kw
        return _DummyClient()

    monkeypatch.setattr(anthropic, "DefaultHttpxClient", fake_default_httpx_client)
    monkeypatch.setattr(anthropic, "Anthropic", fake_anthropic)
    monkeypatch.setattr("cognee_egress.check_url", lambda *a, **kw: None)

    c = librarian.Claude("claude-haiku-5-5")
    assert captured["httpx_kw"] == {"verify": "CUSTOM_TLS_CTX"}
    assert captured["anthropic_kw"]["http_client"] == "CUSTOM_HTTP_CLIENT"
    assert isinstance(c.client, _DummyClient)

    def raise_auth(**kw):
        err = anthropic.AuthenticationError.__new__(anthropic.AuthenticationError)
        Exception.__init__(err, "bad api key")
        err.message = "bad api key"
        raise err

    monkeypatch.setattr(anthropic, "Anthropic", raise_auth)
    with pytest.raises(SystemExit, match="refused the key"):
        librarian.Claude("claude-haiku-5-5")

    def raise_creds(**kw):
        raise anthropic.CredentialsError("no credentials")

    monkeypatch.setattr(anthropic, "Anthropic", raise_creds)
    with pytest.raises(SystemExit, match="refused the key"):
        librarian.Claude("claude-haiku-5-5")


def test_library_run_catches_source_unavailable(tmp_path, monkeypatch):
    kb = _FakeKB(tmp_path / "kb")
    lib = librarian.Library(kb, "s")

    async def fail_read(*a, **kw):
        raise sources.SourceUnavailable("SharePoint bridge unavailable")

    monkeypatch.setattr(surf, "read_target", fail_read)
    text, is_error = _run(lib.run("read", {"targets": ["H1"]}))
    assert is_error is True
    assert "read failed:" in text and "SharePoint bridge unavailable" in text


def test_text_turn_handles_value_error_inline_answer_empty_calls_and_explicit_empty_args(tmp_path):
    class _ScriptedChat:
        def __init__(self, replies):
            self.replies = list(replies)

        def complete(self, *a, **k):
            item = self.replies.pop(0)
            if isinstance(item, Exception):
                raise item
            return item

    # 1. ValueError from complete() triggers unreadable so spoiled retry works
    t = librarian.Text(_ScriptedChat([ValueError("empty answer")]))
    text, calls, why = t.turn()
    assert (text, calls) == ("", []) and why.startswith("unreadable:")

    # 2. ANSWER: inside JSON notes (even multiline at line start) must NOT prevent tool_use parsing
    json_with_answer_in_notes = (
        '{\n'
        '  "notes": "Still gathering.\\nANSWER: not ready yet",\n'
        '  "calls": [{"tool": "read", "args": {}, "ignored_extra": 1}]\n'
        '}'
    )
    t = librarian.Text(_ScriptedChat([json_with_answer_in_notes]))
    text, calls, why = t.turn()
    assert why == "tool_use" and text == ""
    assert calls[0][1] == "read" and calls[0][2] == {}  # explicit empty "args": {} respected

    # 3. calls == [] handled cleanly as unreadable instead of empty tool_use
    t = librarian.Text(_ScriptedChat(['{"notes": "done", "calls": []}']))
    text, calls, why = t.turn()
    assert (text, calls) == ("", []) and "empty calls" in why

    # 4. ANSWER: at line start before any '{' wins even if the answer quotes JSON with "calls"
    t = librarian.Text(_ScriptedChat(['ANSWER: The schema uses {"calls": []}.']))
    text, calls, why = t.turn()
    assert why == "end_turn" and calls == [] and text == 'The schema uses {"calls": []}.'


# ---------------------------------------------------------------- 3. gather.py fixes


def test_picker_uses_parse_json_first_ignoring_prose_brackets():
    class _Reply:
        def __init__(self, r):
            self.r = r

        def complete(self, *a, **k):
            return self.r

    # [1] in prose must NOT be parsed as the pick or searches array
    p = gather.Picker(_Reply('Based on [1] and [2], {"pick": [3]}'), "q")
    assert p.pick("t", ["a", "b", "c"], "Pick.") == [2]

    p2 = gather.Picker(_Reply('See note [1]: {"searches": ["pump pressure", "valve spec"]}'), "q")
    assert p2.searches() == ["pump pressure", "valve spec"]

    # Truncated JSON fallback still works even if [1] appeared in prose first
    p3 = gather.Picker(_Reply('See [1]: {"pick": [2, 3, '), "q")
    assert p3.pick("t", ["a", "b", "c"], "Pick.") == [1, 2]

    # Prose-only bracket without JSON fails cleanly
    p4 = gather.Picker(_Reply("Based on [1], nothing matches."), "q")
    assert p4.pick("t", ["a", "b"], "Pick.") == [] and p4.failed == 1


def test_gather_named_word_boundaries_and_card_conflicts(tmp_path):
    cs = {
        "cam": {"facts": [{"id": "F1"}], "names": []},
        "Camera": {"facts": [{"id": "F2"}], "names": []},
    }
    assert gather._named(cs, ["cam", "Camera"], "What is the camera resolution?", set()) == ["Camera"]
    assert gather._named(cs, ["cam", "Camera"], "What is the cam angle?", set()) == ["cam"]

    # Reader-added --conflict in ## Sources that disagree is classified as conflict
    db = tmp_path / "kb"
    (sysmap._dir(db)).mkdir(parents=True, exist_ok=True)
    rec = {
        "uri": "file:///a.md",
        "label": "a.md",
        "sha256": "s1",
        "version": sysmap.VERSION,
        "role": "spec",
        "authority_for": [],
        "variants": [],
        "components": [{"name": "Pump", "kind": "part", "parent": "", "variants": [], "line": 1, "count": None}],
        "facts": [{"about": "Pump", "attribute": "flow", "value": "10 L/min", "variants": [], "line": 1}],
        "interfaces": [],
        "open": [],
        "rejected": 0,
    }
    sysmap._write(sysmap._doc_file(db, rec["uri"]), rec)
    add_conflict = {
        "id": "A1234567890",
        "kind": "conflict",
        "about": "Pump",
        "text": "Flow 10 vs 12 L/min",
        "variants": [],
        "sources": [{"label": "a.md", "at": "a.md:1"}, {"label": "b.md", "at": "b.md:2"}],
        "target": "",
        "searched": [],
        "ts": "2026-01-01T00:00:00+00:00",
    }
    (sysmap._dir(db) / "added.jsonl").write_text(json.dumps(add_conflict) + "\n", encoding="utf-8")

    items = gather._card(db, "Pump")
    facts = [x for x in items if not x.get("conflict")]
    conflicts = [x for x in items if x.get("conflict")]
    assert len(facts) == 1 and "10 L/min" in facts[0]["text"]
    assert len(conflicts) == 1
    assert conflicts[0]["text"] == "Pump: Flow 10 vs 12 L/min"
    assert conflicts[0]["source"] == "a.md:1, b.md:2"


def test_gather_keeps_opened_doc_hits_beyond_limit_compares_full_tables_and_uncapped_short_tables(tmp_path, monkeypatch, fake_nodes_of):
    from docmem import documents

    db = tmp_path / "kb"
    uri_a = "file:///table_a.csv"
    uri_b = "file:///table_b.csv"
    uri_s = "file:///short.csv"
    kb = _FakeKB(
        db,
        files={
            uri_a: {"name": uri_a, "title": "table_a.csv", "sha256": "a", "size": 1000},
            uri_b: {"name": uri_b, "title": "table_b.csv", "sha256": "b", "size": 1000},
            uri_s: {"name": uri_s, "title": "short.csv", "sha256": "c", "size": 500},
        },
    )
    for uri, label, rows in (
        (uri_a, "table_a.csv", 260),
        (uri_b, "table_b.csv", 260),
        (uri_s, "short.csv", 35),
    ):
        rec = {
            "uri": uri,
            "label": label,
            "sha256": "x",
            "version": sysmap.VERSION,
            "role": "parts table",
            "authority_for": ["parts"],
            "variants": [],
            "components": [],
            "facts": [],
            "interfaces": [],
            "open": [],
            "rejected": 0,
        }
        sysmap._write(sysmap._doc_file(db, uri), rec)
    sysmap._write(
        sysmap._dir(db) / "joined.json",
        {
            "variants": [],
            "components": [],
            "main": [],
            "key_documents": [
                {"document": "table_a.csv", "for": "table A"},
                {"document": "table_b.csv", "for": "table B"},
                {"document": "short.csv", "for": "short list"},
            ],
            "not_covered": [],
            "conflicts": [],
        },
    )

    async def fake_doc(g, uri):
        if uri == uri_a:
            txt = "\n".join(f"Row {i}: name=item{i}; val={i}" for i in range(1, 261))
            return {"title": "a", "uri": uri, "passages": [{"path": "Rows of table_a", "line": 1, "status": "ok", "text": txt}]}
        if uri == uri_b:
            txt = "\n".join(f"Row {i}: name=item{i}; val={999 if i == 255 else i}" for i in range(1, 261))
            return {"title": "b", "uri": uri, "passages": [{"path": "Rows of table_b", "line": 1, "status": "ok", "text": txt}]}
        txt = "\n".join(f"Row {i}: name=short{i}; val={i}" for i in range(1, 36))
        return {"title": "s", "uri": uri, "passages": [{"path": "Rows of short", "line": 1, "status": "ok", "text": txt}]}

    monkeypatch.setattr(documents, "document", fake_doc)

    async def fake_find(kb_arg, q, **kw):
        return {
            "hits": [
                {"uri": uri_a, "doc": "table_a.csv", "path": "Rows of table_a", "line": 255},
            ]
        }

    monkeypatch.setattr(surf, "find", fake_find)

    class _PickRelevantChat:
        def complete(self, system, user, *a, **k):
            if '"searches"' in user:
                return '{"searches": ["item255"]}'
            if "authority for something" in user:
                return '{"pick": [1, 2, 3]}'
            if "components" in user:
                return '{"pick": []}'
            listing = user.split("\n\nRequest:")[0].splitlines()[1:]
            return json.dumps({
                "pick": [
                    int(x.split(".")[0])
                    for x in listing
                    if "short" in x.lower() or "item255" in x.lower()
                ]
            })

    res = _run(gather.gather(kb, _PickRelevantChat(), "Compare table A and table B, get item255 and list all short items"))
    # 1. Compare saw row 255 (> DOCUMENT_LINES=240)!
    assert any("item255: val 255 / 999" in x["text"] for x in res["compared"])
    # 2. All 35 rows of short.csv were kept (not capped at most=25)!
    short_facts = [x for x in res["facts"] if x["source"].startswith("short.csv:")]
    assert len(short_facts) == 35
    # 3. Line 255 from opened table_a.csv (> DOCUMENT_LINES) was not discarded!
    assert any(x["source"] == "table_a.csv:255" for x in res["facts"])


# ---------------------------------------------------------------- 4. surf.py caching & librarian.unread()


def test_read_target_reuses_read_cache_while_read_main_and_library_begin_query(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(sources, "begin_query", lambda: calls.append("begin_query"))

    db = tmp_path / "kb"
    p = tmp_path / "doc.md"
    p.write_text("# Doc\n\n## One\n\nAlpha 10.\n\n## Two\n\nBeta 20.\n", encoding="utf-8")
    raw = p.read_bytes()
    uri = p.resolve().as_uri()
    kb = _FakeKB(
        db,
        files={uri: {"id": "f1", "name": uri, "title": "Doc", "sha256": hashlib.sha256(raw).hexdigest()}},
        passages={
            uri: [
                {"id": "p1", "uri": uri, "name": uri, "path": "Doc › One", "offset": 0, "length": len(raw), "line": 1, "section_offset": 0, "section_length": len(raw)},
                {"id": "p2", "uri": uri, "name": uri, "path": "Doc › Two", "offset": 0, "length": len(raw), "line": 7, "section_offset": 0, "section_length": len(raw)},
            ]
        },
    )
    with surf._session_lock(db, "s"):
        sess = surf.load_session(db, "s")
        surf._alloc_handle(sess, kb.passages[uri][0])
        surf._alloc_handle(sess, kb.passages[uri][1])
        surf.save_session(db, "s", sess)

    _run(surf.read_target(kb, "H1", session="s", no_learn=True))
    _run(surf.read_target(kb, "H2", session="s", no_learn=True))
    assert calls == []  # read_target() itself does NOT clear cache

    # Library calls begin_query() once for a session of multi-target reads
    lib = librarian.Library(kb, "s")
    _run(lib.run("read", {"targets": ["H1", "H2"]}))
    _run(lib.run("read", {"targets": ["H1"]}))
    assert calls == ["begin_query"]

    # read_main() calls begin_query() once before reading multiple targets
    calls.clear()
    monkeypatch.setattr(surf.store, "configure", lambda *a, **k: None)
    monkeypatch.setattr(surf.store, "kb_", lambda: kb)
    monkeypatch.setattr(sources, "enable_disk_cache", lambda *a, **k: None)
    surf.read_main(["--db", str(db), "--session", "s", "--no-learn", "H1", "H2"])
    assert calls == ["begin_query"]


def test_librarian_unread_precomputes_number_index_once(monkeypatch):
    orig = sysmap.number_index
    calls = []

    def spy(src):
        calls.append(src)
        return orig(src)

    monkeypatch.setattr(sysmap, "number_index", spy)
    answer = "\n".join(f"- item value 42" for _ in range(25)) + "\n- invented 999"
    bad = librarian.unread(answer, "measured value 42")
    assert len(calls) == 1
    assert len(bad) == 1 and "999" in bad[0]


# ---------------------------------------------------------------- 5. sysmap.py IDs, check_numbers, add, _duplicate, cards


def test_sysmap_fact_ids_are_10_hex_and_include_line_and_variants(tmp_path):
    db = tmp_path / "kb"
    uri = "file:///spec.md"
    rec = {
        "uri": uri,
        "label": "spec.md",
        "sha256": "s",
        "version": sysmap.VERSION,
        "role": "spec",
        "authority_for": [],
        "variants": [],
        "components": [{"name": "Pump", "kind": "part", "parent": "", "variants": [], "line": 1, "count": None}],
        "facts": [
            {"about": "Pump", "attribute": "voltage", "value": "24 V", "variants": ["Rev A"], "line": 5},
            {"about": "Pump", "attribute": "voltage", "value": "24 V", "variants": ["Rev A"], "line": 12},
            {"about": "Pump", "attribute": "voltage", "value": "24 V", "variants": ["Rev B"], "line": 5},
        ],
        "interfaces": [],
        "open": [],
        "rejected": 0,
    }
    sysmap._write(sysmap._doc_file(db, uri), rec)
    cs = sysmap.cards(db)
    fids = [f["id"] for f in cs["Pump"]["facts"]]
    assert len(fids) == 3 and len(set(fids)) == 3
    assert all(len(fid) == 11 and fid.startswith("F") for fid in fids)


@pytest.mark.parametrize(
    "claim,source,bad",
    [
        ("1,200 kg", "1200 kg", None),
        ("1.2 kg", "1,200 kg", "1.2"),
        ("1,200 kg", "1.2 kg", "1,200"),
        ("5,20 Ah", "5.2 Ah", None),
        ("v2", "v20", "v2"),
        ("v2", "rev2", "v2"),
        ("v2", "board v2, 24V", None),
        ("-12 V", "+12 V", "-12"),
        ("-12 V", "12 V", "-12"),
        ("+12 V", "-12 V", "12"),
        ("-12 V", "rail -12 V", None),
        ("4 to 20 mA", "range 4-20 mA", None),
    ],
)
def test_check_numbers_thousands_boundaries_and_signs(claim, source, bad):
    assert sysmap.check_numbers(claim, source) == bad


def test_sysmap_add_normalizes_handles_and_reads_full_target(tmp_path, monkeypatch, fake_nodes_of):
    db = tmp_path / "kb"
    p = tmp_path / "big.md"
    filler = "A" * 15_000
    content = f"# Big Doc\n\n## Details\n\n{filler}\n\nTail sensor value is 9876 Hz.\n"
    p.write_text(content, encoding="utf-8")
    raw = p.read_bytes()
    uri = p.resolve().as_uri()
    sha = hashlib.sha256(raw).hexdigest()

    kb = _FakeKB(
        db,
        files={uri: {"id": "f1", "name": uri, "title": "Big Doc", "sha256": sha}},
        passages={
            uri: [
                {
                    "id": "p1",
                    "uri": uri,
                    "name": uri,
                    "path": "Big Doc › Details",
                    "offset": 0,
                    "length": len(raw),
                    "line": 1,
                    "sha256": sha,
                    "section_offset": 0,
                    "section_length": len(raw),
                    "doc_sha256": sha,
                }
            ]
        },
    )
    from docmem import documents

    monkeypatch.setattr(
        documents,
        "document",
        lambda g, u: asyncio.sleep(0, result={"title": "Big Doc", "uri": u, "passages": [{"path": "Details", "line": 1, "status": "ok", "text": content}]}),
    )

    with surf._session_lock(db, "s"):
        sess = surf.load_session(db, "s")
        surf._alloc_handle(sess, kb.passages[uri][0])
        surf.save_session(db, "s", sess)

    _run(surf.read_target(kb, "H1", session="s", full=True, max_bytes=50_000, no_learn=True))

    # Case-insensitive duplicate handle check for --conflict
    dup_res = _run(sysmap.add(kb, "Two conflicting values 9876", about="Sensor", handles=["h1", "H1"], session="s", kind="conflict"))
    assert "needs 2" in dup_res["error"]

    # Number past 12 KB succeeds via full=True re-verification and gets 10-char A-ID
    ok_res = _run(sysmap.add(kb, "Tail sensor runs at 9876 Hz", about="Sensor", handles=["h1"], session="s"))
    assert ok_res["added"].startswith("A") and len(ok_res["added"]) == 11


def test_duplicate_does_not_false_positive_on_empty_words(tmp_path):
    db = tmp_path / "kb"
    uri = "file:///a.md"
    rec = {
        "uri": uri,
        "label": "a.md",
        "sha256": "s",
        "version": sysmap.VERSION,
        "role": "spec",
        "authority_for": [],
        "variants": [],
        "components": [{"name": "Rail", "kind": "part", "parent": "", "variants": [], "line": 1, "count": None}],
        "facts": [{"about": "Rail", "attribute": "voltage", "value": "12 V", "variants": [], "line": 1}],
        "interfaces": [],
        "open": [],
        "rejected": 0,
    }
    sysmap._write(sysmap._doc_file(db, uri), rec)
    assert sysmap._duplicate(db, "ok 12 V", "Rail", "fact", "") == ""


def test_cards_canonicalizes_parents_and_render_card_filters_wrong_conflicts(tmp_path):
    db = tmp_path / "kb"
    uri = "file:///a.md"
    rec = {
        "uri": uri,
        "label": "a.md",
        "sha256": "s",
        "version": sysmap.VERSION,
        "role": "spec",
        "authority_for": [],
        "variants": [],
        "components": [
            {"name": "Main Manifold", "kind": "assembly", "parent": "", "variants": [], "line": 1, "count": None},
            {"name": "Valve", "kind": "part", "parent": "", "variants": [], "line": 2, "count": None},
        ],
        "facts": [{"about": "Valve", "attribute": "port", "value": "P1", "variants": [], "line": 2}],
        "interfaces": [],
        "open": [],
        "rejected": 0,
    }
    sysmap._write(sysmap._doc_file(db, uri), rec)
    sysmap._write(
        sysmap._dir(db) / "joined.json",
        {
            "variants": [],
            "components": [
                {"name": "Main Manifold", "aliases": ["manifold_alias"], "parent": ""},
                {"name": "Valve", "aliases": [], "parent": "manifold_alias"},
            ],
        },
    )
    cs = sysmap.cards(db)
    assert cs["Valve"]["parent"] == "Main Manifold"
    assert "Has parts: Valve" in sysmap.render_card(db, "Main Manifold")

    # Reader-added conflict targeted by a wrong entry is omitted from render_card
    c_id = "A1122334455"
    w_id = "A9988776655"
    adds = [
        {
            "id": c_id,
            "kind": "conflict",
            "about": "Valve",
            "text": "Bad conflict claim",
            "variants": [],
            "sources": [{"label": "a.md", "at": "a.md:1"}, {"label": "b.md", "at": "b.md:2"}],
            "target": "",
            "searched": [],
            "ts": "2026-01-01T00:00:00+00:00",
        },
        {
            "id": w_id,
            "kind": "wrong",
            "about": "Valve",
            "text": "Not actually a conflict",
            "variants": [],
            "sources": [{"label": "a.md", "at": "a.md:1"}],
            "target": c_id,
            "searched": [],
            "ts": "2026-01-01T00:00:00+00:00",
        },
    ]
    (sysmap._dir(db) / "added.jsonl").write_text("\n".join(json.dumps(x) for x in adds) + "\n", encoding="utf-8")
    card_text = sysmap.render_card(db, "Valve")
    assert "Bad conflict claim" not in card_text
