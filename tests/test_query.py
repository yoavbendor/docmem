"""Unit, regression, and edge-case tests for docmem.query, presets, and librarian/gather integration."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pytest

from docmem import query as q


def _sample_corpus(tmp_path: Path | None = None):
    """Build a realistic multi-document, multi-variant engineering map in memory."""
    sha_a = sha_m = ""
    if tmp_path is not None:
        parts_a = tmp_path / "rig_a_parts.csv"
        raw_a = (
            "component,attr,val\n"
            "Feed System,type,subsystem\n"
            "Inlet pump,rated_voltage,24 V\n"
            "Inlet pump,mass,3.1 kg\n"
            "Motor,parent,Inlet pump\n"
        )
        parts_a.write_text(raw_a, encoding="utf-8")
        sha_a = hashlib.sha256(raw_a.encode("utf-8")).hexdigest()

        manual = tmp_path / "manual.md"
        raw_m = (
            "# Manual\n"
            "Pump_1 mass is 3.4 kg.\n"
            "Relief valve opens at 8 bar.\n"
            "PDU connects to Pump Controller over 24V.\n"
            "Pump Controller connects to Inlet pump over CAN.\n"
        )
        manual.write_text(raw_m, encoding="utf-8")
        sha_m = hashlib.sha256(raw_m.encode("utf-8")).hexdigest()
        uri_a = parts_a.as_uri()
        uri_m = manual.as_uri()
    else:
        uri_a = "file:///rig_a_parts.csv"
        uri_m = "file:///manual.md"

    records = [
        {
            "uri": uri_a,
            "label": "rig_a_parts.csv",
            "sha256": sha_a,
            "role": "parts list",
            "authority_for": ["parts", "mass"],
            "variants": ["rig_a"],
            "components": [
                {"name": "Feed System", "kind": "subsystem", "parent": "", "variants": ["rig_a", "rig_b"], "line": 2, "count": 1},
                {"name": "Inlet pump", "kind": "component", "parent": "Feed System", "variants": ["rig_a"], "line": 3, "count": 1},
                {"name": "Inlet pump", "kind": "component", "parent": "Feed System", "variants": ["rig_b"], "line": 3, "count": 2},
                {"name": "Motor", "kind": "part", "parent": "Inlet pump", "variants": ["rig_a", "rig_b"], "line": 5, "count": 1},
                {"name": "Spare sensor", "kind": "part", "parent": "Feed System", "variants": ["rig_b"], "line": 5, "count": 2},
            ],
            "facts": [
                {"about": "Inlet pump", "attribute": "rated flow", "value": "40 l/min", "variants": [], "line": 3},
                {"about": "Inlet pump", "attribute": "rated voltage", "value": "24 V", "variants": ["rig_a"], "line": 3},
                {"about": "Inlet pump", "attribute": "rated voltage", "value": "28 V", "variants": ["rig_b"], "line": 3},
                {"about": "Inlet pump", "attribute": "mass", "value": "3.1 kg", "variants": ["rig_a"], "line": 4},
                {"about": "Motor", "attribute": "mass", "value": "1000 g", "variants": [], "line": 5},
                {"about": "Spare sensor", "attribute": "weight", "value": "200 g", "variants": ["rig_b"], "line": 5},
            ],
            "interfaces": [],
        },
        {
            "uri": uri_m,
            "label": "manual.md",
            "sha256": sha_m,
            "role": "manual",
            "authority_for": ["operation"],
            "variants": [],
            "components": [
                {"name": "PDU", "kind": "assembly", "parent": "", "variants": [], "line": 4, "count": 1},
                {"name": "Pump Controller", "kind": "controller", "parent": "Feed System", "variants": [], "line": 4, "count": 1},
            ],
            "facts": [
                # Same component via alias "Pump_1", conflicting mass in rig_a (3.4 kg vs 3.1 kg)
                {"about": "Pump_1", "attribute": "mass_kg", "value": "3.4", "variants": ["rig_a"], "line": 2},
                # Equivalent mass for Motor in different units (1 kg == 1000 g) -> NOT a conflict!
                {"about": "Motor", "attribute": "weight", "value": "1 kg", "variants": [], "line": 2},
                # Equivalent flow (40 l/min == 40 lpm) -> NOT a conflict
                {"about": "Pump_1", "attribute": "rated flow", "value": "40 lpm", "variants": [], "line": 2},
            ],
            "interfaces": [
                {"name": "24v feed", "from": "PDU", "to": "Pump Controller", "medium": "24V", "details": "CAB-1", "line": 4},
                {"name": "pump bus", "from": "Pump Controller", "to": "Pump_1", "medium": "CAN", "details": "0x21", "line": 5},
                {"name": "motor drive", "from": "Pump_1", "to": "Motor", "medium": "24V", "details": "", "line": 5},
            ],
        },
    ]
    joined = {
        "variants": [
            {"name": "Rig A", "aliases": ["rig_a"], "summary": "baseline"},
            {"name": "Rig B", "aliases": ["rig_b"], "summary": "dual pump"},
        ],
        "components": [
            {"name": "Inlet pump", "aliases": ["Pump_1", "P1"], "parent": "Feed System"},
        ],
        "not_covered": ["inrush current"],
        "conflicts": [],
    }
    return records, joined


def test_case_sensitive_si_units_and_temperatures():
    assert q.to_atom("Inlet Pump (Mk 3)") == "inlet_pump_mk_3"
    assert q.to_atom("24V Bus") == "v_24v_bus"

    # Case-sensitive milli vs Mega (1e9x difference!)
    _, _, mw_si, mw_dim = q.parse_quantity("2.5 mW")
    _, _, megaw_si, megaw_dim = q.parse_quantity("2.5 MW")
    assert mw_dim == megaw_dim == "power"
    assert pytest.approx(mw_si) == 2.5e-3
    assert pytest.approx(megaw_si) == 2.5e6
    assert q._values_conflict("2.5 mW", "2.5 MW") is True

    assert pytest.approx(q.parse_quantity("10 MPa")[2]) == 1e7
    assert pytest.approx(q.parse_quantity("10 mPa")[2]) == 1e-2
    assert pytest.approx(q.parse_quantity("50 MHz")[2]) == 5e7
    assert pytest.approx(q.parse_quantity("50 mHz")[2]) == 5e-2
    assert pytest.approx(q.parse_quantity("12 mV")[2]) == 1.2e-2
    assert pytest.approx(q.parse_quantity("12 MV")[2]) == 1.2e7

    # Offset temperatures convert to Kelvin
    _, _, t_c, d_c = q.parse_quantity("25 °C")
    _, _, t_k, d_k = q.parse_quantity("298.15 K")
    _, _, t_f, d_f = q.parse_quantity("77 °F")
    assert d_c == d_k == d_f == "temperature"
    assert pytest.approx(t_c) == 298.15
    assert pytest.approx(t_k) == 298.15
    assert pytest.approx(t_f) == 298.15
    assert q._values_conflict("25 °C", "298.15 K") is False
    assert q._values_conflict("25 °C", "77 °F") is False
    assert q._values_conflict("25 °C", "30 °C") is True


def test_bounds_ranges_tolerances_and_interval_conflicts():
    # Nominal vs ceiling/floor bounds
    assert q._values_conflict("45 W", "max 50 W") is False
    assert q._values_conflict("45 W", "<= 50 W") is False
    assert q._values_conflict("45 W", "no more than 50 W") is False
    assert q._values_conflict("52 W", "max 50 W") is True
    assert q._values_conflict("min 60 W", "max 50 W") is True
    assert q._values_conflict("min 120 L/min", "160 L/min") is False
    assert q._values_conflict("min 120 L/min", "80 L/min") is True

    # Ranges
    spec_rng = q.parse_value_spec("-20 °C to 50 °C")
    assert spec_rng.qualifier == "range" and spec_rng.dim == "temperature"
    assert pytest.approx(spec_rng.low_si) == 253.15 and pytest.approx(spec_rng.high_si) == 323.15
    assert q._values_conflict("-20 °C to 50 °C", "25 °C") is False
    assert q._values_conflict("-20 °C to 50 °C", "60 °C") is True
    assert q._values_conflict("4-20 mA", "12 mA") is False
    assert q._values_conflict("4-20 mA", "25 mA") is True
    assert q._values_conflict("0 to 10 bar", "0 to 16 bar") is True
    assert q._values_conflict("0 to 10 bar", "0 to 1000 kPa") is False

    # Tolerances & approximations
    assert q._values_conflict("24 ± 2 V", "25 V") is False
    assert q._values_conflict("24 ± 2 V", "28 V") is True
    assert q._values_conflict("24 V ± 10%", "26 V") is False
    assert q._values_conflict("24 V ± 10%", "27 V") is True
    assert q._values_conflict("~1.0 kg", "980 g") is False
    assert q._values_conflict("~1.0 kg", "1.5 kg") is True


def test_transitive_hierarchy_and_cycle_safety():
    records, joined = _sample_corpus()
    fb = q.compile_facts(records, joined)

    res = q.run_query(fb, "part_of_trans(X, feed_system).", include_proof=True)
    parts = {r["bindings"]["X"] for r in res["rows"]}
    assert {"inlet_pump", "motor", "pump_controller", "spare_sensor"} <= parts
    motor_row = next(r for r in res["rows"] if r["bindings"]["X"] == "motor")
    assert len(motor_row["fact_ids"]) >= 2
    assert motor_row["proof"][0]["rule"] == "part_of_trans_step"

    cyclic = [{
        "uri": "file:///cycle.md",
        "label": "cycle.md",
        "components": [
            {"name": "Alpha", "kind": "part", "parent": "Beta", "variants": [], "line": 1, "count": 1},
            {"name": "Beta", "kind": "part", "parent": "Alpha", "variants": [], "line": 2, "count": 1},
        ],
        "facts": [],
        "interfaces": [],
    }]
    cfb = q.compile_facts(cyclic)
    cres = q.run_query(cfb, "part_of_trans(alpha, X).")
    assert [r["bindings"]["X"] for r in cres["rows"]] == ["beta"]


def test_connectivity_multihop_and_medium():
    records, joined = _sample_corpus()
    fb = q.compile_facts(records, joined)

    res = q.run_query(fb, "connected_trans(pdu, Target).")
    assert {r["bindings"]["Target"] for r in res["rows"]} == {"pump_controller", "inlet_pump", "motor"}

    can_res = q.run_query(fb, "connected_medium_trans(pump_controller, Dest, can).")
    assert [r["bindings"]["Dest"] for r in can_res["rows"]] == ["inlet_pump"]

    unc = q.run_query(fb, "unconnected_part(P).")
    assert "spare_sensor" in {r["bindings"]["P"] for r in unc["rows"]}


def test_variant_effective_attr_and_unit_aware_conflicts():
    records, joined = _sample_corpus()
    fb = q.compile_facts(records, joined)

    ra = q.run_query(fb, "effective_attr(_, inlet_pump, rated_voltage, V, rig_a).")
    rb = q.run_query(fb, "effective_attr(_, inlet_pump, rated_voltage, V, rig_b).")
    assert [r["bindings"]["V"] for r in ra["rows"]] == ["24 V"]
    assert [r["bindings"]["V"] for r in rb["rows"]] == ["28 V"]

    # Guarded attribute canonicalization merged `mass_kg: 3.4` with `mass: 3.1 kg` and caught the conflict!
    # Meanwhile `Motor` (`mass: 1000 g` vs `weight: 1 kg`) merged to `mass` and did NOT conflict!
    cf = q.run_query(fb, "attr_conflict(Part, Attr, Variant, Id1, Val1, Id2, Val2).", include_proof=True)
    assert cf["count"] == 1
    row = cf["rows"][0]
    assert row["bindings"]["Part"] == "inlet_pump"
    assert row["bindings"]["Attr"] == "mass"
    assert row["bindings"]["Variant"] == "rig_a"
    assert {row["bindings"]["Val1"], row["bindings"]["Val2"]} == {"3.1 kg", "3.4"}

    # Dimension guard refuses bogus merge (e.g. `weight: 5 V` stays `weight` instead of corrupting `mass`)
    assert q.canonicalize_attr("weight", "mass") == "mass"
    assert q.canonicalize_attr("weight", "voltage") == "weight"

    # Marking one conflicting fact reported_wrong clears the conflict
    bad_id = row["bindings"]["Id2"]
    added = [{
        "id": "A1234567890",
        "kind": "wrong",
        "about": "Inlet pump",
        "target": bad_id,
        "text": "manual typo",
        "variants": [],
        "sources": [{"uri": "file:///rig_a_parts.csv", "label": "rig_a_parts.csv", "at": "rig_a_parts.csv:4"}],
    }]
    fb2 = q.compile_facts(records, joined, added=added)
    assert q.run_query(fb2, "attr_conflict(Part, Attr, Variant, Id1, Val1, Id2, Val2).")["count"] == 0


def test_sysmap_series_stemming_and_exact_fact_id_alignment():
    """Numbered series members (Pump 1, Pump 2 -> Pump) must not falsely conflict with each other,
    and F... IDs must match sysmap._fact_id byte-for-byte even when doc variants contain unjoined noise."""
    recs = [{
        "uri": "file:///pumps.md",
        "label": "pumps.md",
        "variants": ["rig_a", "noise_draft_tag"],
        "components": [{"name": "Pump 1", "kind": "pump", "parent": "", "variants": [], "line": 1, "count": 1}],
        "facts": [
            {"about": "Pump 1", "attribute": "address", "value": "0x21", "variants": [], "line": 2},
            {"about": "Pump 2", "attribute": "address", "value": "0x22", "variants": [], "line": 3},
        ],
        "interfaces": [],
    }]
    joined = {
        "variants": [{"name": "Rig A", "aliases": ["rig_a"], "summary": ""}],
        "components": [{"name": "Pump", "aliases": ["Pump 1"], "parent": ""}],
    }
    fb = q.compile_facts(recs, joined)
    # Pump 2 also resolved to card `pump` via series stemming, but distinct `member` qualifiers prevent self-conflict!
    assert q.run_query(fb, "fact(pump, address, A).")["count"] == 2
    assert q.run_query(fb, "attr_conflict(pump, address, _, _, _, _, _).")["count"] == 0

    # Verify F... ID matches sysmap._fact_id formula (where known=True filtered out "noise_draft_tag")
    expected_key = "file:///pumps.md|2|Rig A|Pump 1|address|0x21"
    expected_fid = "F" + hashlib.sha256(expected_key.encode("utf-8")).hexdigest()[:10]
    fids = {r["bindings"]["Id"] for r in q.run_query(fb, "stmt(Id, pump, address, \"0x21\").")["rows"]}
    assert expected_fid in fids


def test_large_aggregation_no_limit_cutoff_and_budget_rollup():
    # 600 parts under mega_sys; even with limit=5, count() must count all 600 (no limit*4=20 inner cutoff!)
    big_rec = [{
        "uri": "file:///big.csv",
        "label": "big.csv",
        "components": [
            {"name": f"Node_{i}", "kind": "part", "parent": "Mega Sys", "variants": [], "line": i + 1, "count": 1}
            for i in range(600)
        ],
        "facts": [],
        "interfaces": [],
    }]
    big_fb = q.compile_facts(big_rec)
    cnt = q.run_query(big_fb, "count(P, part_of_trans(P, mega_sys), N).", limit=5)
    assert cnt["rows"][0]["bindings"]["N"] == 600

    # Budget rollup on sample corpus:
    # Under `inlet_pump`, `motor` has `1000 g` in Doc 1 and `1 kg` in Doc 2 -> deduplicated to 1.0 kg (not 2.0 kg!)
    records, joined = _sample_corpus()
    fb = q.compile_facts(records, joined)
    r_pump = q.compute_rollup(fb, "Inlet pump", "mass", "Rig A")
    assert pytest.approx(r_pump["total_si"]) == 1.0
    assert r_pump["status"] == "complete" and not r_pump["missing_parts"]

    # Under `feed_system` in `rig_b`:
    # - `inlet_pump` x2: inherits motor? No, `inlet_pump` has no rig_b mass of its own, so rollup walks into `motor` (x2 * 1.0 kg = 2.0 kg)!
    # - `spare_sensor` x2 * 0.2 kg = 0.4 kg!
    # - `pump_controller` has no mass -> listed in `missing_parts`, status == "incomplete"!
    r_feed_b = q.compute_rollup(fb, "Feed System", "mass", "Rig B")
    assert pytest.approx(r_feed_b["total_si"]) == 2.4
    assert r_feed_b["status"] == "incomplete"
    assert r_feed_b["missing_parts"] == ["pump_controller"]

    # Also queryable directly via Datalog `budget_rollup` predicate
    br = q.run_query(fb, "budget_rollup(inlet_pump, mass, rig_a, Tot, Dim, Status).")
    assert br["count"] == 1 and pytest.approx(br["rows"][0]["bindings"]["Tot"]) == 1.0


def test_small_model_triples_disjunction_contains_and_self_correcting_hints():
    records, joined = _sample_corpus()
    fb = q.compile_facts(records, joined)

    # 3-arg `fact(S, R, O)` works across hierarchy, connections, canonical attrs, AND raw attr aliases (`weight`)
    r1 = q.run_query(fb, 'fact(P, part_of_trans, feed_system), (fact(P, rated_voltage, V) ; fact(P, weight, V)), contains(V, "g").')
    found = {(r["bindings"]["P"], r["bindings"]["V"]) for r in r1["rows"]}
    assert ("motor", "1000 g") in found and ("spare_sensor", "200 g") in found

    # `<=` accepted as small-model synonym for `=<`
    le = q.run_query(fb, "attr_si(_, P, mass, M, mass), M <= 1.0.")
    assert {r["bindings"]["P"] for r in le["rows"]} == {"motor", "spare_sensor"}

    # Floundering negation (`\+` before binding `P`) gives actionable `fix:` error
    with pytest.raises(q.QueryError, match=r"Unbound variable 'P' inside negation.*fix:"):
        q.run_query(fb, r"\+ connected(P, _, _), part(_, P, _, _, _).")

    # Unknown predicate and wrong arity give actionable `fix:` hints
    with pytest.raises(q.QueryError, match=r"Unknown predicate 'connected_to/2'.*fix:"):
        q.run_query(fb, "connected_to(pdu, X).")
    with pytest.raises(q.QueryError, match=r"Wrong arity for 'attr'.*fact\(Subject, Relation, Object\)"):
        q.run_query(fb, "attr(inlet_pump, mass, V).")

    # 0-result query with raw alias (`pump_1`) or near-miss (`voltage`) emits self-correcting hints!
    miss_alias = q.run_query(fb, "fact(pump_1, mass, V).")
    assert miss_alias["count"] == 0
    assert any("'pump_1' is an alias for 'inlet_pump'" in h for h in miss_alias["hints"])

    miss_attr = q.run_query(fb, "fact(inlet_pump, voltage, V).")
    assert miss_attr["count"] == 0
    assert any("rated_voltage" in h for h in miss_attr["hints"])
    assert "hint:" in q._format_table(miss_attr)


def test_scope_facts_and_sha256_tamper_verification(tmp_path):
    records, joined = _sample_corpus(tmp_path)
    scope_facts = [
        {
            "id": "S001",
            "kind": "requirement",
            "subject": "Inlet pump",
            "scope_tag": "rig_a",
            "claim": "REQ-104: rated flow >= 40 l/min",
            "fields": {"id": "REQ-104", "constraint": "flow >= 40 l/min"},
            "uri": (tmp_path / "rig_a_parts.csv").as_uri(),
            "line": 3,
            "doc_sha256": records[0]["sha256"],
        },
        {
            "id": "S002",
            "kind": "state",
            "subject": "Inlet pump",
            "scope_tag": "common",
            "claim": "transitions to running on start_cmd",
            "fields": {"on_event": "start_cmd", "to_state": "running"},
            "uri": (tmp_path / "manual.md").as_uri(),
            "line": 3,
            "doc_sha256": records[1]["sha256"],
        },
    ]
    fb = q.compile_facts(records, joined, scope_facts=scope_facts)

    r_req = q.verify_result_sources(q.run_query(fb, "req(Id, ReqId, inlet_pump, C)."))
    assert r_req["rows"][0]["sources"][0]["status"] == "ok"

    # Edit file in-place WITHOUT changing line count -> SHA-256 check catches tampering ("changed")!
    csv_path = tmp_path / "rig_a_parts.csv"
    csv_path.write_text(csv_path.read_text(encoding="utf-8").replace("24 V", "99 V"), encoding="utf-8")
    r_tampered = q.verify_result_sources(q.run_query(fb, "req(Id, ReqId, inlet_pump, C)."))
    assert r_tampered["rows"][0]["sources"][0]["status"] == "changed"

    # Delete file -> "missing"
    csv_path.unlink()
    r_missing = q.verify_result_sources(q.run_query(fb, "req(Id, ReqId, inlet_pump, C)."))
    assert r_missing["rows"][0]["sources"][0]["status"] == "missing"


def test_presets_cli_librarian_and_gather_integration(monkeypatch, capsys, tmp_path):
    records, joined = _sample_corpus(tmp_path)
    fb = q.compile_facts(records, joined)
    monkeypatch.setattr(q, "load_kb", lambda db, scope=None: fb)

    # 1. CLI presets: --schema, --tree, --paths, --diff, --rollup, --conflicts
    q.main(["--db", str(tmp_path), "--schema", "--atoms", "pump"])
    s_out = capsys.readouterr().out
    assert "inlet_pump" in s_out and "pump_controller" in s_out

    q.main(["--db", str(tmp_path), "--tree", "Feed System"])
    t_out = capsys.readouterr().out
    assert "inlet_pump" in t_out and "motor" in t_out

    q.main(["--db", str(tmp_path), "--paths", "PDU", "--to", "Motor"])
    p_out = capsys.readouterr().out
    assert "pdu --[v_24v]--> pump_controller --[can]--> inlet_pump --[v_24v]--> motor" in p_out

    q.main(["--db", str(tmp_path), "--diff", "Rig A", "Rig B"])
    d_out = capsys.readouterr().out
    assert "spare_sensor" in d_out
    assert "inlet_pump: rig_a x1 vs rig_b x2" in d_out
    assert "inlet_pump.rated_voltage: rig_a=24 V" in d_out and "rig_b=28 V" in d_out

    q.main(["--db", str(tmp_path), "--rollup", "mass", "--under", "Feed System", "--variant", "Rig B"])
    r_out = capsys.readouterr().out
    assert "2.4" in r_out and "pump_controller" in r_out

    # 2. CLI --formalism subprocess smoke check
    proc = subprocess.run(
        [sys.executable, "-m", "docmem", "query", "--formalism"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "fact(Part, Attr, RawValue)" in proc.stdout
    assert "budget_rollup" in proc.stdout


def test_librarian_and_gather_integration(monkeypatch, tmp_path):
    pytest.importorskip("mwparserfromhell")
    import asyncio

    from docmem import gather, librarian

    records, joined = _sample_corpus(tmp_path)
    fb = q.compile_facts(records, joined)
    monkeypatch.setattr(q, "load_kb", lambda db, scope=None: fb)

    # Librarian tool validation & execution
    assert librarian._problem("query", {}) == "query needs `op`."
    assert librarian._problem("query", {"op": "tree"}) == "query `tree` needs `part`."
    assert librarian._problem("query", {"op": "rollup", "part": "Feed System"}) == "query `rollup` needs `attribute`."
    assert librarian._problem("query", {"op": "diff", "variants": ["Rig A"]}) == "query `diff` needs `variants` with two variant names."
    assert librarian._problem("query", {"op": "datalog"}) == "query `datalog` needs `datalog`."
    assert librarian._problem("query", {"op": "conflicts"}) is None

    class DummyKb:
        root = tmp_path

    lib = librarian.Library(DummyKb(), session="t")
    res_txt, is_err = asyncio.run(lib.run("query", {"op": "diff", "variants": ["Rig A", "Rig B"]}))
    assert not is_err and "24 V" in res_txt and "28 V" in res_txt
    err_txt, is_err2 = asyncio.run(lib.run("query", {"op": "datalog", "datalog": "unknown_pred(X)."}))
    assert is_err2 and "fix:" in err_txt

    # Gather symbolic diff & symbolic offered lines for small models
    g_diff = gather._symbolic_diff(fb, "Rig A", "Rig B")
    assert any("spare_sensor" in x["text"] for x in g_diff)
    assert any("24 V" in x["text"] and "28 V" in x["text"] for x in g_diff)

    g_off = gather._symbolic_offered(fb, ["PDU", "Inlet pump", "Feed System"])
    assert any(x.get("conflict") and "3.1 kg" in x["text"] for x in g_off)
    assert any("pdu --[v_24v]--> pump_controller --[can]--> inlet_pump" in x["text"] for x in g_off)
    assert any("subtree total" in x["text"] for x in g_off)

