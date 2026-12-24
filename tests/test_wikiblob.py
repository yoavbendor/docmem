"""Wiki passages and images as blob links: what a link names must make the indexed text again, or say so."""

import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading

import pytest

pytest.importorskip("nanolance")

from docmem import scan, wikiblob
from docmem.extract import RENDERERS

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


def _rows(page=PAGE, extractor="wikiplain/3", title=TITLE):
    raw = page.encode()
    md = RENDERERS[extractor](title, page)[0].encode()
    doc = {"uri": "https://en.wikipedia.org/w/index.php?oldid=7", "sha256": "", "title": title, "extractor": extractor}
    passages = [r for r in scan.scan_bytes(md, doc, title, 40, 80, links=[]) if r["type"] == "passage"]
    for i, p in enumerate(passages):
        p["id"] = str(i)
    return raw, passages, wikiblob.passage_rows(raw, 7, title, extractor, passages)


@pytest.mark.parametrize("extractor", ["wikiplain/1", "wikiplain/2", "wikiplain/3"])
def test_each_passage_comes_back_from_its_raw_section(extractor):
    raw, passages, rows = _rows(extractor=extractor)
    assert len(passages) >= 3
    for p, r in zip(passages, rows):
        data = raw[r["position"]:r["position"] + r["length"]]
        assert wikiblob.passage_text(data, r) == (p["text"], "ok")
        assert len(data) < len(raw)  # a section, not the page


def test_markup_across_a_section_border_links_the_whole_page():
    page = "Lead.\n\n{{hidden|\n== Inside ==\nnot shown}}\n\n== After ==\nShown text.\n"
    raw, passages, rows = _rows(page)
    assert passages
    for p, r in zip(passages, rows):
        assert wikiblob.passage_text(raw[r["position"]:r["position"] + r["length"]], r) == (p["text"], "ok")


def test_changed_bytes_or_cleaning_are_never_ok(monkeypatch):
    raw, _, rows = _rows()
    r = next(r for r in rows if "limits" in r["path"])
    data = raw[r["position"]:r["position"] + r["length"]]
    assert wikiblob.passage_text(data.replace(b"24", b"99"), r) == ("", "changed")
    old = RENDERERS["wikiplain/3"]
    monkeypatch.setitem(RENDERERS, "wikiplain/3", lambda t, w: (old(t, w)[0].replace("limit", "Limit"), []))
    wikiblob.clean_section.cache_clear()
    assert wikiblob.passage_text(data, r) == ("", "changed")
    wikiblob.clean_section.cache_clear()


def test_images_of_links_galleries_and_infoboxes():
    found = [(x["file"], x["caption"], x["path"]) for x in wikiblob.images(PAGE.encode(), TITLE)]
    assert found == [
        ("Lead one.png", "The rotor wheel, new type", "Pumpe"),
        ("Größe pump.jpg", "A big pump", "Pumpe"),
        ("Bare.svg", "", "Pumpe"),
        ("Tiny.gif", "", "Pumpe › Gallery"),
        ("One.jpg", "First stage", "Pumpe › Gallery"),
        ("Two+b c.jpg", "", "Pumpe › Gallery"),
    ]
    assert wikiblob.images(PAGE.encode(), TITLE)[0]["alt"] == "Side view"


def test_image_details_ask_50_at_a_time_and_undo_renaming():
    asked = []

    def fetch(url):
        asked.append(url)
        pages = [{"title": "File:A b.jpg", "imageinfo": [{
            "url": "https://upload.example/a.jpg", "sha1": "s", "size": 3, "mime": "image/jpeg", "width": 1, "height": 2,
            "extmetadata": {"Artist": {"value": '<a href="x">Jo &amp; Co</a>'}, "LicenseShortName": {"value": "CC BY 4.0"}}}]},
            {"title": "File:Gone.jpg", "missing": True}]
        return json.dumps({"query": {"normalized": [{"from": "File:a b.jpg", "to": "File:A b.jpg"}], "pages": pages}})

    found = wikiblob.image_details([f"{i}.jpg" for i in range(51)], fetch)
    assert len(asked) == 2 and list(found) == ["a b.jpg"]
    assert (found["a b.jpg"]["author"], found["a b.jpg"]["licence"]) == ("Jo & Co", "CC BY 4.0")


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


def _read(dataset, ids):
    try:
        return wikiblob.read(dataset, ids)
    except ValueError as e:
        if "need a build with" in str(e) or "unsupported" in str(e).lower():
            pytest.skip("this nanolance is built without http")
        raise


def test_tables_hold_links_and_nanolance_reads_the_passages_back(tmp_path, server):
    raw, passages, rows = _rows()
    _Server.pages["/page"] = raw
    for r in rows:
        r.update(uri=f"{server}/page", vector=[float(r["id"] == "1"), 1.0])
    dataset = wikiblob.write(str(tmp_path / "p.lance"), rows)
    held = b"".join(f.read_bytes() for f in (tmp_path / "p.lance").rglob("*") if f.is_file())
    assert b"The limit is" not in held and f"{server}/page".encode() in held

    best = wikiblob.rows_of(dataset, nearest={"column": "vector", "q": [1.0, 1.0], "k": 1})[0]
    assert best["id"] == "1" and best["content"]["kind"] == 3 and _Server.asked == []
    assert wikiblob.passage_text(_read(dataset, [best["_rowid"]])[0], best) == (passages[1]["text"], "ok")
    found = wikiblob.rows_of(dataset)
    texts = [wikiblob.passage_text(d, r) for d, r in zip(_read(dataset, [r["_rowid"] for r in found]), found)]
    assert texts == [(p["text"], "ok") for p in passages]
    assert _Server.asked == ["/page"]  # one download for all of it


def test_a_missing_source_is_missing_and_a_failing_one_an_error(tmp_path, server):
    _, _, rows = _rows()
    rows = [{**rows[0], "uri": server + path, "vector": [1.0]} for path in ("/gone", "/broken")]
    dataset = wikiblob.write(str(tmp_path / "p.lance"), rows)
    gone, broken = wikiblob.rows_of(dataset)
    assert wikiblob.passage_text(_read(dataset, [gone["_rowid"]])[0], gone) == ("", "missing")
    with pytest.raises(ValueError, match="HTTP 500"):
        wikiblob.read(dataset, [broken["_rowid"]])
    assert wikiblob.read(dataset, []) == []


def test_an_image_link_is_the_whole_file_and_is_checked(tmp_path, server):
    picture = b"\x89PNG picture"
    _Server.pages.update({"/a.png": picture, "/b.png": b"another"})
    row = {"id": "a", "sha1": hashlib.sha1(picture).hexdigest(), "vector": [1.0]}
    dataset = wikiblob.write(str(tmp_path / "i.lance"), [{**row, "uri": f"{server}/{n}.png"} for n in "abc"])
    found = wikiblob.rows_of(dataset)
    data = _read(dataset, [r["_rowid"] for r in found])
    assert data[0] == picture
    assert [wikiblob.image_status(d, r) for d, r in zip(data, found)] == ["ok", "changed", "missing"]
