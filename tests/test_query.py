"""Unit, regression, and edge-case tests for docmem.query and its presets."""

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


def test_presets_on_the_command_line(monkeypatch, capsys, tmp_path):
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


# ---------------------------------------------------------------- answers that were wrong once


def _rec(components=(), facts=(), interfaces=(), variants=(), uri="file:///a.md"):
    return {
        "uri": uri, "label": uri.rsplit("/", 1)[1], "sha256": "", "variants": list(variants),
        "components": [{"kind": "part", "line": i, "count": None, "variants": [], "parent": "", **c} for i, c in enumerate(components, 1)],
        "facts": [{"about": a, "attribute": b, "value": v, "line": i, "variants": list(vs)} for i, (a, b, v, *vs) in enumerate(facts, 1)],
        "interfaces": [{"name": "", "from": a, "to": b, "medium": m, "details": "", "line": i} for i, (a, b, m) in enumerate(interfaces, 1)],
    }


RIGS = {"variants": [{"name": "Rig A", "aliases": []}, {"name": "Rig B", "aliases": []}], "components": []}


def _conflicts(*facts):
    fb = q.compile_facts([_rec([{"name": "Pump"}], [("Pump", *f) for f in facts])])
    return sorted(tuple(sorted((r[4], r[6]))) for r in fb.rows("attr_conflict"))


@pytest.mark.parametrize("facts", [
    [("mass_kg", "3.1"), ("mass", "3.1 kg")],
    [("mass", "3.1 kg"), ("mass", "3.1 kg (dry)")],
    [("interface", "CAN"), ("interface", "Ethernet")],
    [("rate", "100 mbps"), ("rate", "100 Mbps")],
    [("phase_a", "1"), ("phase", "2")],
    [("rating", "24 V"), ("rating", "5 A")],
])
def test_statements_that_can_both_hold_are_no_conflict(facts):
    assert _conflicts(*facts) == []


def test_quantities_that_cannot_both_hold_are_a_conflict():
    assert _conflicts(("mass_kg", "3.1"), ("mass", "3.4 kg")) == [("3.1", "3.4 kg")]
    assert _conflicts(("leak", "1 nm"), ("leak", "2 nm")) == [("1 nm", "2 nm")]


@pytest.mark.parametrize("value,dim", [("3 G", "unit:G"), ("10 H", "unit:H"), ("2 T", "unit:T"), ("5 S", "unit:S"), ("4 Mm", "unit:Mm"),
                                       ("5 Nm", "torque"), ("3 g", "mass"), ("10 h", "time"), ("2 KG", "mass"), ("20 MM", "length")])
def test_the_case_of_a_unit_counts(value, dim):
    assert q.parse_value_spec(value).dim == dim


def test_only_what_adds_up_is_added():
    fb = q.compile_facts([_rec([{"name": "Skid"}, {"name": "P1x", "parent": "Skid", "count": 2}, {"name": "Q", "parent": "Skid"}],
                               [("P1x", "operating temperature", "25 °C"), ("P1x", "voltage", "24 V"), ("P1x", "part number", "40211"),
                                ("P1x", "current", "2 A"), ("Q", "power", "max 50 W"), ("P1x", "power", "10 W")])])
    for attr in ("operating temperature", "voltage", "current"):
        with pytest.raises(q.QueryError, match="does not add up"):
            q.compute_rollup(fb, "Skid", attr)
    with pytest.raises(q.QueryError, match="unit"):
        q.compute_rollup(fb, "Skid", "part number")
    power = q.compute_rollup(fb, "Skid", "power")
    assert power["total_si"] == 20 and power["status"] == "incomplete"
    assert [(x["part"], x["value"]) for x in power["not_added"]] == [("q", "max 50 W")]
    assert [r["bindings"]["A"] for r in q.run_query(fb, "budget_rollup(skid, A, _, _, _, _).")["rows"]] == ["power"]


@pytest.mark.parametrize("column", ["Unit mass", "Mass each", "mass per piece", "Unit weight", "Unit mass kg"])
def test_a_parts_list_gives_the_value_of_one_piece(column):
    fb = q.compile_facts([_rec([{"name": "Skid"}, {"name": "Bolt", "parent": "Skid", "count": 4}], [("Bolt", column, "2 kg"), ("Bolt", "unit test", "passed")])])
    assert q.compute_rollup(fb, "Skid", "mass")["total_si"] == q.compute_rollup(fb, "Skid", column)["total_si"] == 8
    assert "unit_test" in fb.vocabulary()["attributes"]
    assert q.run_query(fb, "fact(bolt, unit_mass, V).")["rows"][0]["bindings"] == {"V": "2 kg"}


def test_a_line_total_is_not_the_mass_of_one_piece():
    fb = q.compile_facts([_rec([{"name": "Skid"}, {"name": "Bolt", "parent": "Skid", "count": 4}], [("Bolt", "unit mass", "2 kg"), ("Bolt", "total mass", "8 kg")])])
    assert q.compute_rollup(fb, "Skid", "mass")["total_si"] == 8 and not fb.rows("attr_conflict")


def test_a_value_the_documents_disagree_on_is_not_in_a_total():
    fb = q.compile_facts([_rec([{"name": "Skid"}, {"name": "Pump", "parent": "Skid"}], [("Pump", "mass", "3 kg"), ("Pump", "mass", "4 kg")])])
    total = q.compute_rollup(fb, "Skid", "mass")
    assert (total["total_si"], total["status"], total["conflicting_parts"]) == (None, "conflict", ["pump"])
    assert "no total" in q.format_rollup(total) and "3 kg / 4 kg" in q.format_rollup(total)


def _bolts(*components, facts=(("Bolt", "mass", "1 kg"),), more=()):
    fb = q.compile_facts([_rec([{"name": "Skid"}, *components], facts), *more])
    r = q.compute_rollup(fb, "Skid", "mass")
    return r["total_si"], r["disputed_counts"], r["counted_elsewhere"]


def test_a_part_is_counted_in_every_place_and_once_in_each():
    left, right = {"name": "Left", "parent": "Skid", "count": 2}, {"name": "Right", "parent": "Skid"}
    in_left, in_right = {"name": "Bolt", "parent": "Left", "count": 4}, {"name": "Bolt", "parent": "Right", "count": 6}
    assert _bolts(left, right, in_left, in_right)[0] == 14
    # a series and a part listed twice add up in one document, as on the map's cards
    assert _bolts({"name": "Bolt", "parent": "Skid", "count": 4}, {"name": "Bolt", "parent": "Skid", "count": 6})[0] == 10
    # another document repeats the parts; one that only mentions a part does not count it
    again = _rec([{"name": "Bolt", "parent": "Skid", "count": 4}], uri="file:///b.md")
    assert _bolts({"name": "Bolt", "parent": "Skid", "count": 4}, more=[again])[:2] == (4, [])
    mention = _rec([{"name": "Bolt", "parent": "Skid"}], uri="file:///b.md")
    assert _bolts({"name": "Bolt", "parent": "Skid", "count": 4}, more=[mention])[:2] == (4, [])
    other = _rec([{"name": "Bolt", "parent": "Skid", "count": 5}], uri="file:///b.md")
    assert _bolts({"name": "Bolt", "parent": "Skid", "count": 4}, more=[other])[1] == [{"part": "bolt", "in": "skid", "counts": [4, 5]}]
    # "in the skid" and "in the left side", which is in the skid, is one bolt
    assert _bolts({"name": "Left", "parent": "Skid"}, {"name": "Bolt", "parent": "Left"},
                  {"name": "Bolt", "parent": "Skid"}) == (1, [], ["bolt in skid"])


def test_parts_that_contain_each_other_and_a_long_chain_end():
    fb = q.compile_facts([_rec([{"name": "Ax", "parent": "Bx"}, {"name": "Bx", "parent": "Ax"}], [("Bx", "mass", "1 kg")])])
    assert q.compute_rollup(fb, "Ax", "mass")["total_si"] == 1
    assert q.trace_tree(fb, "Ax")["count"] == 2
    n = 300
    fb = q.compile_facts([_rec([{"name": f"L{i}x", "parent": f"L{i - 1}x" if i else ""} for i in range(n)], [(f"L{n - 1}x", "mass", "1 kg")],
                               [(f"L{i}x", f"L{i + 1}x", "CAN") for i in range(n - 1)])])
    assert q.compute_rollup(fb, "L0x", "mass")["total_si"] == 1
    assert len(q.trace_paths(fb, "L0x", f"L{n - 1}x")["paths"][0]["hops"]) == n - 1


def test_a_path_holds_in_one_variant():
    fb = q.compile_facts([_rec(interfaces=[("PDU", "Box", "24V")], variants=["Rig A"]),
                          _rec(interfaces=[("Box", "Motor", "CAN")], variants=["Rig B"], uri="file:///b.md"),
                          _rec(interfaces=[("Motor", "Fan", "24V")], uri="file:///c.md")], RIGS)
    assert q.trace_paths(fb, "PDU", "Motor")["paths"] == []
    assert q.run_query(fb, "connected_trans(pdu, X).")["rows"][0]["bindings"] == {"X": "box"}
    assert [(p["to"], p["variants"]) for p in q.trace_paths(fb, "Box")["paths"]] == [("motor", ["rig_b"]), ("fan", ["rig_b"])]
    assert [p["variants"] for p in q.trace_paths(fb, "Motor")["paths"]] == [["rig_a", "rig_b"]]
    assert q.run_query(fb, "fact(box, connected_trans, X).")["count"] == 2


def test_a_part_in_a_variant_is_a_part_of_the_system_in_it():
    recs = [_rec([{"name": "Dosing pump", "parent": "Rig-A"}, {"name": "Reactor", "parent": "Rig B"}], variants=["Rig A", "Rig B"]),
            _rec([{"name": "Dosing pump", "parent": "Skid"}], variants=["Rig A"], uri="file:///b.md"),
            _rec([{"name": "Skid"}, {"name": "Reactor", "parent": "Skid", "variants": ["Rig B"]}], variants=["both variants"], uri="file:///c.md")]
    for joined in (None, {"variants": [{"name": "Rig A", "aliases": ["Rig-A"]}, {"name": "Rig B", "aliases": []}], "components": []}):
        fb = q.compile_facts(recs, joined)
        assert fb.variant_names == ["rig_a", "rig_b"]
        d = q.diff_variants(fb, "Rig A", "Rig B")
        assert "dosing_pump (x1)" in q.format_diff(d).split("Only in rig_b")[0] and "reactor (x1)" in q.format_diff(d).split("Only in rig_b")[1]
        assert not d["count_diffs"]


def test_the_count_of_a_part_in_no_assembly():
    fb = q.compile_facts([_rec([{"name": "Fan", "count": 2, "variants": ["Rig A"]}, {"name": "Fan", "count": 3, "variants": ["Rig B"]},
                                {"name": "Pump", "count": 4, "variants": ["Rig B"]}])], RIGS)
    text = q.format_diff(q.diff_variants(fb, "Rig A", "Rig B"))
    assert "pump (x4)" in text and "fan: rig_a x2 vs rig_b x3" in text


def test_a_part_chain_holds_in_one_variant():
    fb = q.compile_facts([_rec([{"name": "Pump", "parent": "Skid"}], variants=["Rig A"]),
                          _rec([{"name": "Skid", "parent": "Trailer"}], variants=["Rig B"], uri="file:///b.md")], RIGS)
    assert q.run_query(fb, "part_of_trans(pump, X).")["count"] == 1


def test_a_diff_shows_what_only_one_variant_states():
    fb = q.compile_facts([_rec([{"name": "Pump", "variants": ["Rig A", "Rig B"]}],
                               [("Pump", "mass", "3 kg"), ("Pump", "relief pressure", "8 bar", "Rig A"),
                                ("Pump", "bus", "CAN", "Rig A"), ("Pump", "bus", "Ethernet", "Rig B")])], RIGS)
    d = q.diff_variants(fb, "Rig A", "Rig B")
    assert [(x["attribute"], x["value"]) for x in d["stated_only_for_a"]] == [("relief_pressure", "8 bar")] and not d["stated_only_for_b"]
    assert [(x["val_a"], x["val_b"]) for x in d["attribute_diffs"]] == [("CAN", "Ethernet")]
    assert "relief_pressure: 8 bar" in q.format_diff(d) and d["shared_unchanged_attributes"] == 1


@pytest.mark.parametrize("ask", [
    lambda fb: q.diff_variants(fb, "Rig A", "Rig X"), lambda fb: q.trace_tree(fb, "Pmp"), lambda fb: q.trace_paths(fb, "Pmp"),
    lambda fb: q.compute_rollup(fb, "Pmp", "mass", "Rig A"), lambda fb: q.compute_rollup(fb, "Pump", "mass"),
    lambda fb: q.compute_rollup(fb, "Pump", "volume", "Rig A")])
def test_a_name_the_map_lacks_is_an_error_not_an_empty_answer(ask):
    fb = q.compile_facts([_rec([{"name": "Pump", "variants": ["Rig A", "Rig B"]}], [("Pump", "mass", "3 kg")])], RIGS)
    with pytest.raises(q.QueryError):
        ask(fb)


def test_queries_as_people_write_them():
    fb = q.compile_facts([_rec([{"name": "Inlet pump"}, {"name": "Valve"}], [("Inlet pump", "mass", "3 kg"), ("Inlet pump", "mass", "3.0 kg"), ("Valve", "mass", "3 kg")])])
    assert q.run_query(fb, 'fact("Inlet pump", mass, V).')["count"] == 2
    # one claim in two documents counts once; two parts of the same mass count twice
    assert q.run_query(fb, "sum(V, attr_si(_, _, mass, V, _), T).")["rows"][0]["bindings"]["T"] == 6
    with pytest.raises(q.QueryError, match='docmem find "what limits the flow"'):
        q.run_query(fb, "what limits the flow")


def test_names_of_every_script_and_negative_rails():
    fb = q.compile_facts([_rec([{"name": "משאבה"}, {"name": "שסתום ראשי", "parent": "משאבה"}, {"name": "+5V rail"}, {"name": "-5V rail"}, {"name": "Größe"}],
                               [("שסתום ראשי", "mass", "3 kg"), ("+5V rail", "voltage", "5 V"), ("-5V rail", "voltage", "-5 V"),
                                ("5V rail", "current", "1 A")])])
    assert fb.vocabulary()["parts"] == ["große", "minus_5v_rail", "v_5v_rail", "משאבה", "שסתום_ראשי"]
    assert not fb.rows("attr_conflict") and q.compute_rollup(fb, "משאבה", "mass")["total_si"] == 3
    assert q.run_query(fb, "fact(שסתום_ראשי, mass, V).")["count"] == q.run_query(fb, 'fact("שסתום ראשי", mass, V).')["count"] == 1
    assert "שסתום_ראשי" in q.format_tree(q.trace_tree(fb, "משאבה"))


def test_what_was_reported_wrong_is_in_no_answer():
    recs = [_rec([{"name": "Skid"}, {"name": "Pump", "parent": "Skid"}], [("Pump", "mass", "3 kg")])]
    fid = next(iter(q.compile_facts(recs).rows("attr")))[0]
    fb = q.compile_facts(recs, added=[{"id": "A1", "kind": "wrong", "target": fid, "text": "typo", "about": "Pump", "sources": []}])
    for ask in ("attr(_, pump, mass, _, _, _).", "attr_si(_, pump, mass, _, _).", "fact(pump, mass, V)."):
        assert q.run_query(fb, ask)["count"] == 0


# ---------------------------------------------------------------- on a real index


def test_a_database_without_a_map_says_so(tmp_path, monkeypatch):
    from test_surf import _build_corpus_kb

    with pytest.raises(SystemExit, match="no index"):
        q.main(["--db", str(tmp_path / "typo"), "--conflicts"])
    assert not (tmp_path / "typo").exists()
    db, _kb = _build_corpus_kb(tmp_path, monkeypatch)
    with pytest.raises(SystemExit, match="docmem map build"):
        q.main(["--db", str(db), "--conflicts"])


def test_sources_of_every_kind_are_read_again(tmp_path, monkeypatch, capsys):
    """A Word file and a web page are read as they were indexed, not as bytes; a changed one is noticed."""
    import asyncio

    from docmem import documents, kb as kb_mod, mapstore, readers, store
    from test_passage_table import Embedder, index_files

    monkeypatch.setattr(store, "_kb", None)
    monkeypatch.setattr(store, "_cfg", None)
    monkeypatch.setattr(kb_mod, "Embedder", lambda *a, **k: Embedder())
    reader = next(r for r in readers.all_readers() if r.sample and "docx" in r.name)
    name, raw = reader.sample()
    f = tmp_path / name
    f.write_bytes(raw)
    store.configure(tmp_path / "kb", "openai:test", 16, create=True)
    kb = store.kb_()
    index_files(kb, f)
    doc = asyncio.run(documents.document(kb, f.as_uri()))
    lines = q.sysmap.numbered_lines(doc["passages"])
    line, text = next((n, x) for n, x in lines.items() if "Impeller" in x)
    rec = _rec([{"name": "Pump"}], [("Pump", "impeller", "bronze")], uri=f.as_uri()) | {"sha256": hashlib.sha256(raw).hexdigest(), "role": "", "authority_for": [], "open": []}
    rec["facts"][0]["line"] = line
    monkeypatch.setattr(mapstore, "records", lambda db: [rec])

    capsys.readouterr()

    def ask():
        q.main(["--db", str(kb.root), "fact(pump, impeller, V).", "--verify", "--json"])
        return json.loads(capsys.readouterr().out)["rows"][0]["sources"][0]

    assert (ask()["status"], ask()["excerpt"]) == ("ok", text.strip())
    monkeypatch.setitem(rec, "sha256", "of an earlier version")
    assert ask()["status"] == "changed"
    monkeypatch.setitem(rec, "sha256", hashlib.sha256(raw).hexdigest())
    f.unlink()
    assert ask()["status"] == "missing"
    web = {"rows": [{"sources": [{"uri": "https://wiki.example/w/index.php?oldid=7", "line": 3}]}]}
    assert q.verify_result_sources(web)["rows"][0]["sources"][0]["status"] == "unavailable"


def test_an_addition_whose_document_changed_is_left_out(tmp_path, monkeypatch):
    from docmem import mapstore, store
    from test_surf import _build_corpus_kb

    db, _kb = _build_corpus_kb(tmp_path, monkeypatch)
    add = {"id": "A1", "kind": "fact", "about": "Pump", "text": "mass: 3 kg", "variants": [], "ts": "1",
           "sources": [{"uri": "file:///gone.md", "doc_sha256": "x", "label": "gone.md", "at": "gone.md:1"}]}
    for module in (mapstore, q.sysmap):
        monkeypatch.setattr(module, "added", lambda db: [add])
    monkeypatch.setattr(store, "configure", lambda db: None)  # open already
    assert not q.load_kb(db).rows("attr")
