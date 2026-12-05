"""Re-score logged Gemma raw outputs with the CURRENT docmem parser + verifier (no LLM calls).
Usage: rescore.py <gemma_extract.json> <doc_title_sep>"""
import json, sys
from collections import Counter
from docmem import facts
res = json.load(open(sys.argv[1]))
tot = Counter()
for r in res:
    doc = r["path"].split(" › ")[0]
    passages = [{"uri": "x", "text": r["text"], "line": 0, "offset": 0, "length": len(r["text"]), "sha256": ""}]
    items, parse_err = [], 0
    for c in r["raw"]:
        try: items += facts._parse_json_response(c["raw"]).get("facts") or []
        except Exception: parse_err += 1
    v, rej = facts._verify_raw_items(items, doc_title=doc, section_path=r["path"], passages=passages, combined=r["text"])
    seen, vd = set(), []
    for f in v:
        k = facts._fact_dedup_key(f)
        if k not in seen: seen.add(k); vd.append(f)
    unc = facts._uncovered_measurements(r["text"], vd)
    reasons = Counter(x["reason"].split(":")[0] for x in rej)
    print(f"{r['path'][:60]:60s} old_v={len(r['verified']):3d} old_rej={len(r['rejected']):2d} | parsed={len(items):3d} new_v={len(vd):3d} rej={len(rej):2d} {dict(reasons)} perr={parse_err} meas={r['measurements_in_text']} uncovered={len(unc)} secs={r['secs']}")
    tot.update(old_v=len(r['verified']), old_rej=len(r['rejected']), parsed=len(items), new_v=len(vd), rej=len(rej), meas=r['measurements_in_text'], uncovered=len(unc), secs=r['secs'], **{"rej_"+k: n for k, n in reasons.items()})
    r["rescored_verified"] = vd; r["rescored_rejected"] = rej
json.dump(res, open(sys.argv[1].replace(".json", "_rescored.json"), "w"), ensure_ascii=False, indent=1)
print("TOTAL", dict(tot))
