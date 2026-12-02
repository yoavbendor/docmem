"""Before-and-after retrieval benchmark for multi-level hierarchical embeddings.

Evaluates:
  - Recall@1, Recall@3, Recall@5 (Hit@k)
  - MRR (Mean Reciprocal Rank)
  - nDCG@5 (Relevancy)
  - Multi-source recall (connecting facts across pages / attachments / vision diagrams)
  - Exact @Provenance span precision & tightness (atomic unit byte range vs enclosing passage)

Usage:
    python tools/eval_hierarchy.py                    # synthetic rsysdsl engineering corpus
    python tools/eval_hierarchy.py --db KB --questions Q.jsonl   # existing KB (before vs after)
"""

import argparse
import asyncio
import hashlib
import json
import math
import tempfile
import time
from pathlib import Path

from docmem import ask, evaluate, hierarchy, index, scan, store

# Synthetic engineering corpus simulating rsysdsl modeling inputs:
# long multi-topic paragraphs with buried single-sentence specs, Markdown ICD tables,
# implicit-subject requirements, test procedures, and a Confluence/PDF vision diagram attachment.
DOCS = {
    "system_arch.md": """# Autonomous Vehicle Compute Platform

## Mechanical and Harness Overview

The main compute enclosure is machined from 6061-T6 aluminum and mounted beneath the rear luggage floor using four M8 vibration-isolation bushings. Access panels are sealed with silicone gaskets to maintain IP67 ingress protection during road-spray and pressure-wash cycles. All external wiring harnesses use color-coded keyed connectors to prevent cross-mating during vehicle assembly and field service. The chassis ground strap connects to the rear subframe within 150 mm of the primary mounting bracket. During an over-temperature fault above 105 C, the safety supervisor shall assert the hardware safe-stop line within 8 ms.

## Redundant Power Distribution

Power enters the enclosure through dual independent 12 V feeds routed from separate vehicle battery banks. Reverse-polarity MOSFETs protect both inputs against jump-start transients and load-dump pulses up to 35 V for 400 ms. Internal telemetry samples each input rail every 50 ms over the diagnostics bus and logs undervoltage warnings below 9.5 V. Under degraded single-rail operation, it shall not exceed 42 W continuous draw.

## Time Synchronization

All sensor fusion nodes synchronize to the grandmaster clock over IEEE 802.1AS gPTP on the backbone Ethernet switch. Clock drift statistics are exported in the periodic health frame every second for fleet telemetry analysis. The worst-case end-to-end timestamp skew between LiDAR and front camera frames shall remain below 250 microseconds.
""",
    "power_icd.md": """# Power and Interface Control Document

## Connector Pinout Table

| Pin | Signal Name | Nominal Voltage | Max Current | Notes |
| --- | --- | --- | --- | --- |
| J1-01 | VBAT_PRIMARY | 12.0 V | 15.0 A | Fused at 20 A |
| J1-02 | VBAT_BACKUP | 12.0 V | 10.0 A | Isolated diode OR |
| J1-03 | SAFE_STOP_N | 3.3 V | 0.02 A | Active-low open-drain fault output |
| J1-04 | CAN_FD_H | 2.5 V | 0.05 A | 5 Mbps data phase, 120 ohm termination |
| J1-05 | PPS_SYNC | 3.3 V | 0.01 A | 1 Hz GNSS pulse-per-second input |

## Bus Timing Constraints

- REQ-BUS-01: The CAN-FD arbitration phase runs at 500 kbps and the data phase runs at 5 Mbps.
- REQ-BUS-02: Maximum stub length on the CAN-FD trunk shall not exceed 0.30 m.
- REQ-BUS-03: Ethernet switch port startup time from cold reset shall be <= 180 ms.
""",
    "verification_plan.md": """# System Verification and Test Plan

## Fault Injection Tests

The hardware-in-the-loop bench executes automated fault injection campaigns overnight across all release candidates. Test operators verify log completeness and archive waveform captures to the release artifact server before sign-off. Each campaign covers sensor dropout, bus bus-off recovery, brownout cycling, and thermal chamber ramps from -40 C to +85 C. Test case TC-SAFE-07 injects a 110 C thermistor fault and verifies that SAFE_STOP_N drops low within 8 ms on the oscilloscope capture.

## Power Budget Verification

Power draw is measured on a calibrated four-quadrant supply while replaying highway perception workloads. Baseline nominal consumption is logged at 25 C ambient with all camera serializers active. Test case TC-PWR-04 disconnects VBAT_BACKUP and confirms that single-rail continuous power stays under 42 W for 30 minutes.
""",
    "confluence_attachment_block_diagram.md": """# Compute Board Block Diagram Attachment

## Power Tree Notes

This page attaches the latest revision of the compute board block diagram exported from the hardware design tool. Review comments from the preliminary design review are tracked in the linked issue tracker.

### Visual content — compute_power_tree.png (vision)

The block diagram shows an LTC4368 surge stopper on J1-01 feeding a dual-phase buck regulator (5V_MAIN at 12 A) and an isolated flyback converter supplying 3.3V_SAFETY to the lockstep MCU. A dedicated watchdog IC monitors the lockstep MCU heartbeat and drives SAFE_STOP_N through an inverting open-drain FET.
""",
}

QUESTIONS = [
    {
        "id": "e01",
        "question": "What is the maximum allowed hardware safe-stop assertion time during an over-temperature fault?",
        "sources": [{"file": "system_arch.md", "heading": "Mechanical and Harness Overview"}],
        "must_span": "8 ms",
    },
    {
        "id": "e02",
        "question": "What is the continuous power limit under degraded single-rail operation?",
        "sources": [{"file": "system_arch.md", "heading": "Redundant Power Distribution"}],
        "must_span": "42 W",
    },
    {
        "id": "e03",
        "question": "What is the worst-case timestamp skew limit between LiDAR and front camera frames?",
        "sources": [{"file": "system_arch.md", "heading": "Time Synchronization"}],
        "must_span": "250 microseconds",
    },
    {
        "id": "e04",
        "question": "Which connector pin carries the CAN-FD high signal and what is its termination?",
        "sources": [{"file": "power_icd.md", "heading": "Connector Pinout Table"}],
        "must_span": "J1-04",
    },
    {
        "id": "e05",
        "question": "What is the maximum allowed stub length on the CAN-FD trunk?",
        "sources": [{"file": "power_icd.md", "heading": "Bus Timing Constraints"}],
        "must_span": "0.30 m",
    },
    {
        "id": "e06",
        "question": "Which surge stopper IC protects J1-01 in the compute board block diagram?",
        "sources": [{"file": "confluence_attachment_block_diagram.md", "heading": "Power Tree Notes"}],
        "must_span": "LTC4368",
        "expect_origin": "generated_vision",
    },
    {
        "id": "e07",
        "question": "Which test case injects a 110 C thermistor fault to verify SAFE_STOP_N timing?",
        "sources": [{"file": "verification_plan.md", "heading": "Fault Injection Tests"}],
        "must_span": "TC-SAFE-07",
    },
    {
        "id": "e08",
        "question": "How is SAFE_STOP_N driven in the block diagram and what pin and electrical type does it use in the ICD?",
        "sources": [
            {"file": "confluence_attachment_block_diagram.md", "heading": "Power Tree Notes"},
            {"file": "power_icd.md", "heading": "Connector Pinout Table"},
        ],
        "must_span": "SAFE_STOP_N",
    },
    {
        "id": "e09",
        "question": "What is the single-rail degraded power limit and which test case verifies it?",
        "sources": [
            {"file": "system_arch.md", "heading": "Redundant Power Distribution"},
            {"file": "verification_plan.md", "heading": "Power Budget Verification"},
        ],
        "must_span": "42 W",
    },
    {
        "id": "e10",
        "question": "What is the Ethernet switch cold-reset startup time requirement?",
        "sources": [{"file": "power_icd.md", "heading": "Bus Timing Constraints"}],
        "must_span": "180 ms",
    },
    {
        "id": "e11",
        "question": "Which pin carries the 1 Hz GNSS pulse-per-second input and at what voltage?",
        "sources": [{"file": "power_icd.md", "heading": "Connector Pinout Table"}],
        "must_span": "J1-05",
    },
    {
        "id": "e12",
        "question": "What is the battery chemistry of the vehicle auxiliary 48 V pack?",
        "sources": [],
    },
]


def _scan_dir(root: Path) -> list[str]:
    out = [json.dumps({"type": "scan_start", "protocol": 1})]
    uris = []
    for p in sorted(root.glob("*.md")):
        uri = p.resolve().as_uri()
        uris.append(uri)
        raw = p.read_bytes()
        doc = {"uri": uri, "sha256": hashlib.sha256(raw).hexdigest(), "size": len(raw),
               "mtime": p.stat().st_mtime, "title": p.stem}
        for rec in scan.scan_bytes(raw, doc, p.stem, 180, 320):
            out.append(json.dumps(rec, ensure_ascii=False))
    out.append(json.dumps({"type": "scan_end", "roots": [root.resolve().as_uri()], "uris": uris}))
    return out


def _ndcg(ranks: list[int | None], k: int) -> float:
    if not ranks:
        return 0.0
    found = sorted(r for r in ranks if r and r <= k)
    dcg = sum(1.0 / math.log2(r + 1) for r in found)
    ideal = sum(1.0 / math.log2(i + 1) for i in range(1, min(len(ranks), k) + 1))
    return dcg / ideal if ideal > 0 else 0.0


async def _eval_mode(db: Path, questions: list[dict], *, use_hierarchy: bool, use_keywords: bool, k: int = 5):
    store.configure(db)
    graph, vector = await store.engines()
    ans = [q for q in questions if q.get("sources")]
    hit1 = hit3 = hitk = 0
    mrr_sum = ndcg_sum = 0.0
    multi_total = multi_hit = 0
    span_hits = span_total = 0
    span_ratios = []
    vision_ok = vision_total = 0
    latencies = []

    for q in ans:
        t0 = time.time()
        if use_keywords:
            hits, _ = await ask.hybrid(q["question"], k, db, use_hierarchy=use_hierarchy)
        elif use_hierarchy:
            hits, _ = await hierarchy.hierarchical_retrieve(graph, vector, q["question"], k)
        else:
            hits, _ = await ask.retrieve(q["question"], k)
        latencies.append((time.time() - t0) * 1000.0)

        ranks = [evaluate.source_rank(hits, s) for s in q["sources"]]
        found = [r for r in ranks if r is not None]
        first = min(found) if found else None
        if first and first <= 1:
            hit1 += 1
        if first and first <= 3:
            hit3 += 1
        if first and first <= k:
            hitk += 1
        if first:
            mrr_sum += 1.0 / first
        ndcg_sum += _ndcg(ranks, k)
        if len(q["sources"]) > 1:
            multi_total += 1
            if len(found) == len(q["sources"]):
                multi_hit += 1

        if q.get("must_span") and hits:
            span_total += 1
            top = hits[0]
            if use_hierarchy and "best_unit" in top:
                bu = top["best_unit"]
                txt, st = store.read_span(top["uri"], bu["offset"], bu["length"], bu["sha256"])
                if st == "ok" and q["must_span"].lower() in txt.lower():
                    span_hits += 1
                span_ratios.append(bu["length"] / max(top["length"], 1))
                if q.get("expect_origin"):
                    vision_total += 1
                    if bu.get("origin") == q["expect_origin"]:
                        vision_ok += 1
            else:
                txt, st = store.read_span(top["uri"], top["offset"], top["length"], top["sha256"])
                if st == "ok" and q["must_span"].lower() in txt.lower():
                    span_hits += 1
                span_ratios.append(1.0)

    n = max(len(ans), 1)
    return {
        "hit@1": round(hit1 / n, 3),
        "hit@3": round(hit3 / n, 3),
        f"hit@{k}": round(hitk / n, 3),
        "mrr": round(mrr_sum / n, 3),
        f"ndcg@{k}": round(ndcg_sum / n, 3),
        "multi_source": f"{multi_hit}/{multi_total}",
        "top1_span_accuracy": f"{span_hits}/{span_total}",
        "avg_span_ratio_vs_passage": round(sum(span_ratios) / max(len(span_ratios), 1), 3),
        **({"vision_origin_tagged": f"{vision_ok}/{vision_total}"} if vision_total else {}),
        "median_ms": round(sorted(latencies)[len(latencies) // 2], 1),
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--k", type=int, default=5)
    a = ap.parse_args()

    with tempfile.TemporaryDirectory(prefix="docmem-hier-bench-") as tmp:
        root = Path(tmp)
        corpus = root / "corpus"
        corpus.mkdir()
        for name, body in DOCS.items():
            (corpus / name).write_text(body, encoding="utf-8")
        db = root / "kb"
        store.configure(db, create=True)
        idx_args = index.parser().parse_args(["--db", str(db), "--no-enrich"])
        asyncio.run(index.run(_scan_dir(corpus), idx_args))

        before_vec = asyncio.run(_eval_mode(db, QUESTIONS, use_hierarchy=False, use_keywords=False, k=a.k))
        before_hyb = asyncio.run(_eval_mode(db, QUESTIONS, use_hierarchy=False, use_keywords=True, k=a.k))

        upgrade = asyncio.run(hierarchy.upgrade_hierarchy(db))

        after_vec = asyncio.run(_eval_mode(db, QUESTIONS, use_hierarchy=True, use_keywords=False, k=a.k))
        after_hyb = asyncio.run(_eval_mode(db, QUESTIONS, use_hierarchy=True, use_keywords=True, k=a.k))

        report = {
            "in_place_upgrade": upgrade,
            "before_passage_only": before_vec,
            "after_hierarchy": after_vec,
            "before_passage_hybrid": before_hyb,
            "after_hierarchy_hybrid": after_hyb,
        }
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
