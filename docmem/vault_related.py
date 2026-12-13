"""Related sections for a vault: for each exported section, the nearest sections of other documents by meaning.

    docmem vault EXPORT_DIR VAULT_DIR --db DB --related 5 --min-sim 0.6

A section's vector is its stored centroid (``DocSection_centroid``, written by ``index --hierarchy`` or
``upgrade-hierarchy --centroids-only``); a section without one gets the normalized mean of its passages'
stored vectors. Nothing is embedded or read from a source: only vectors already in the database are used.

Neighbours are taken among the exported sections only (so every link resolves inside the vault), never from
the same document (a section's nearest neighbours are otherwise the sections next to it), at most one per
destination document, and only at cosine similarity >= ``min_sim``. These are similarity links, not links the
source made: the vault writes them in a separate ``Related:`` line under each section, never in its text.
"""

from collections import defaultdict

import numpy as np

from . import store


def _unit(v):
    v = np.asarray(v, dtype=np.float32)
    n = float(np.linalg.norm(v))
    return v / n if n > 0 else None


_CHUNK = 500  # ids per `id IN (...)` filter


def _rows(table, ids):
    """The (id, vector) rows of the given ids only: a vector table holds every project of the database."""
    ids = sorted(ids)
    for start in range(0, len(ids), _CHUNK):
        chunk = ", ".join("'" + str(i).replace("'", "''") + "'" for i in ids[start:start + _CHUNK])
        yield from table.query().where(f"id IN ({chunk})").limit(None).select(["id", "vector"]).to_list()


def section_vectors(kb, section_ids):
    """{section id: unit vector} for the given sections: the stored centroid, else the passages' mean. Only the
    rows of these sections and their passages are read."""
    want = {str(s) for s in section_ids}
    out = {}
    table = kb._vectors(store.SECTION_CENTROIDS)
    if table is not None and table.count_rows() and want:
        for r in _rows(table, want):
            sid = str(r["id"])
            if sid in want and (v := _unit(r["vector"])) is not None:
                out[sid] = v
    missing = want - set(out)
    if missing:
        sec_of = {str(p): str(s) for p, s, _, _ in kb.edges(rels=["section"]) if str(s) in missing}
        ptable = kb._vectors(store.PASSAGES)
        if sec_of and ptable is not None:
            acc = defaultdict(list)
            for r in _rows(ptable, sec_of):
                sid = sec_of.get(str(r["id"]))
                if sid:
                    acc[sid].append(np.asarray(r["vector"], dtype=np.float32))
            for sid, vs in acc.items():
                if (v := _unit(np.mean(vs, axis=0))) is not None:
                    out[sid] = v
    return out


def nearest(vectors, doc_of, k=5, min_sim=0.6, block=1024):
    """{section id: [(other section id, similarity), ...]}: up to ``k`` sections of other documents, one per
    document, most similar first, each at least ``min_sim``. ``doc_of`` maps section id to its document. The
    similarities are computed ``block`` rows at a time, so memory grows with the scope, not with its square."""
    ids = sorted(vectors)
    if len(ids) < 2 or k < 1:
        return {}
    m = np.stack([vectors[i] for i in ids])
    docs = [doc_of.get(i) for i in ids]
    out = {}
    for start in range(0, len(ids), block):
        sims = m[start:start + block] @ m.T
        for off, row_sims in enumerate(sims):
            row = start + off
            picked, seen_docs = [], {docs[row]}
            for col in np.argsort(-row_sims):
                s = float(row_sims[col])
                if s < min_sim or len(picked) >= k:
                    break
                if docs[col] in seen_docs:
                    continue
                seen_docs.add(docs[col])
                picked.append((ids[col], round(s, 3)))
            if picked:
                out[ids[row]] = picked
    return out


def related_for_export(kb, sections, k=5, min_sim=0.6):
    """Related sections for an export's sections ({uri: [section records]}), sections with text only."""
    doc_of = {s["section_id"]: uri for uri, ss in sections.items() for s in ss
              if s.get("status") == "ok" and s.get("text", "").strip()}
    return nearest(section_vectors(kb, doc_of), doc_of, k=k, min_sim=min_sim)
