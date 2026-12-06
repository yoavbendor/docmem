"""Verify per-attribute source quotes and unit conversions in an rsysdsl lib.rs.
Usage: verify_sources.py <lib.rs> <scan.jsonl>
- quotes: every "..." on a `/// Source:` (or Provenance/rationale) line must occur in the KB text (whitespace/quote-normalised)
- conversions: `A unit = B unit2` pairs in doc comments are recomputed with standard factors (1% tolerance)"""
import json, re, sys

lib = open(sys.argv[1], encoding="utf-8").read()
norm = lambda t: re.sub(r"\s+", " ", t.replace("’", "'").replace("“", '"').replace("”", '"').replace("\\\"", '"')).strip().lower()
kb = norm(" ".join(json.loads(l).get("text", "") for l in open(sys.argv[2], encoding="utf-8")))
kb_nocomma = re.sub(r"(?<=\d),(?=\d)", "", kb)

quotes, bad = 0, []
for line in lib.splitlines():
    s = line.strip()
    if not (s.startswith("///") or "rationale(" in s):
        continue
    if "Source" not in s and "Provenance" not in s and "rationale(" not in s:
        continue
    m_r = re.search(r'rationale\("(.*)"\)', s)
    body = m_r.group(1).replace('\\"', '"') if m_r else s
    for q in re.findall(r'"([^"]{12,}?)"', body):
        q2 = norm(q).strip(" .…")
        q2 = re.sub(r"\s*(\.\.\.|…)\s*", "\u0000", q2)
        frags = [f for f in q2.split("\u0000") if len(f) >= 8]
        if not frags:
            continue
        quotes += 1
        if not all(f in kb or re.sub(r"(?<=\d),(?=\d)", "", f) in kb_nocomma for f in frags):
            bad.append(q[:110])

F = {("lb", "kg"): 0.45359237, ("lbs", "kg"): 0.45359237, ("lbf", "n"): 4.4482216, ("ft", "m"): 0.3048,
     ("in", "m"): 0.0254, ("ft/s", "m/s"): 0.3048, ("kn", "m/s"): 0.514444, ("knots", "m/s"): 0.514444,
     ("nmi", "m"): 1852.0, ("nmi", "km"): 1.852, ("bhp", "w"): 745.7, ("hp", "w"): 745.7, ("ps", "w"): 735.5,
     ("psi", "pa"): 6894.757, ("mi", "m"): 1609.344, ("kw", "w"): 1000.0, ("km", "m"): 1000.0, ("t", "kg"): 1000.0,
     ("mm", "m"): 0.001, ("cm", "m"): 0.01, ("ft3", "m3"): 0.0283168, ("lb", "t"): 0.00045359237, ("ms", "s"): 0.001,
     ("min", "s"): 60.0, ("in", "mm"): 25.4, ("short ton", "kg"): 907.18474}
num = r"(-?\d[\d,]*(?:\.\d+)?(?:e[+-]?\d+)?)"
conv_ok, conv_bad, conv_unknown = 0, [], 0
for line in lib.splitlines():
    if "///" not in line:
        continue
    for m in re.finditer(num + r"\s*([A-Za-z/0-9]+(?: ton)?)\s*(?:=|≈|->|→|is about|about|converted to|converts to|is)\s*" + num + r"\s*([A-Za-z/0-9]+)", line):
        a, ua, b, ub = m.group(1), m.group(2).lower(), m.group(3), m.group(4).lower()
        try:
            av, bv = float(a.replace(",", "")), float(b.replace(",", ""))
        except ValueError:
            continue
        f = F.get((ua, ub))
        if f is None:
            conv_unknown += 1
            continue
        if av and abs(av * f - bv) / abs(av * f) <= 0.01:
            conv_ok += 1
        else:
            conv_bad.append(m.group(0))
print(json.dumps({"quotes_checked": quotes, "quotes_not_in_kb": len(bad), "bad_quotes": bad[:15],
                  "conversions_ok": conv_ok, "conversions_wrong": conv_bad, "conversions_unrecognised": conv_unknown},
                 ensure_ascii=False, indent=1))
