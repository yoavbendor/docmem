"""Images of Markdown files and wiki pages: which ones a page shows, in the index with it, found and read back."""

import asyncio
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
import urllib.error

import pytest

pytest.importorskip("nanolance")

from docmem import images, index, scan, store
import test_passage_table

open_kb = test_passage_table.open_kb

PAGE = """{{Infobox machine|image = Größe pump.jpg|caption = A ''big'' [[pump]]|image2 = Bare.svg}}
'''Pumpe''' – a [[machine]] of 5 °C.<ref>Smith</ref>
[[File:Lead one.png|thumb|upright=1.2|alt=Side view|The [[rotor|rotor{{nbsp}}wheel]], {{nowrap|new}} type<ref>x</ref>]]

== Größe & limits ==
The limit is {{convert|24|V}}.<ref name=a>Jones</ref>

=== Empty ===

== References ==
{{reflist}}

=== Below references ===
Not kept.

== Gallery ==
Seen from [[File:Tiny.gif|20px]] here.
<gallery>
File:One.jpg|First ''stage''
two%2Bb_c.jpg
</gallery>
"""
TITLE = "Pumpe"


def test_images_of_links_galleries_and_infoboxes():
    found = [(x["file"], x["caption"], x["path"]) for x in images.wiki_images(PAGE.encode(), TITLE)]
    assert found == [
        ("Lead one.png", "The rotor wheel, new type", "Pumpe"),
        ("Größe pump.jpg", "A big pump", "Pumpe"),
        ("Bare.svg", "", "Pumpe"),
        ("Tiny.gif", "", "Pumpe › Gallery"),
        ("One.jpg", "First stage", "Pumpe › Gallery"),
        ("Two+b c.jpg", "", "Pumpe › Gallery"),
    ]
    assert images.wiki_images(PAGE.encode(), TITLE)[0]["alt"] == "Side view"


def test_image_details_ask_50_at_a_time_and_undo_renaming():
    asked = []

    def fetch(url):
        asked.append(url)
        pages = [{"title": "File:A b.jpg", "imageinfo": [{
            "url": "https://upload.example/a.jpg?utm_source=x", "sha1": "s", "size": 3, "mime": "image/jpeg", "width": 1, "height": 2,
            "extmetadata": {"Artist": {"value": '<a href="x">Jo &amp; Co</a>'}, "LicenseShortName": {"value": "CC BY 4.0"}}}]},
            {"title": "File:Gone.jpg", "missing": True}]
        return json.dumps({"query": {"normalized": [{"from": "File:a b.jpg", "to": "File:A b.jpg"}], "pages": pages}})

    found = images.image_details([f"{i}.jpg" for i in range(51)], fetch)
    assert len(asked) == 2 and list(found) == ["a b.jpg"]
    assert (found["a b.jpg"]["author"], found["a b.jpg"]["licence"]) == ("Jo & Co", "CC BY 4.0")
    assert (found["a b.jpg"]["source"], found["a b.jpg"]["hash"]) == ("https://upload.example/a.jpg", "sha1:s")
    for reply in (None, b"<html>busy", b'{"error": {"code": "ratelimited"}}'):
        with pytest.raises(OSError, match="no image details"):
            images.image_details(["x.jpg"], lambda url: reply)


class _Server(BaseHTTPRequestHandler):
    """A wiki as Wikipedia behaves: the whole page whatever range is asked for, 404 for a page it does not have."""

    pages: dict = {}
    asked: list = []

    def do_GET(self):
        self.asked.append(self.path)
        body = self.pages.get(self.path)
        self.send_response(500 if self.path == "/broken" else 404 if body is None else 200)
        self.send_header("Content-Length", str(len(body or b"")))
        self.end_headers()
        self.wfile.write(body or b"")

    def log_message(self, *args):
        pass


@pytest.fixture
def server(monkeypatch):
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    monkeypatch.setattr(_Server, "pages", {})
    monkeypatch.setattr(_Server, "asked", [])
    web = ThreadingHTTPServer(("127.0.0.1", 0), _Server)
    threading.Thread(target=web.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{web.server_port}"
    web.shutdown()
    web.server_close()


def _scan(root, *extra):
    out = [{"type": "scan_start", "protocol": 1}]
    files = sorted(root.glob("*.md"))
    for f in files:
        out += scan.scan_file(f, 180, 320)
    return [json.dumps(r) for r in [*out, *extra, {"type": "scan_end", "roots": [root.as_uri()],
                                                   "uris": [f.as_uri() for f in files]}]]


def _index(db, lines, *options):
    a = index.parser().parse_args(["--db", str(db), "--no-enrich", "--no-ontology", *options])
    return asyncio.run(index.run(lines, a))


def _held():
    return {(x["path"], x["file"]): x for x in store.kb_()._nodes_where(types=["DocImage"])}


@pytest.fixture
def docs(tmp_path, open_kb):
    root = tmp_path / "docs"
    (root / "pics").mkdir(parents=True)
    (root / "pics" / "a pump.png").write_bytes(b"pump")
    (root / "pics" / "b(1).svg").write_bytes(b"valve")
    (root / "a.md").write_text("""# Größe
![The main pump](pics/a%20pump.png "Pump, seen from the left")

```
![not shown](pics/a%20pump.png)
```
## Valves
Some text about valves. ![Relief valve](pics/b(1).svg) and <img src='pics/a%20pump.png' alt="Again">
![gone](pics/none.png) ![far](https://example.org/x/far.jpg?w=1) ![no picture](a.md) ![badge](https://example.org/badge)
""", encoding="utf-8")
    open_kb()
    return root


def test_the_images_of_a_markdown_file(docs):
    data = (docs / "a.md").read_bytes()
    found = [r for r in scan.scan_file(docs / "a.md", 180, 320) if r["type"] == "image"]
    assert [(r["path"], r["line"], r["file"], r["caption"], r["alt"], r["mime"]) for r in found] == [
        (["Größe"], 2, "a pump.png", "Pump, seen from the left", "The main pump", "image/png"),
        (["Größe", "Valves"], 8, "b(1).svg", "", "Relief valve", "image/svg+xml"),
        (["Größe", "Valves"], 8, "a pump.png", "", "Again", "image/png"),
        (["Größe", "Valves"], 9, "far.jpg", "", "far", "image/jpeg")]
    assert found[0]["hash"] == "sha256:" + hashlib.sha256(b"pump").hexdigest() and "hash" not in found[3]
    offsets = [r["offset"] for r in images.markdown_images(data, (docs / "a.md").as_uri())]
    assert data[offsets[1]:].startswith(b"![Relief")


def test_images_follow_their_document_through_the_index(docs, tmp_path):
    db = tmp_path / "kb"
    assert _index(db, _scan(docs))["images_embedded"] == 4
    assert _index(db, _scan(docs))["images_embedded"] == 0

    # only the picture changes: no document does, and the row takes the new hash without a new vector
    (docs / "pics" / "a pump.png").write_bytes(b"new pump")
    st = _index(db, _scan(docs))
    assert st["docs_unchanged"] == 1 and not st.get("images_embedded")
    assert {x["hash"] for x in _held().values() if x["file"] == "a pump.png"} == {
        "sha256:" + hashlib.sha256(b"new pump").hexdigest()}

    text = (docs / "a.md").read_text(encoding="utf-8")
    (docs / "a.md").write_text(text.replace("Relief valve", "Safety valve").replace("![far]", "[far]"), encoding="utf-8")
    st = _index(db, _scan(docs))
    assert (st["images_embedded"], st["images_deleted"]) == (1, 1)
    assert _held()["Größe › Valves", "b(1).svg"]["alt"] == "Safety valve" and len(_held()) == 3

    (docs / "a.md").unlink()
    _index(db, _scan(docs), "--prune")
    assert _held() == {}


def test_a_scan_that_did_not_look_for_images_leaves_them(docs, tmp_path):
    lines = _scan(docs)
    _index(tmp_path / "kb", lines)
    blind = [r for r in map(json.loads, lines) if r["type"] != "image"]
    del blind[1]["images"]
    _index(tmp_path / "kb", [json.dumps(r) for r in blind], "--force")
    assert len(_held()) == 4
    blind[1]["images"] = 0  # it looked and there are none
    _index(tmp_path / "kb", [json.dumps(r) for r in blind])
    assert _held() == {}


def test_a_document_twice_in_a_stream_ends_as_its_last_version(docs, tmp_path):
    lines = _scan(docs)
    second = [r for r in map(json.loads, lines[1:-1]) if r["type"] != "image"]
    second[0] |= {"images": 0, "sha256": "other"}
    _index(tmp_path / "kb", [*lines[:-1], *map(json.dumps, second), lines[-1]])
    assert _held() == {}


def test_an_interrupted_run_is_put_right(docs, tmp_path, monkeypatch):
    lines, write = _scan(docs), index.write
    seen = []

    async def cut(*args, **kwargs):
        await write(*args, **kwargs)
        seen.append(1)
        raise KeyboardInterrupt

    monkeypatch.setattr(index, "write", cut)
    with pytest.raises(KeyboardInterrupt):
        _index(tmp_path / "kb", lines)
    monkeypatch.setattr(index, "write", write)
    asyncio.run(store.kb_().delete_nodes([next(iter(_held().values()))["id"]]))
    assert len(_held()) == 3
    _index(tmp_path / "kb", lines)
    assert seen and len(_held()) == 4


def test_find_gives_each_picture_once_and_read_checks_it(docs, tmp_path):
    _index(tmp_path / "kb", _scan(docs))
    kb = store.kb_()
    found = {x["file"]: x for x in asyncio.run(images.find(kb, "Größe Pump, seen from the left", 5))}
    assert sorted(found) == ["a pump.png", "b(1).svg", "far.jpg"] and len(found["a pump.png"]["also"]) == 1
    assert images.read(kb, found["a pump.png"]) == (b"pump", "ok")
    assert kb.linked_bytes("DocImage", found["a pump.png"]["id"], by="id") == b"pump"
    (docs / "pics" / "a pump.png").write_bytes(b"other")
    assert images.read(kb, found["a pump.png"]) == (b"", "changed")
    (docs / "pics" / "a pump.png").unlink()
    assert images.read(kb, found["a pump.png"]) == (b"", "missing")


def test_images_do_not_show_up_among_passages(docs, tmp_path):
    _index(tmp_path / "kb", _scan(docs))
    hits = asyncio.run(store.kb_().search(store.PASSAGES, query_text="Pump, seen from the left", limit=50, nodes=True))
    assert hits and {h.payload["type"] for h in hits} == {"DocPassage"}


def _web_images(server, *names, digest=""):
    doc = {"type": "doc", "uri": "https://wiki.example/w/index.php?oldid=1", "title": "Pumps", "sha256": "x", "size": 1,
           "mtime": 0, "extractor": "wikiplain/3", "images": len(names)}
    rows = [{"type": "image", "uri": doc["uri"], "path": ["Pumps"], "source": f"{server}/{n}", "file": n, "caption": n,
             "hash": digest} for n in names]
    end = {"type": "end", "uri": doc["uri"]}
    return [json.dumps(r) for r in [{"type": "scan_start", "protocol": 1}, doc, *rows, end]]


def test_web_images_are_read_when_asked_and_checked(tmp_path, server, monkeypatch, open_kb):
    picture = b"\x89PNG picture"
    _Server.pages.update({"/a.png": picture, "/b.png": b"another"})
    open_kb()
    _index(tmp_path / "kb", _web_images(server, "a.png", "b.png", "c.png",
                                        digest="sha1:" + hashlib.sha1(picture).hexdigest()))
    assert _Server.asked == []  # indexing downloads nothing
    kb, held = store.kb_(), {x["file"]: x for x in _held().values()}
    assert images.read(kb, held["a.png"]) == (picture, "ok")
    assert images.read(kb, held["b.png"]) == (b"", "changed")
    assert images.read(kb, held["c.png"]) == (b"", "missing")
    assert images.read(kb, {**held["a.png"], "hash": ""}) == (picture, "unverified")

    # a nanolance without http: docmem's own download
    monkeypatch.setattr(kb, "linked_bytes", lambda *a, **k: (_ for _ in ()).throw(NotImplementedError("no libcurl")))
    assert images.read(kb, held["a.png"]) == (picture, "ok")


def test_a_failing_server_is_an_error_and_not_a_missing_image(tmp_path, server, open_kb):
    open_kb()
    _index(tmp_path / "kb", _web_images(server, "broken"))
    with pytest.raises(urllib.error.HTTPError):
        images.read(store.kb_(), next(iter(_held().values())))


def test_the_command_searches_and_saves(docs, tmp_path, capsys, server):
    db = tmp_path / "kb"
    _index(db, _scan(docs, *map(json.loads, _web_images(server, "broken")[1:])))
    _index(db, _web_images(server, "broken"))
    capsys.readouterr()
    images.main(["--db", str(db), "-n", "9", "--save", str(tmp_path / "out"), "--json", "main", "pump"])
    found = {x["file"]: x for x in json.loads(capsys.readouterr().out)}
    assert found["a pump.png"]["status"] == "ok"
    assert open(found["a pump.png"]["saved"], "rb").read() == b"pump"
    assert found["broken"]["status"].startswith("unavailable") and "saved" not in found["broken"]
    images.main(["--db", str(db), "relief", "valve"])
    assert "Relief valve" in capsys.readouterr().out


def test_wikipedia_is_asked_once_about_a_file(tmp_path):
    asked = []

    def fetch(url):
        asked.append(url)
        return json.dumps({"query": {"pages": [{"title": "File:One.jpg", "imageinfo": [{
            "url": "https://u/One.jpg", "sha1": "s", "size": 3, "mime": "image/jpeg", "width": 1, "height": 2}]}]}})

    first = images.WikiImages(tmp_path / "i.json", fetch).records(PAGE.encode(), TITLE)
    assert [(r["file"], r["path"], r["source"]) for r in first] == [("One.jpg", ["Pumpe", "Gallery"], "https://u/One.jpg")]
    assert images.WikiImages(tmp_path / "i.json", fetch).records(PAGE.encode(), TITLE) == first and len(asked) == 1


def test_scan_wiki_reports_images_or_says_it_did_not_look(capsys):
    from io import StringIO

    from docmem import scan_wiki

    rec = {"title": TITLE, "text": PAGE, "revid": 1, "page_id": 2, "mtime": 0}

    def busy(url):
        raise urllib.error.URLError("busy")

    def lines(wiki):
        out = StringIO()
        scan_wiki.emit(out, rec, 180, 320, extractor="wikiplain/3", images=wiki)
        return [json.loads(line) for line in out.getvalue().splitlines()]

    wiki = images.WikiImages()
    wiki.known = dict.fromkeys((x["file"] for x in images.wiki_images(PAGE.encode(), TITLE)), None)
    wiki.known["One.jpg"] = {"source": "https://u/One.jpg", "hash": "sha1:s", "size": 3}
    got = lines(wiki)
    assert got[0]["images"] == 1 and got[-2]["type"] == "image" and "offset" not in got[-2]
    for blind in (lines(None), lines(images.WikiImages(fetch=busy))):
        assert "images" not in blind[0] and all(r["type"] != "image" for r in blind)
    assert "no images of 'Pumpe'" in capsys.readouterr().err


def test_a_busy_server_is_asked_about_one_picture_only(tmp_path, open_kb, monkeypatch, capsys):
    open_kb()
    _index(tmp_path / "kb", _web_images("https://pics.example", "a.png", "b.png", "c.png"))
    capsys.readouterr()
    asked = []

    def busy(kb, x):
        asked.append(x["file"])
        raise urllib.error.HTTPError(x["source"], 429, "Too many requests", {}, None)

    monkeypatch.setattr(images, "read", busy)
    images.main(["--db", str(tmp_path / "kb"), "--save", str(tmp_path / "out"), "--json", "a"])
    found = json.loads(capsys.readouterr().out)
    assert len(asked) == 1 and len(found) == 3
    assert all(x["status"].startswith("unavailable: HTTP Error 429") for x in found)
