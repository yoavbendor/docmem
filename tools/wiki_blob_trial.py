#!/usr/bin/env python3
"""Trial: Wikipedia passages and images as Lance blob.v2 links (docmem.wikiblob), compared with the docmem index.

    python tools/wiki_blob_trial.py --work DIR fetch      # the listed articles, at one pinned revision each
    docmem index --db DIR/kb --no-enrich DIR/scan.jsonl   # today's index of the same revisions
    python tools/wiki_blob_trial.py --work DIR text       # passage links: read back, search, size
    python tools/wiki_blob_trial.py --work DIR details    # image addresses, hashes, licences (slow: see below)
    python tools/wiki_blob_trial.py --work DIR images     # image links: search and read back

Requests go one at a time, and wait as long as Wikipedia asks. Its API may ask for about a minute per 50 images from a
shared address; ``details`` keeps what it has, so it can be stopped and run again.
"""

import argparse
import asyncio
import hashlib
import json
from pathlib import Path
import shutil
import sys
import time
import urllib.error
import urllib.request
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from docmem import ask, scan_wiki, sources, store, wikiblob  # noqa: E402

API = "https://en.wikipedia.org/w/api.php"
EXTRACTOR = "wikiplain/3"


def patient(url: str) -> bytes:
    """The body of url, waiting as long as a 429 or 503 asks, again and again."""
    for _ in range(30):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": sources.user_agent()})
            with urllib.request.urlopen(request, timeout=60, context=sources.tls_context()) as reply:
                return reply.read()
        except urllib.error.HTTPError as e:
            if e.code not in (429, 503):
                raise
            asked = e.headers.get("Retry-After") or ""
            time.sleep((int(asked) if asked.isdigit() else 15) + 3)
    raise SystemExit("Wikipedia still refuses; run this again later")


def pages(work: Path) -> list[dict]:
    found = json.loads((work / "pages.json").read_text(encoding="utf-8"))["query"]["pages"]
    return [{"title": p["title"], "page_id": p["pageid"], "revid": p["revisions"][0]["revid"]}
            for p in found if "revisions" in p]


def raw_of(work: Path, page: dict) -> bytes:
    return (work / "raw" / f"{page['revid']}.wiki").read_bytes()


def size_mb(path: Path) -> float:
    return round(sum(f.stat().st_size for f in path.rglob("*") if f.is_file()) / 1e6, 2)


def fetch(work: Path, titles: Path) -> None:
    (work / "raw").mkdir(parents=True, exist_ok=True)
    if not (work / "pages.json").exists():
        names = [line.split("|")[0].strip() for line in titles.read_text(encoding="utf-8").splitlines()
                 if line.strip() and not line.startswith("#")]
        if len(names) > 50:
            raise SystemExit("at most 50 titles")
        query = {"action": "query", "titles": "|".join(names), "redirects": 1, "prop": "revisions", "rvprop": "ids",
                 "format": "json", "formatversion": 2}
        (work / "pages.json").write_bytes(patient(f"{API}?{urlencode(query)}"))
    uris = []
    with (work / "scan.jsonl").open("w", encoding="utf-8") as out:
        out.write(json.dumps({"type": "scan_start", "protocol": 1}) + "\n")
        for page in pages(work):
            path = work / "raw" / f"{page['revid']}.wiki"
            if not path.exists():
                path.write_bytes(patient(wikiblob.raw_uri(page["revid"])))
                time.sleep(1)
            uris.append(scan_wiki.emit(out, {**page, "text": raw_of(work, page).decode("utf-8"), "mtime": 0}, 180, 320,
                                       extractor=EXTRACTOR))
        out.write(json.dumps({"type": "scan_end", "roots": [], "uris": uris}) + "\n")
    print(f"{len(uris)} articles in {work / 'scan.jsonl'}")


def text(work: Path) -> None:
    kb = store.kb_()
    passages: dict[str, list] = {}
    with (work / "scan.jsonl").open(encoding="utf-8") as lines:
        for r in map(json.loads, lines):
            if r["type"] == "passage":
                passages.setdefault(r["uri"], []).append(r)
    nodes = asyncio.run(store.nodes_of(kb, "DocPassage", list(passages)))
    ids = {(n["name"], n["offset"]): n["id"] for n in map(store.node_props, nodes)}
    vectors, texts, rows = kb.all_vectors(store.PASSAGES), {}, []
    for page in pages(work):
        found = passages.get(f"https://en.wikipedia.org/w/index.php?oldid={page['revid']}", [])
        for p in found:
            p["id"] = ids[p["uri"], p["offset"]]
            texts[p["id"]] = p["text"]
        rows += wikiblob.passage_rows(raw_of(work, page), page["revid"], page["title"], EXTRACTOR, found)
    for r in rows:
        r["vector"] = vectors[r["id"]]
    path = work / "wiki_passages.lance"
    shutil.rmtree(path, ignore_errors=True)  # overwriting would keep the last version's files
    table = wikiblob.write(str(path), rows)
    held = b"".join(f.read_bytes() for f in path.rglob("*") if f.is_file())
    print(f"{len(rows)} passages, {size_mb(path)} MB; with their text in the table: "
          f"{sum(t.encode()[:60] in held for t in texts.values())}")

    same, questions = 0, _questions("apollo_prose_questions.jsonl")
    for q in questions:
        now = [h["id"] for h in asyncio.run(ask.retrieve(q["question"], 10, 10))[0]]
        same += now == [r["id"] for r in _nearest(kb, table, q["question"], 10, ["id", "content"])]
    print(f"vector search: the same first 10 as docmem for {same} of {len(questions)} questions")

    rows, start = wikiblob.rows_of(table), time.time()
    read = [wikiblob.passage_text(data, r) for data, r in zip(wikiblob.read(table, [r["_rowid"] for r in rows]), rows)]
    same = sum(got == (texts[r["id"]], "ok") for got, r in zip(read, rows))
    print(f"read from Wikipedia: {same} of {len(rows)} passages identical, "
          f"{time.time() - start:.0f} s for {len({r['content']['blob_uri'] for r in rows})} pages")


def details(work: Path) -> None:
    out = work / "details.json"
    known = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
    files = [x["file"] for p in pages(work) for x in wikiblob.images(raw_of(work, p), p["title"])]
    files = [f for f in dict.fromkeys(files) if f not in known]
    for start in range(0, len(files), 50):
        known.update(wikiblob.image_details(files[start:start + 50], patient))
        out.write_text(json.dumps(known, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{len(known)} images", flush=True)
        time.sleep(10)


def images(work: Path) -> None:
    kb, known, rows = store.kb_(), json.loads((work / "details.json").read_text(encoding="utf-8")), {}
    uses = [{**x, "revid": p["revid"]} for p in pages(work) for x in wikiblob.images(raw_of(work, p), p["title"])]
    for x in uses:
        if x["file"] in known:
            key = hashlib.sha256(f"{x['revid']}|{x['path']}|{x['file']}".encode()).hexdigest()[:32]
            about = dict(known[x["file"]])
            rows.setdefault(key, {"id": key, "page": f"https://en.wikipedia.org/w/index.php?oldid={x['revid']}",
                                  "path": x["path"], "file": x["file"], "caption": x["caption"], "alt": x["alt"],
                                  "bytes": about.pop("size"), **about})
    rows = list(rows.values())
    words = [f"{r['path']}\n\n{r['caption'] or r['alt'] or r['file'].rsplit('.', 1)[0]}" for r in rows]
    for r, v in zip(rows, kb.embedder.embed(words)):
        r["vector"] = v
    path = work / "wiki_images.lance"
    shutil.rmtree(path, ignore_errors=True)  # overwriting would keep the last version's files
    table = wikiblob.write(str(path), rows)
    print(f"{len(rows)} image uses of {len(uses)} in the pages, {len({r['file'] for r in rows})} files, "
          f"{sum(not r['caption'] for r in rows)} without a caption, {sum(not r['licence'] for r in rows)} without a "
          f"licence; the table is {size_mb(path)} MB, what it links to "
          f"{sum({r['file']: r['bytes'] for r in rows}.values()) / 1e6:.0f} MB")

    places = []
    for q in _questions("apollo_image_questions.jsonl"):
        found = _nearest(kb, table, q["question"], 40, ["file", "content"])
        files = list(dict.fromkeys(r["file"] for r in found))[:5]
        place = next((i for i, f in enumerate(files, 1) if f in q["files"]), 0)
        places.append(place)
        print(f"  {q['id']} {place or '-'} {q['question']}" + ("" if place else f"  [got: {files[0]}; {files[1]}]"))
    print(f"right image first: {places.count(1)}, in the first 5: {sum(p > 0 for p in places)}, of {len(places)}")

    some = [r for r in wikiblob.rows_of(table) if r["bytes"] < 500_000]
    some = list({r["mime"] + str(i % 3): r for i, r in enumerate(some)}.values())
    for r in some:
        try:
            data = wikiblob.read(table, [r["_rowid"]])[0]
        except ValueError as e:  # the image server refuses busy addresses for minutes
            print(f"  stopped: {e}")
            break
        print(f"  read {r['file'][:60]}: {wikiblob.image_status(data, r)}, {len(data or b'')} bytes, {r['licence']}")
        time.sleep(2)


def _questions(name: str) -> list[dict]:
    return [json.loads(line) for line in (ROOT / "examples" / name).read_text(encoding="utf-8").splitlines()]


def _nearest(kb, table, question: str, k: int, columns: list[str]) -> list[dict]:
    query = {"column": "vector", "q": kb.embedder.embed([question])[0], "k": k, "metric": "cosine"}
    return wikiblob.rows_of(table, columns=columns, nearest=query)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--titles", type=Path, default=ROOT / "examples" / "apollo_titles.txt")
    ap.add_argument("step", choices=["fetch", "text", "details", "images"])
    a = ap.parse_args()
    if a.step == "fetch":
        fetch(a.work, a.titles)
    elif a.step == "details":
        details(a.work)
    else:
        store.configure(a.work / "kb")
        {"text": text, "images": images}[a.step](a.work)


if __name__ == "__main__":
    main()
