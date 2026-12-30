"""Unit and edge-case tests for docmem.query (symbolic Datalog engine, proof trees, unit-aware conflicts)."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

import pytest

from docmem import query as q


def _sample_corpus(tmp_path: Path | None = None):
    """Build a realistic multi-document, multi-variant engineering map in memory."""
    if tmp_path is not None:
        parts_a = tmp_path / "rig_a_parts.csv"
        parts_a.write_text(
            "component,attr,val\n"
            "Feed System,type,subsystem\n"
            "Inlet pump,rated_voltage,24 V\n"
            "Inlet pump,mass,3.1 kg\n"
            "Motor,parent,Inlet pump\n",
            encoding="utf-8",
        )
        manual = tmp_path / "manual.md"
        manual.write_text(
            "# Manual\n"
            "Pump_1 mass is 3.4 kg.\n"
            "Relief valve opens at 8 bar.\n"
            "PDU connects to Pump Controller over 24V.\n"
            "Pump Controller connects to Inlet pump over CAN.\n",
            encoding="utf-8",
        )
        uri_a = parts_a.as_uri()
        uri_m = manual.as_uri()
    else:
        uri_a = "file:///rig_a_parts.csv"
        uri_m = "file:///manual.md"

    records = [
        {
            "uri": uri_a,
            "label": "rig_a_parts.csv",
            "role": "parts list",
            "authority_for": ["parts", "mass"],
            "variants": ["rig_a"],
            "components": [
                {"name": "Feed System", "kind": "subsystem", "parent": "", "variants": ["rig_a", "rig_b"], "line": 2, "count": 1},
                {"name": "Inlet pump", "kind": "component", "parent": "Feed System", "variants": ["rig_a"], "line": 3, "count": 1},
                {"name": "Inlet pump", "kind": "component", "parent": "Feed System", "variants": ["rig_b"], "line": 3, "count": 2},
                {"name": "Motor", "kind": "part", "parent": "Inlet pump", "variants": [], "line": 5, "count": 1},
                {"name": "Spare sensor", "kind": "part", "parent": "Feed System", "variants": ["rig_b"], "line": 5, "count": 1},
            ],
            "facts": [
                {"about": "Inlet pump", "attribute": "rated flow", "value": "40 l/min", "variants": [], "line": 3},
                {"about": "Inlet pump", "attribute": "rated voltage", "value": "24 V", "variants": ["rig_a"], "line": 3},
                {"about": "Inlet pump", "attribute": "rated voltage", "value": "28 V", "variants": ["rig_b"], "line": 3},
                {"about": "Inlet pump", "attribute": "mass", "value": "3.1 kg", "variants": ["rig_a"], "line": 4},
                {"about": "Motor", "attribute": "mass", "value": "1000 g", "variants": [], "line": 5},
            ],
            "interfaces": [],
        },
        {
            "uri": uri_m,
            "label": "manual.md",
            "role": "manual",
            "authority_for": ["operation"],
            "variants": [],
            "components": [
                {"name": "PDU", "kind": "assembly", "parent": "", "variants": [], "line": 4, "count": 1},
                {"name": "Pump Controller", "kind": "controller", "parent": "Feed System", "variants": [], "line": 4, "count": 1},
            ],
            "facts": [
                # Same component via alias "Pump_1", conflicting mass in rig_a (3.4 kg vs 3.1 kg)
                {"about": "Pump_1", "attribute": "mass", "value": "3.4 kg", "variants": ["rig_a"], "line": 2},
                # Equivalent mass for Motor in different units (1 kg == 1000 g) -> NOT a conflict!
                {"about": "Motor", "attribute": "mass", "value": "1 kg", "variants": [], "line": 2},
                # Equivalent flow in l/s? 40 l/min == 40 lpm -> NOT a conflict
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


def test_to_atom_and_parse_quantity():
    assert q.to_atom("Inlet Pump (Mk 3)") == "inlet_pump_mk_3"
    assert q.to_atom("24V Bus") == "v_24v_bus"
    assert q.to_atom("Größe") == "grosse" or q.to_atom("Größe") == "groe"

    num, unit, si, dim = q.parse_quantity("500 g")
    assert num == 500.0 and unit == "g" and pytest.approx(si) == 0.5 and dim == "mass"

    num, unit, si, dim = q.parse_quantity("2.5 kW")
    assert num == 2.5 and pytest.approx(si) == 2500.0 and dim == "power"

    num, unit, si, dim = q.parse_quantity("40 l/min")
    assert num == 40.0 and pytest.approx(si) == 40.0 and dim == "flow"

    assert q.parse_quantity("non numeric text") == (None, "", None, "")


def test_transitive_hierarchy_and_cycle_safety():
    records, joined = _sample_corpus()
    fb = q.compile_facts(records, joined)

    # Multi-hop: motor -> inlet_pump -> feed_system
    res = q.run_query(fb, "part_of_trans(X, feed_system).", include_proof=True)
    parts = {r["bindings"]["X"] for r in res["rows"]}
    assert {"inlet_pump", "motor", "pump_controller", "spare_sensor"} <= parts
    # Every derived row carries provenance fact_ids and proof tree
    motor_row = next(r for r in res["rows"] if r["bindings"]["X"] == "motor")
    assert len(motor_row["fact_ids"]) >= 2
    assert motor_row["proof"][0]["rule"] == "part_of_trans_step"

    # Cycle safety: A -> B -> A must terminate cleanly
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

    # pdu -> pump_controller -> inlet_pump (aliased from Pump_1) -> motor
    res = q.run_query(fb, "connected_trans(pdu, Target).")
    targets = {r["bindings"]["Target"] for r in res["rows"]}
    assert targets == {"pump_controller", "inlet_pump", "motor"}

    # Medium-specific reachability
    can_res = q.run_query(fb, "connected_medium_trans(pump_controller, Dest, can).")
    assert [r["bindings"]["Dest"] for r in can_res["rows"]] == ["inlet_pump"]

    # Unconnected parts (spare_sensor has no interfaces)
    unc = q.run_query(fb, "unconnected_part(P).")
    assert "spare_sensor" in {r["bindings"]["P"] for r in unc["rows"]}


def test_variant_effective_attr_and_unit_aware_conflicts():
    records, joined = _sample_corpus()
    fb = q.compile_facts(records, joined)

    # Effective attributes per variant: rated_voltage differs cleanly between rig_a and rig_b
    ra = q.run_query(fb, "effective_attr(_, inlet_pump, rated_voltage, V, rig_a).")
    rb = q.run_query(fb, "effective_attr(_, inlet_pump, rated_voltage, V, rig_b).")
    assert [r["bindings"]["V"] for r in ra["rows"]] == ["24 V"]
    assert [r["bindings"]["V"] for r in rb["rows"]] == ["28 V"]

    # Deterministic unit-aware conflicts:
    # - inlet_pump mass in rig_a: 3.1 kg vs 3.4 kg -> CONFLICT
    # - motor mass: 1000 g vs 1 kg -> NO conflict (SI equivalent)
    # - inlet_pump rated_flow: 40 l/min vs 40 lpm -> NO conflict (SI equivalent)
    # - inlet_pump rated_voltage: 24 V (rig_a) vs 28 V (rig_b) -> NO conflict (different variants)
    cf = q.run_query(fb, "attr_conflict(Part, Attr, Variant, Id1, Val1, Id2, Val2).", include_proof=True)
    assert cf["count"] == 1
    row = cf["rows"][0]
    assert row["bindings"]["Part"] == "inlet_pump"
    assert row["bindings"]["Attr"] == "mass"
    assert row["bindings"]["Variant"] == "rig_a"
    assert {row["bindings"]["Val1"], row["bindings"]["Val2"]} == {"3.1 kg", "3.4 kg"}
    assert len(row["fact_ids"]) == 2

    # If a reader marks one of the conflicting facts as reported_wrong, the conflict disappears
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
    cf2 = q.run_query(fb2, "attr_conflict(Part, Attr, Variant, Id1, Val1, Id2, Val2).")
    assert cf2["count"] == 0


def test_negation_comparisons_clause_head_and_aggregations():
    records, joined = _sample_corpus()
    fb = q.compile_facts(records, joined)

    # Negation: parts under feed_system with no outgoing connection
    neg = q.run_query(fb, r"answer(P) :- part_of_trans(P, feed_system), \+ connected(P, _, _).")
    assert {"motor", "spare_sensor"} <= {r["bindings"]["P"] for r in neg["rows"]}
    assert "pump_controller" not in {r["bindings"]["P"] for r in neg["rows"]}

    # Numeric comparison on SI mass > 2.0 kg
    heavy = q.run_query(fb, "attr_si(_, P, mass, M, mass), M > 2.0.")
    assert {r["bindings"]["P"] for r in heavy["rows"]} == {"inlet_pump"}

    # Count aggregation (both shorthand and aggregate_all)
    cnt = q.run_query(fb, "count(P, part_of_trans(P, feed_system), N).")
    assert cnt["rows"][0]["bindings"]["N"] == 4

    cnt2 = q.run_query(fb, "aggregate_all(count, P, part_of_trans(P, feed_system), N).")
    assert cnt2["rows"][0]["bindings"]["N"] == 4

    # Sum / min / max over SI mass of inlet_pump
    mx = q.run_query(fb, "max(M, attr_si(_, inlet_pump, mass, M, mass), MaxMass).")
    assert pytest.approx(mx["rows"][0]["bindings"]["MaxMass"]) == 3.4
    mn = q.run_query(fb, "min(M, attr_si(_, inlet_pump, mass, M, mass), MinMass).")
    assert pytest.approx(mn["rows"][0]["bindings"]["MinMass"]) == 3.1


def test_scope_facts_and_live_source_verification(tmp_path):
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
        },
    ]
    fb = q.compile_facts(records, joined, scope_facts=scope_facts)

    r_req = q.run_query(fb, "req(Id, ReqId, inlet_pump, C).")
    assert r_req["count"] == 1
    assert r_req["rows"][0]["bindings"]["ReqId"] == "REQ-104"

    r_st = q.run_query(fb, "state_trans(_, inlet_pump, Ev, St).")
    assert r_st["rows"][0]["bindings"] == {"Ev": "start_cmd", "St": "running"}

    # Verify sources against disk
    verified = q.verify_result_sources(r_req)
    assert verified["rows"][0]["sources"][0]["status"] == "ok"
    assert "24 V" in verified["rows"][0]["sources"][0]["excerpt"]

    # Delete the file -> verify reports missing
    (tmp_path / "rig_a_parts.csv").unlink()
    r_req2 = q.run_query(fb, "req(Id, ReqId, inlet_pump, C).")
    verified2 = q.verify_result_sources(r_req2)
    assert verified2["rows"][0]["sources"][0]["status"] == "missing"


def test_query_errors_and_cli_formalism():
    fb = q.FactBase()
    with pytest.raises(q.QueryError, match="empty"):
        q.run_query(fb, "   ")
    with pytest.raises(q.QueryError, match="Unbound variable"):
        q.run_query(fb, "X > 5.")
    with pytest.raises(q.QueryError, match="lowercase"):
        q.run_query(fb, "Upper(X).")

    # CLI --formalism works with zero DB
    proc = subprocess.run(
        [sys.executable, "-m", "docmem", "query", "--formalism"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "part_of_trans" in proc.stdout
    assert "attr_conflict" in proc.stdout


def test_edge_cases_dump_limit_units_and_cli_main(monkeypatch, capsys, tmp_path):
    records, joined = _sample_corpus(tmp_path)
    # Add an incompatible-unit conflict (24 V vs 24 A on same part/attr/variant)
    records[1]["facts"].append(
        {"about": "Pump_1", "attribute": "rated voltage", "value": "24 A", "variants": ["rig_a"], "line": 3}
    )
    fb = q.compile_facts(records, joined)

    # Incompatible units (V vs A) must be flagged as a conflict
    cf = q.run_query(fb, "attr_conflict(inlet_pump, rated_voltage, rig_a, Id1, V1, Id2, V2).")
    assert cf["count"] == 1

    # dump_facts with and without limit
    all_facts = q.dump_facts(fb)
    assert "part_of_trans(motor, feed_system)." in all_facts
    limited_facts = q.dump_facts(fb, limit=3)
    assert len(limited_facts.splitlines()) == 3

    # Result truncation with limit=1
    trunc = q.run_query(fb, "part_of_trans(X, feed_system).", limit=1)
    assert trunc["count"] == 1 and trunc["truncated"] is True

    # sum aggregation + not(...) syntax + comparison operators
    s_res = q.run_query(fb, "sum(M, attr_si(_, motor, mass, M, mass), Total).")
    assert pytest.approx(s_res["rows"][0]["bindings"]["Total"]) == 2.0
    not_res = q.run_query(fb, "part(_, P, _, _, _), not(connected(P, _, _)), P != feed_system.")
    assert "motor" in {r["bindings"]["P"] for r in not_res["rows"]}
    # Empty sum produces 0 rows
    assert q.run_query(fb, "sum(M, attr_si(_, nonexistent, mass, M, mass), T).")["count"] == 0

    # CLI main() paths: --conflicts --json --verify, --facts, and JSON error exit
    monkeypatch.setattr(q, "load_kb", lambda db, scope=None: fb)
    q.main(["--db", str(tmp_path), "--conflicts", "--json", "--verify"])
    out = json.loads(capsys.readouterr().out)
    assert out["status"] == "ok" and out["count"] == 2
    assert all(s["status"] == "ok" for r in out["rows"] for s in r["sources"])

    q.main(["--db", str(tmp_path), "--facts", "--limit", "5"])
    assert len(capsys.readouterr().out.strip().splitlines()) == 5

    with pytest.raises(SystemExit) as exc:
        q.main(["--db", str(tmp_path), "--json", "BadPred(X)."])
    assert exc.value.code == 1
    err = json.loads(capsys.readouterr().out)
    assert err["status"] == "error"

