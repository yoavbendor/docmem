#!/usr/bin/env python3
"""Time docmem's store without a real embedding model: how long the tables take, not the model.

    python tools/bench_store.py [--docs 400] [--passages 50] [--work DIR]

Writes markdown files, indexes them, indexes again with nothing changed and with 1 in 50 files changed, then times
what questions do. Every vector is a hash of its text, so results are the same from run to run and between versions.
"""

import argparse
import asyncio
import hashlib
import json
from pathlib import Path
import random
import shutil
import statistics
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402

from docmem import ask, index, kb, scan, sources, store  # noqa: E402

DIMS = 384
WORDS = ("pump valve engine sensor torque voltage limit pressure stage module rocket lander orbit thermal shield "
         "hatch cabin crew guidance computer memory display signal cable tank oxygen hydrogen nozzle bolt panel").split()


class HashEmbedder:
    dims = DIMS

    def embed(self, texts, batch_size=None):
        out = []
        for t in texts:
            seed = int.from_bytes(hashlib.sha256(t.encode()).digest()[:8], "little")
            out.append(np.random.default_rng(seed).standard_normal(DIMS, dtype=np.float32))
        return out


def write_doc(path: Path, n: int, passages: int, version: int = 0) -> None:
    r = random.Random(n)
    parts = [f"# Unit {n}\n"]
    for i in range(passages):
        if i % 5 == 0:
            parts.append(f"## Part {i // 5} of unit {n}\n")
        words = " ".join(r.choice(WORDS) for _ in range(150))
        parts.append(f"Item {n}-{i} rev {version if i == 3 else 0}: {words}. See [[unit {r.randrange(400)}]].\n")
    path.write_text("\n".join(parts), encoding="utf-8")


def scanned(root: Path, out: Path) -> None:
    with out.open("w", encoding="utf-8") as f:
        stdout, sys.stdout = sys.stdout, f
        try:
            scan.main([str(root)])
        finally:
            sys.stdout = stdout


def indexed(db: Path, stream: Path) -> dict:
    a = index.parser().parse_args(["--db", str(db), "--no-enrich", "--no-ontology"])
    stdout, sys.stdout = sys.stdout, sys.stderr
    try:
        with stream.open(encoding="utf-8") as lines:
            return asyncio.run(index.run(lines, a))
    finally:
        sys.stdout = stdout


def timed(label: str, fn, times: int = 20) -> None:
    took = []
    for i in range(times):
        t = time.perf_counter()
        fn(i)
        took.append((time.perf_counter() - t) * 1000)
    print(f"{label:52} {statistics.median(took):9.2f} ms   (worst {max(took):.1f})", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--docs", type=int, default=400)
    ap.add_argument("--passages", type=int, default=50)
    ap.add_argument("--work", type=Path)
    a = ap.parse_args()
    work = Path(tempfile.mkdtemp(prefix="bench-store-", dir=a.work))
    try:
        docs, db, stream = work / "docs", work / "kb", work / "scan.jsonl"
        docs.mkdir()
        for n in range(a.docs):
            write_doc(docs / f"unit-{n}.md", n, a.passages)
        kb.Embedder = lambda *_, **__: HashEmbedder()
        store.configure(db, "openai:hash", DIMS, create=True)
        graph = store.kb_()

        def step(label):
            scanned(docs, stream)
            st = indexed(db, stream)
            print(f"{label:52} {st['store_seconds']:9.2f} s    ({st['seconds']} s with planning, keywords and hashing)",
                  flush=True)

        step(f"index {a.docs} files")
        step("index again, nothing changed")
        for n in range(0, a.docs, 50):
            write_doc(docs / f"unit-{n}.md", n, a.passages, version=1)
        step("index again, 1 file in 50 changed")

        size = sum(f.stat().st_size for f in (db / "store").rglob("*") if f.is_file())
        graph.compact()
        small = sum(f.stat().st_size for f in (db / "store").rglob("*") if f.is_file())
        print(f"{'store on disk':52} {size / 1e6:9.1f} MB   ({small / 1e6:.1f} MB compacted)")
        passages = graph.count_nodes("DocPassage")
        print(f"{'passages':52} {passages:9}")

        run = asyncio.run
        uris = [(docs / f"unit-{n}.md").resolve().as_uri() for n in range(a.docs)]
        some = [r["id"] for u in uris[:4] for r in run(store.nodes_of(graph, "DocPassage", [u]))]
        sections = [r["id"] for r in run(store.nodes_of(graph, "DocSection", uris[:20]))]
        run(ask.retrieve("warm up", 10, 10))
        timed("question: nearest 10 passages", lambda i: run(ask.retrieve(f"question {i}", 10, 10)))
        timed("question: nearest 100 passages", lambda i: run(ask.retrieve(f"question {i}", 100, 100)))
        timed("look up 100 passages by id", lambda i: run(graph.get_nodes(some[i:i + 100])))
        timed("look up 50 sections by id", lambda i: run(graph.get_nodes(sections[i:i + 50])))
        timed("all passages of one file", lambda i: run(store.nodes_of(graph, "DocPassage", [uris[i]])))
        timed("vectors of 100 passages", lambda i: run(graph.retrieve(store.PASSAGES, some[i:i + 100], True)))
        timed("passages of 20 sections (edges)", lambda i: graph.edges(rels=["section"], dst=sections[i:i + 20],
                                                                       src_type="DocPassage"))
        timed("every passage vector", lambda i: graph.all_vectors(store.PASSAGES), 3)
        hits = run(ask.retrieve("read", 100, 100))[0]

        def read(i):
            sources.clear_read_cache()
            assert all(ask.span(h, h["offset"], h["length"], h["sha256"])[1] == "ok" for h in hits)

        timed("read 100 passages from their files", read)
        digest = hashlib.sha256(json.dumps([[h["sha256"], h["distance"]] for q in range(20) for h in
                                            run(ask.retrieve(f"check {q}", 20, 20))[0]]).encode()).hexdigest()
        print(f"{'results of 20 questions (compare versions)':52} {digest[:16]}")
    finally:
        shutil.rmtree(work)


if __name__ == "__main__":
    main()
