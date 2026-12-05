"""Audit every number written in a model's lib.rs against the KB source text (scan JSONL passages).
Reports numbers found in the KB (exact, or after comma removal) vs. not found (candidates for conversion
products or fabrication), with the source line for manual review."""
import json, re, sys
lib, scan = sys.argv[1], sys.argv[2]
kb = " ".join(json.loads(l).get("text", "") for l in open(scan))
kbn = set(re.findall(r"\d+(?:\.\d+)?", re.sub(r"(?<=\d),(?=\d)", "", kb)))
skip = re.compile(r"^\s*(use |#\[cfg|#\[test|fn |assert|let |//!)")
found, missing = 0, []
for i, line in enumerate(open(lib), 1):
    if skip.search(line) or "sysml::requirement(id" in line: continue
    for n in re.findall(r"(?<![A-Za-z_])\d+(?:\.\d+)?(?:e[+-]?\d+)?", re.sub(r"(?<=\d)[,_](?=\d)", "", line)):
        v = n.rstrip("0").rstrip(".") if "." in n else n
        if n in kbn or v in kbn or v in ("0", "1"): found += 1
        else: missing.append((i, n, line.strip()[:110]))
print(f"numbers in KB: {found} | not literally in KB: {len(missing)}")
for m in missing: print(f"  L{m[0]:4d} {m[1]:>12s} | {m[2]}")
