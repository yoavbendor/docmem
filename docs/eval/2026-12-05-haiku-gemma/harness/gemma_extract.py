"""Run docmem's own next-fact extractor (_extract_facts_from_section) on selected sections,
logging raw LLM output, verified + rejected facts (with reasons), timings and measurement coverage."""
import asyncio, json, sys, time
from pathlib import Path
from docmem import store, facts, sources
from docmem.llm import open_chat

class LoggingChat:
    def __init__(self, inner): self.inner, self.calls = inner, []
    def complete(self, system, user, max_tokens=None, **kw):
        t = time.perf_counter(); out = self.inner.complete(system, user, max_tokens=max_tokens, **kw)
        self.calls.append({"secs": round(time.perf_counter()-t,1), "user_chars": len(user), "raw": out}); return out

async def main(db, scope, paths_file, out):
    db = Path(db); store.configure(db); sources.enable_disk_cache(db); kb = store.kb_()
    want = [l.strip() for l in open(paths_file) if l.strip()]
    sc = facts.load_scope(db, scope)
    title = {d["doc_id"]: d["title"] for d in sc["documents"]}
    e = kb.edges(rels=["doc"], dst=list(title))
    s2d = {str(s): str(f) for s,f,_,_ in e}
    nodes = {str(n["id"]): store.node_props(n) for n in await kb.get_nodes(list(s2d))}
    by_path = {}
    for sid, n in nodes.items(): by_path.setdefault(n.get("path"), sid)
    chat = LoggingChat(open_chat())
    results = []
    for path in want:
        sid = by_path.get(path)
        if not sid: print("MISSING", path); continue
        pids = [str(p) for p,_,_,_ in kb.edges(rels=["section"], dst=[sid], src_type="DocPassage")]
        pn = sorted([store.node_props(n) for n in await kb.get_nodes(pids)], key=lambda n: int(n.get("offset") or 0))
        passages = []
        for p in pn:
            text, st = sources.read_span(p["name"], int(p["offset"]), int(p["length"]), p.get("sha256") or None,
                                         extractor=p.get("extractor") or None, doc_sha256=p.get("doc_sha256") or None, title=title[s2d[sid]])
            if st == "ok": passages.append({"id": str(p["id"]), "uri": p["name"], "offset": int(p["offset"]), "length": int(p["length"]), "line": int(p.get("line") or 0), "sha256": p.get("sha256",""), "text": text})
        chat.calls = []
        t = time.perf_counter()
        v, r = facts._extract_facts_from_section(chat, doc_title=title[s2d[sid]], section_path=path, passages=passages)
        secs = round(time.perf_counter()-t,1)
        text = "\n\n".join(p["text"] for p in passages)
        missing = facts._uncovered_measurements(text, v)
        meas = len(list(facts._MEASUREMENT_RE.finditer(text)))
        rec = {"path": path, "passages": len(passages), "chars": len(text), "secs": secs, "llm_calls": len(chat.calls),
               "verified": v, "rejected": r, "measurements_in_text": meas, "uncovered_measurements": missing, "raw": chat.calls, "text": text}
        results.append(rec)
        print(f"{secs:7.1f}s calls={len(chat.calls)} verified={len(v)} rejected={len(r)} meas={meas} uncovered={len(missing)} | {path}", flush=True)
        Path(out).write_text(json.dumps(results, ensure_ascii=False, indent=1))
asyncio.run(main(*sys.argv[1:5]))
