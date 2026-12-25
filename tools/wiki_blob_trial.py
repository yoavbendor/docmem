#!/usr/bin/env python3
"""Wikipedia through Lance blob links: the passages and images of a docmem index, read back and searched.

    python tools/wiki_blob_trial.py --work DIR fetch      # the listed articles, at one pinned revision each, and
                                                          # where their images are (slow: see below)
    docmem index --db DIR/kb --no-enrich DIR/scan.jsonl
    python tools/wiki_blob_trial.py --work DIR text       # read every passage back from Wikipedia
    python tools/wiki_blob_trial.py --work DIR images     # search the images, and read some back

Requests go one at a time, and wait as long as Wikipedia asks. Its API may ask for about a minute per 50 images from a
shared address; ``fetch`` keeps what it has, so it can be stopped and run again.
"""

import argparse
import asyncio
from collections import Counter
import json
from pathlib import Path
import sys
import time
import urllib.error
import urllib.request
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from docmem import images, scan_wiki, sources, store  # noqa: E402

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
    raw = {}
    for page in pages(work):
        path = work / "raw" / f"{page['revid']}.wiki"
        if not path.exists():
            path.write_bytes(patient(sources.wikipedia_raw_url(f"https://en.wikipedia.org/w/index.php?oldid={page['revid']}")))
            time.sleep(1)
        raw[page["revid"]] = path.read_bytes()
    wiki = images.WikiImages(work / "images.json", patient)
    wiki.ask(x["file"] for page in pages(work) for x in images.wiki_images(raw[page["revid"]], page["title"]))
    uris = []
    with (work / "scan.jsonl").open("w", encoding="utf-8") as out:
        out.write(json.dumps({"type": "scan_start", "protocol": 1}) + "\n")
        for page in pages(work):
            uris.append(scan_wiki.emit(out, {**page, "text": raw[page["revid"]].decode("utf-8"), "mtime": 0}, 180, 320,
                                       extractor=EXTRACTOR, images=wiki))
        out.write(json.dumps({"type": "scan_end", "roots": [], "uris": uris}) + "\n")
    print(f"{len(uris)} articles in {work / 'scan.jsonl'}")


def text(work: Path) -> None:
    downloads, original = [], sources.fetch
    sources.fetch = lambda url, **k: downloads.append(url) or original(url, **k)
    found, start = store.kb_()._nodes_where(types=["DocPassage"]), time.time()
    status = Counter(sources.read_span(p["name"], p["offset"], p["length"], p["sha256"], p["extractor"], p["doc_sha256"],
                                       p["path"].split(" › ")[0])[1] for p in sorted(found, key=lambda p: p["name"]))
    print(f"{len(found)} passages of {len({p['name'] for p in found})} pages: {dict(status)}, {time.time() - start:.0f} s; "
          f"{len(downloads)} pages not through the link but by docmem's own download")


def pictures(work: Path) -> None:
    kb = store.kb_()
    rows = kb._nodes_where(types=["DocImage"])
    print(f"{len(rows)} uses of {len({r['source'] for r in rows})} images, {sum(not r['caption'] for r in rows)} without a "
          f"caption, {sum(not r['licence'] for r in rows)} without a licence; the table is "
          f"{size_mb(Path(kb._path(store.IMAGES)))} MB, what it links to "
          f"{sum({r['source']: r['size'] for r in rows}.values()) / 1e6:.0f} MB")
    places, seconds = [], []
    lines = (ROOT / "examples" / "apollo_image_questions.jsonl").read_text(encoding="utf-8").splitlines()
    for q in map(json.loads, lines):
        start = time.time()
        files = [x["file"] for x in asyncio.run(images.find(kb, q["question"]))]
        seconds.append(time.time() - start)
        place = next((i for i, f in enumerate(files, 1) if f in q["files"]), 0)
        places.append(place)
        print(f"  {q['id']} {place or '-'} {q['question']}" + ("" if place else f"  [got: {files[0]}; {files[1]}]"))
    print(f"right image first: {places.count(1)}, in the first 5: {sum(p > 0 for p in places)}, of {len(places)}; "
          f"{sorted(seconds)[len(seconds) // 2] * 1000:.0f} ms a search")
    some = {r["mime"] + str(i % 3): r for i, r in enumerate(rows) if r["size"] < 500_000}
    for r in some.values():
        try:
            data, status = images.read(kb, r)
        except OSError as e:  # the image server refuses busy addresses for minutes
            print(f"  stopped: {e}")
            break
        print(f"  read {r['file'][:60]}: {status}, {len(data)} bytes, {r['licence']}")
        time.sleep(2)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--titles", type=Path, default=ROOT / "examples" / "apollo_titles.txt")
    ap.add_argument("step", choices=["fetch", "text", "images"])
    a = ap.parse_args()
    if a.step == "fetch":
        fetch(a.work, a.titles)
    else:
        store.configure(a.work / "kb")
        {"text": text, "images": pictures}[a.step](a.work)


if __name__ == "__main__":
    main()
