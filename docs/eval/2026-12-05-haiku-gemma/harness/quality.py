"""Structural quality metrics for an rsysdsl lib.rs: provenance validity, requirement links,
hierarchy (abstract parents, specialization, composition, reuse), and instance modeling.
Usage: quality.py <lib.rs> <sections.txt (from list_sections.py)> [instance regex]"""
import json, re, sys
from collections import Counter

lib = open(sys.argv[1], encoding="utf-8").read()
sections = {l.split(" ", 1)[1].strip() for l in open(sys.argv[2], encoding="utf-8") if " " in l}
inst_re = re.compile(sys.argv[3] if len(sys.argv) > 3 else r"U-?47|U-?96|Apollo ?11|Apollo ?13", re.I)
lines = lib.splitlines()

# Collect items: attribute block + doc block preceding each `pub struct`.
items = []
for i, l in enumerate(lines):
    m = re.match(r"\s*pub struct (\w+)", l)
    if not m:
        continue
    j, attrs, docs = i - 1, [], []
    while j >= 0:
        t = lines[j].strip()
        if not t or t.endswith("{") or t.endswith("}") or t.endswith(";") or t.startswith("//!") or (t.startswith("//") and not t.startswith("///")):
            break
        (docs if t.startswith("///") else attrs).append(t)
        j -= 1
    attrs = [" ".join(reversed(attrs))]
    body = []
    k = i + 1
    if not l.rstrip().endswith("{}"):
        while k < len(lines) and not re.match(r"\s*}\s*$", lines[k]):
            body.append(lines[k]); k += 1
    items.append({"name": m.group(1), "attrs": attrs, "docs": list(reversed(docs)), "body": body})

def kind(it):
    a = " ".join(it["attrs"])
    for k in ("requirement", "interface", "port", "item", "part"):
        if f"sysml::{k}" in a:
            return k
    return "other"

parts = [it for it in items if kind(it) == "part"]
reqs = [it for it in items if kind(it) == "requirement"]
part_names = {p["name"] for p in parts}

def paths_in(text):
    out = []
    for chunk in re.split(r";|\bProvenance:|\bSource:", text):
        chunk = chunk.split("///")[0]
        # cut at "(line N)"; keep parentheses that belong to a title, such as "U-96 (1940)"
        chunk = re.split(r"\s\(line\b", chunk)[0]
        chunk = re.split(r"\.\s|\.$|:\s", chunk)[0].strip(" .\"')")
        if "›" in chunk:
            seg = [s.strip() for s in chunk.split("›")]
            out.append(" › ".join(seg))
    return out

def check_paths(paths):
    ok = [p for p in paths if p in sections]
    near = [p for p in paths if p not in sections and any(s.startswith(p) for s in sections)]
    return ok, near

prov_parts = 0; prov_paths = [];
for p in parts:
    d = " ".join(p["docs"])
    if "Provenance" in d or "Source" in d:
        prov_parts += 1
        prov_paths += paths_in(d[d.find("Provenance") if "Provenance" in d else d.find("Source"):])
ok, near = check_paths(prov_paths)

req_rat, req_paths, req_satisfied = 0, [], 0
satisfy = Counter(re.findall(r"sysml::satisfy\(req = (\w+)", lib))
for r in reqs:
    a = " ".join(r["attrs"])
    m = re.search(r'rationale\("(.*?)"\)', a)
    if m:
        req_rat += 1; req_paths += paths_in(m.group(1))
    if satisfy.get(r["name"]):
        req_satisfied += 1
rok, rnear = check_paths(req_paths)

# attributes with numeric defaults and an adjacent doc comment
attr_total = attr_doc = 0
for i, l in enumerate(lines):
    if re.search(r"sysml::attr\(.*default\s*=", l):
        attr_total += 1
        j = i - 1
        while j >= 0 and lines[j].strip().startswith("#["):
            j -= 1
        if lines[j].strip().startswith("///"):
            attr_doc += 1
tbd = len(re.findall(r"tbd_value", lib))

# hierarchy
abstract = [p["name"] for p in parts if "part(abstract)" in " ".join(p["attrs"])]
spec = Counter()
for it in items:
    for m in re.finditer(r"specializes\((\w+)\)", " ".join(it["attrs"])):
        spec[m.group(1)] += 1
usage = Counter(); usage_owner = {}
for p in parts:
    for b in p["body"]:
        m = re.match(r"\s*pub \w+: (?:\[)?(\w+)", b)
        if m and m.group(1) in part_names:
            usage[m.group(1)] += 1
reused = {k: v for k, v in usage.items() if v >= 2}
used = set(usage)
roots = [p["name"] for p in parts if p["name"] not in used and p["name"] not in abstract and p["name"] not in spec]
redefines = len(re.findall(r"redefines\s*=", lib))
inst = sorted({it["name"] for it in parts if inst_re.search(it["name"])})

print(json.dumps({
    "parts": len(parts), "abstract_parts": len(abstract), "specializations": sum(spec.values()),
    "specialized_bases": dict(spec), "part_usages": sum(usage.values()), "defs_reused_2plus": reused,
    "unused_top_level_parts": roots, "redefines": redefines, "instance_parts(boats/missions)": inst,
    "requirements": len(reqs), "reqs_with_rationale": req_rat, "reqs_satisfied": req_satisfied,
    "req_source_paths": len(req_paths), "req_paths_valid": len(rok), "req_paths_prefix_only": len(rnear),
    "req_paths_invalid": [p for p in req_paths if p not in sections and p not in rnear],
    "parts_with_provenance": prov_parts, "prov_paths": len(prov_paths), "prov_paths_valid": len(ok),
    "prov_paths_prefix_only": len(near),
    "prov_paths_invalid": [p for p in prov_paths if p not in sections and p not in near],
    "attrs_with_default": attr_total, "attrs_with_doc": attr_doc, "tbd_values": tbd,
}, ensure_ascii=False, indent=1))
