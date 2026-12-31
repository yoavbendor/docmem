"""From the document to the answer: mined facts keep their evidence, no text is lost, and `docmem query` reads what
`docmem next-fact` saved. The first test runs the real commands' code over a real index; only the model is scripted."""

import hashlib
import json

import pytest

pytest.importorskip("nanolance")

from docmem import facts, index, query, sources, store
from test_pump_kb_pipeline import _run, _save_scope, _scan_lines, pump_kb  # noqa: F401  (pump_kb is a fixture)


def fact(kind, subject, claim, quote=None, **fields):
    return {"kind": kind, "subject": subject, "claim": claim, "evidence_quote": quote or claim, "fields": fields}


class Script:
    """Answers with the facts whose quote is in the text it is shown; ``trouble`` can replace an answer."""

    def __init__(self, *known, trouble=None):
        self.known, self.trouble, self.calls = known, trouble or (lambda n, user: None), 0

    def complete(self, system, user, max_tokens=None):
        self.calls += 1
        out = self.trouble(self.calls, user)
        if isinstance(out, BaseException):
            raise out
        text = " ".join(user.split())
        return out if out is not None else json.dumps({"facts": [f for f in self.known if f["evidence_quote"] in text]})


MOTOR = fact("attribute", "P40 motor", "The P40 motor is rated at 5.5 kW.", name="power", value=5.5, unit="kW")
LINK = fact("connection", "P40 motor", "The P40 motor connects to controller CTL-200.", **{"from": "P40 motor", "to": "CTL-200"})


def drain(kb, scope, chat, **kw):
    out = []
    for _ in range(30):
        res = _run(facts.next_fact(kb, scope, chat, **{"batch": 3, "max_sections_per_call": 50, **kw}))
        out += res["facts"]
        if res["done"]:
            return out, res
    raise AssertionError("never done")


def rows(db, scope, text):
    return query.run_query(query.load_kb(db, scope), text)["rows"]


def test_query_reads_what_next_fact_saved(pump_kb):
    db, kb, corpus = pump_kb
    _save_scope(db, kb, "line", titles=["pump"])
    first = _run(facts.next_fact(kb, "line", Script(MOTOR, LINK), batch=1, max_sections_per_call=50))
    assert len(first["facts"]) == 1

    ask = "attr(Id, p40_motor, power, V, N, U)."
    [row] = rows(db, "line", ask)
    [src] = row["sources"]
    assert src["uri"] == (corpus / "datasheets/P40_Pump.md").as_uri() and src["line"] > 0 and src["doc"]
    assert rows(db, "line", "conn(Id, _, p40_motor, ctl_200, _, _).")  # still queued, and there already
    ids = {r["bindings"]["Id"] for r in rows(db, "line", ask)}
    drain(kb, "line", Script(MOTOR, LINK))
    assert {r["bindings"]["Id"] for r in rows(db, "line", ask)} == ids  # giving a fact out does not rename it

    res = query.verify_result_sources(query.run_query(query.load_kb(db, "line"), ask), kb)
    src = res["rows"][0]["sources"][0]
    assert src["status"] == "ok" and "5.5 kW" in src["excerpt"]
    page = corpus / "datasheets/P40_Pump.md"
    page.write_text(page.read_text(encoding="utf-8").replace("5.5 kW", "7.5 kW"), encoding="utf-8")
    res = query.verify_result_sources(query.run_query(query.load_kb(db, "line"), ask), kb)
    assert res["rows"][0]["sources"][0]["status"] != "ok"


def test_query_says_when_a_scope_has_no_facts(pump_kb):
    db, kb, _ = pump_kb
    with pytest.raises(SystemExit, match="unknown scope"):
        query.load_kb(db, "nope")
    _save_scope(db, kb, "line", titles=["pump"])
    with pytest.raises(SystemExit, match="next-fact"):
        query.load_kb(db, "line")


# ---------------------------------------------------------------- nothing is lost


@pytest.mark.parametrize("trouble", ["unreadable", "no json", "no list"])
def test_text_that_failed_is_mined_later(pump_kb, monkeypatch, trouble):
    db, kb, _ = pump_kb
    _save_scope(db, kb, "line", titles=["pump"])
    whole, _ = drain(kb, "line", Script(MOTOR, LINK))
    facts.facts_path(db, "line").unlink()

    real = sources.read_span
    if trouble == "unreadable":
        monkeypatch.setattr(sources, "read_span", lambda *a, **k: ("", "unavailable"))
    bad = {"unreadable": None, "no json": "Sorry, I cannot.", "no list": '{"error": "busy"}'}[trouble]
    got, res = drain(kb, "line", Script(trouble=lambda n, user: bad))  # `done`, or a caller would ask forever
    assert not got and res["incomplete"] and all(x["section"] and x["why"] for x in res["incomplete"])
    monkeypatch.setattr(sources, "read_span", real)

    got, res = drain(kb, "line", Script(MOTOR, LINK))
    assert [f["claim"] for f in got] == [f["claim"] for f in whole]
    assert res["incomplete"] == [] and json.loads(facts.facts_path(db, "line").read_text())["unavailable"] == []


def test_a_model_that_stops_costs_no_paid_work(pump_kb):
    db, kb, _ = pump_kb
    _save_scope(db, kb, "line", titles=["pump"])
    whole = Script(MOTOR, LINK)
    drain(kb, "line", whole)
    facts.facts_path(db, "line").unlink()

    down = Script(MOTOR, LINK, trouble=lambda n, user: RuntimeError("429 busy") if n == 4 else None)
    try:
        res = _run(facts.next_fact(kb, "line", down, batch=50, max_sections_per_call=50))
    except RuntimeError:
        res = {"facts": []}
    else:
        assert "429 busy" in res["error"] and not res["done"]
    again = Script(MOTOR, LINK)
    got, _ = drain(kb, "line", again)
    assert again.calls + 3 == whole.calls  # the three answers before the error are not asked for again
    assert len(res["facts"] + got) == 2
    state = json.loads(facts.facts_path(db, "line").read_text())
    assert state["llm_calls"] == whole.calls

    first = Script(trouble=lambda n, user: RuntimeError("401"))
    with pytest.raises(RuntimeError, match="401"):
        _run(facts.next_fact(kb, "line", first, reset=True))
    assert first.calls == 1


def test_a_long_section_goes_on_where_it_stopped(pump_kb):
    db, kb, corpus = pump_kb
    says = [f"Tank {c} holds {n} l." for n, c in enumerate("ABCD", 1)]
    (corpus / "Long_Tanks.md").write_text("# Long Tanks\n\n" + "\n\n".join(f"{s} " + "It is made of plain steel. " * 35 for s in says), encoding="utf-8")
    _run(index.run(_scan_lines(corpus), index.parser().parse_args(["--db", str(db), "--no-enrich", "--no-keywords"])))
    _save_scope(db, kb, "tanks", titles=["Long Tanks"])
    known = [fact("attribute", s[:6], s) for s in says]
    whole = Script(*known)
    got, _ = drain(kb, "tanks", whole, batch=9)
    assert len(got) == 4 and whole.calls >= 4

    def start_over():
        facts.facts_path(db, "tanks").unlink()

    # one answer in the middle is no JSON: only its text is asked for again
    start_over()
    first = Script(*known, trouble=lambda n, user: "no" if n == 2 else None)
    got = _run(facts.next_fact(kb, "tanks", first, batch=9))["facts"]
    again = Script(*known)
    late, res = drain(kb, "tanks", again, batch=9)
    assert again.calls == 1 and {f["claim"] for f in got + late} == set(says) and not res["incomplete"]

    # the model stops in the middle: the facts found before are given out, with the error
    start_over()
    res = _run(facts.next_fact(kb, "tanks", Script(*known, trouble=lambda n, user: RuntimeError("503") if n == 3 else None), batch=9))
    assert len(res["facts"]) == 2 and "503" in res["error"] and res["incomplete"] and not res["done"]

    # the program is killed in the middle: what was saved after each window counts
    start_over()
    with pytest.raises(KeyboardInterrupt):
        _run(facts.next_fact(kb, "tanks", Script(*known, trouble=lambda n, user: KeyboardInterrupt() if n == 3 else None), batch=9))
    again = Script(*known)
    got, _ = drain(kb, "tanks", again, batch=9)
    assert len(got) == 4 and again.calls == whole.calls - 2


@pytest.mark.parametrize("text", ['{"emitted": [', "[]", '{"emitted": {}, "queue": [], "sections_done": []}'])
def test_a_damaged_cursor_stops_and_reset_keeps_it(pump_kb, text):
    db, kb, _ = pump_kb
    _save_scope(db, kb, "line", titles=["pump"])
    path = facts.facts_path(db, "line")
    path.write_text(text, encoding="utf-8")
    for call in (lambda: _run(facts.next_fact(kb, "line", Script())), lambda: query.load_kb(db, "line"),
                 lambda: facts.export_kg_json(db, "line", db / "out.json")):
        with pytest.raises(SystemExit, match="--reset"):
            call()
    assert path.read_text(encoding="utf-8") == text
    _run(facts.next_fact(kb, "line", Script(MOTOR), reset=True))
    assert path.with_suffix(".json.bak").read_text(encoding="utf-8") == text


def test_an_older_cursor_opens_the_sections_it_could_not_read(pump_kb):
    db, kb, _ = pump_kb
    _save_scope(db, kb, "line", titles=["pump"])
    drain(kb, "line", Script())
    path = facts.facts_path(db, "line")
    state = json.loads(path.read_text())
    for new in ("cursor", "sections_failed", "rejected_reasons"):
        del state[new]
    state["unavailable"] = [{"uri": "file:///gone", "section_path": "P40 Pump › Motor", "status": "unavailable"}]
    path.write_text(json.dumps(state), encoding="utf-8")
    chat = Script(MOTOR)
    got, _ = drain(kb, "line", chat)
    assert [f["claim"] for f in got] == [MOTOR["claim"]] and chat.calls == 1


# ---------------------------------------------------------------- what a quote supports


def check(item, *texts):
    passages = [{"uri": f"file:///{i}.md", "offset": 0, "length": len(t), "line": i, "sha256": str(i), "text": t} for i, t in enumerate(texts, 1)]
    good, bad = facts._verify_raw_items([item], doc_title="Rig Model 7", section_path="Rig", passages=passages, combined="\n\n".join(texts))
    return good[0]["provenance"] if good else bad[0]["reason"]


PUMP, FAN = "The pump speed is 42 rpm.", "The fan speed is 99 rpm."
TABLE = "| part | speed (rpm) |\n|---|---|\n| pump | 42 |\n| fan | 99 |"


@pytest.mark.parametrize("item, texts, reason", [
    (fact("attribute", "pump", "The pump runs at 99 rpm", PUMP, value=99, unit="rpm"), (PUMP, FAN), "number_not_in_source:99"),
    (fact("attribute", "pump", "The pump runs at 99 rpm", PUMP, value=99, unit="rpm"), (f"{PUMP} {FAN}",), "number_not_in_source:99"),
    (fact("attribute", "pump", "The pump runs at 99 rpm", PUMP), (PUMP, FAN), "number_not_in_source:99"),
    (fact("attribute", "pump", "Its speed is given", "| pump | 42 |", value=99), (TABLE,), "number_not_in_source:99"),
    (fact("attribute", "pump", "Its speed is 42", PUMP, value=42, unit="Hz"), (PUMP,), "unit_not_in_source:Hz"),
    (fact("attribute", "pump", "Its speed is given", "takes 500 ms to", value=0.5, unit="ms"), ("It takes 500 ms to start.",), "unit_not_in_source:ms"),
    (fact("attribute", "pump", "Its speed is 42 rpm", "The pump goes at 42 rpm.", value=42), (PUMP,), "quote_not_found_in_source"),
])
def test_a_value_must_be_where_the_quote_is(item, texts, reason):
    assert check(item, *texts) == reason


@pytest.mark.parametrize("item, texts, line", [
    (fact("attribute", "fan", "The fan runs at 99 rpm", FAN, value=99, unit="rpm"), (PUMP, FAN), 2),
    (fact("attribute", "pump", "The pump runs at 42 rpm", "| pump | 42 |", value=42, unit="rpm"), (TABLE,), 1),
    (fact("attribute", "pump", "It starts in 0.5 s", "takes 500 ms to", value=0.5, unit="s"), ("It takes 500 ms to start.",), 1),
    (fact("attribute", "pump", "It needs 5 V", "supplied with 5V", value=5, unit="V"), ("It is supplied with 5V only.",), 1),
    (fact("attribute", "word", "Each word has a 16th parity bit", "by a sixteenth odd"), ("It is guarded by a sixteenth odd parity bit.",), 1),
    (fact("part", "Model 7", "Model 7 has two pumps", "There are two pumps", name="Model 7", count=2), ("There are two pumps.",), 1),
    (fact("attribute", "pump", "Its head is 32 m", "The pump, which is", value=32, unit="m"),
     ("The rig uses one pump. The pump, which is the largest one that the maker offers,\nhas a head of 32 m.",), 1),
])
def test_good_facts_pass(item, texts, line):
    assert check(item, *texts)["line"] == line


def test_a_quote_over_two_passages_names_both():
    got = check(fact("attribute", "fan", "The fan runs at 99 rpm", "42 rpm. The fan speed is 99 rpm."), "An intro.", PUMP, FAN)
    assert got["line"] == 2 and [p["line"] for p in got["continues_in"]] == [3]


def test_one_claim_of_two_variants_and_two_documents(pump_kb):
    db, kb, corpus = pump_kb
    _save_scope(db, kb, "line", titles=["pump"])

    class Same(Script):
        def complete(self, system, user, max_tokens=None):
            self.calls += 1
            body = user.split("--- VERIFIED TEXT ---", 1)[1].split("--- END ---", 1)[0]
            quote = next((s.strip() for s in body.splitlines() if len(s.strip()) > 20), None)
            return json.dumps({"facts": [fact("attribute", "pump", "It has a pump.", quote)] if quote else []})

    plain, _ = drain(kb, "line", Same())
    assert len(plain) == 1 and plain[0]["also_in"]  # one claim, with every document that says it
    assert len({s["uri"] for s in facts.saved_facts(db, "line")}) == 1 + len(plain[0]["also_in"])

    tagged = _run(facts.next_fact(kb, "line", Same(), reset=True, batch=99, max_sections_per_call=50, variants=["P40", "P60"]))
    assert {"P40", "P60"} <= {f["scope_tag"] for f in tagged["facts"]}

    # found without the variants, given out with them: still a fact of each
    _run(facts.next_fact(kb, "line", Same(), batch=1, max_sections_per_call=50, reset=True, kind="part"))
    late = _run(facts.next_fact(kb, "line", Same(), batch=99, max_sections_per_call=50, variants=["P40", "P60"]))
    assert {"P40", "P60"} <= {f["scope_tag"] for f in late["facts"]}


# ---------------------------------------------------------------- the query side


def scoped(*items):
    return [{**f, "id": f"S{i}", "uri": f"file:///{i}.md", "line": i} for i, f in enumerate(items, 1)]


def link(a, b):
    return fact("connection", a, f"{a} to {b}", **{"from": a, "to": b})


@pytest.mark.parametrize("nobody", ["not stated", "Unknown", "TBD", "N/A", "(not specified)", "?"])
def test_a_placeholder_joins_nothing(nobody):
    links = scoped(link("radar", nobody), link(nobody, "MCU"), link("MCU", "controller"), link("Unknown sensor", "MCU"))
    fb = query.compile_facts([], {}, [], links)
    assert query.trace_paths(fb, "radar", "controller")["paths"] == []
    assert query.trace_paths(fb, "unknown sensor", "controller")["paths"]  # a name, though it has the word
    assert not query.run_query(fb, "connected_trans(radar, X).")["rows"]
    assert len(fb.rows("conn")) == 4  # the statements are kept, with an open end

    rec = {"uri": "file:///m.md", "label": "m", "interfaces": [{"name": "", "from": a, "to": b, "medium": "can", "line": n}
                                                               for n, (a, b) in enumerate([("radar", nobody), (nobody, "MCU")], 1)]}
    assert query.trace_paths(query.compile_facts([rec]), "radar")["paths"] == []


def test_counts_are_kept_as_stated():
    parts = [("fan", 0), ("pump", "2"), ("valve", "four"), ("hose", "2 to 4"), ("tank", None)]
    fb = query.compile_facts([], {}, [], scoped(*(fact("part", n, f"{n}s", parent="rig", count=c) for n, c in parts)))
    assert {r[1]: r[4] for r in fb.rows("part")} == {"fan": 0, "pump": 2, "valve": 4, "hose": 1, "tank": 1}
    assert {r[2] for r in fb.rows("qual") if r[1] == "count_as_written"} == {"2 to 4"}
    assert {n["part"]: n["count"] for n in query.trace_tree(fb, "rig")["nodes"]}["fan"] == 0


def test_a_mined_count_repeats_the_map_and_does_not_add_to_it():
    rec = {"uri": "file:///1.md", "label": "one", "components": [{"name": "pump", "kind": "part", "parent": "rig", "count": 2, "line": 1}]}
    twice = [{**f, "uri": "file:///1.md"} for f in scoped(*[fact("part", "pump", c, parent="rig", count=2) for c in ("a", "b")])]
    assert query.trace_tree(query.compile_facts([rec], {}, [], twice), "rig")["nodes"][0]["count"] == 2


@pytest.fixture
def two_pages(tmp_path):
    pages = {n: tmp_path / f"{n}.md" for n in ("a", "b")}
    recs = []
    for n, (frm, to, mass) in {"a": ("radar", "MCU", "1 kg"), "b": ("MCU", "controller", "2 kg")}.items():
        pages[n].write_text(f"{frm} to {to}\n", encoding="utf-8")
        recs.append({"uri": pages[n].as_uri(), "label": n, "sha256": hashlib.sha256(pages[n].read_bytes()).hexdigest(),
                     "variants": [f"V{n}"], "components": [{"name": to, "kind": "part", "parent": "car", "line": 1}],
                     "facts": [{"about": to, "attribute": "mass", "value": mass, "line": 1}]})
    recs[0]["variants"] = recs[1]["variants"] = []
    for rec, (frm, to) in zip(recs, [("radar", "MCU"), ("MCU", "controller")]):
        rec["interfaces"] = [{"name": "", "from": frm, "to": to, "medium": "can", "line": 1}]
    return query.compile_facts(recs), pages


def test_verify_covers_every_report(two_pages):
    fb, pages = two_pages
    reports = {"path": lambda: query.trace_paths(fb, "radar", "controller"), "tree": lambda: query.trace_tree(fb, "car"),
               "sum": lambda: query.compute_rollup(fb, "car", "mass")}
    for make in reports.values():
        seen = query.verify_report(fb, make())
        assert seen["checked"] == seen["ok"] >= 2 and seen["not_ok"] == []
    pages["b"].write_text("something else\n", encoding="utf-8")
    for make in reports.values():
        report = make()
        assert {x["status"] for x in query.verify_report(fb, report)["not_ok"]} == {"changed"}
    report = reports["path"]()
    query.verify_report(fb, report)
    [path] = report["paths"]
    assert path["source_status"] == "changed" and [h["source_status"] for h in path["hops"]] == ["ok", "changed"]


def test_verify_covers_the_difference_of_two_variants(tmp_path):
    recs = []
    for n, v in enumerate(("A", "B")):
        p = tmp_path / f"{v}.md"
        p.write_text(v, encoding="utf-8")
        recs.append({"uri": p.as_uri(), "label": v, "sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "variants": [v],
                     "components": [{"name": x, "kind": "part", "parent": "car", "count": 1 + n, "line": 1} for x in ("pump", f"only {v}")],
                     "facts": [{"about": "pump", "attribute": "mass", "value": f"{n + 1} kg", "line": 1}]})
    fb = query.compile_facts(recs)
    (tmp_path / "B.md").unlink()
    d = query.diff_variants(fb, "A", "B")
    query.verify_report(fb, d)
    assert d["attribute_diffs"][0]["source_status"] == d["count_diffs"][0]["source_status"] == d["only_in_b"][0]["source_status"] == "missing"
    assert d["only_in_a"][0]["source_status"] == "ok"


def test_verify_on_the_command_line(two_pages, monkeypatch, capsys, tmp_path):
    fb, pages = two_pages
    pages["b"].write_text("something else\n", encoding="utf-8")
    monkeypatch.setattr(query, "load_kb", lambda db, scope=None: fb)
    monkeypatch.setattr(store, "configure", lambda *a, **k: None)
    monkeypatch.setattr(store, "kb_", lambda: None)
    monkeypatch.setattr(sources, "enable_disk_cache", lambda *a: None)
    for args, told in ((["--paths", "radar", "--to", "controller"], "1 of 2"), (["--tree", "car"], "1 of 2"),
                       (["--rollup", "mass", "--under", "car"], "2 of 4")):  # the values and the counts
        query.main(["--db", str(tmp_path), *args, "--verify"])
        assert f"{told} unchanged" in capsys.readouterr().out
        query.main(["--db", str(tmp_path), *args, "--verify", "--json"])
        assert json.loads(capsys.readouterr().out)["verified"]["not_ok"][0]["status"] == "changed"
    for args in (["--schema"], ["--facts"]):
        with pytest.raises(SystemExit):
            query.main(["--db", str(tmp_path), *args, "--verify"])
        assert "--verify" in capsys.readouterr().err
