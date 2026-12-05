import asyncio, json, sys
from pathlib import Path
from docmem import store, facts
async def main(db, scope):
    store.configure(Path(db)); kb = store.kb_()
    sc = facts.load_scope(Path(db), scope)
    ids = [d["doc_id"] for d in sc["documents"]]
    e = kb.edges(rels=["doc"], dst=ids)
    sids = [str(s) for s,_,_,_ in e]
    nodes = {str(n["id"]): store.node_props(n) for n in await kb.get_nodes(sids)}
    for sid in sids:
        p = kb.edges(rels=["section"], dst=[sid], src_type="DocPassage")
        print(len(p), nodes[sid].get("path"))
asyncio.run(main(sys.argv[1], sys.argv[2]))
