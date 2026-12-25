"""The images of wiki pages as blob links: which ones a page shows, and reading them back checked."""

import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading

import pytest

pytest.importorskip("nanolance")

from docmem import wikiblob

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
    except (ValueError, NotImplementedError) as e:
        if "need a build with" in str(e) or "unsupported" in str(e).lower():
            pytest.skip("this nanolance is built without http")
        raise


def test_an_image_link_is_the_whole_file_and_is_checked(tmp_path, server):
    picture = b"\x89PNG picture"
    _Server.pages.update({"/a.png": picture, "/b.png": b"another"})
    row = {"id": "a", "sha1": hashlib.sha1(picture).hexdigest(), "vector": [1.0]}
    dataset = wikiblob.write(str(tmp_path / "i.lance"), [{**row, "uri": f"{server}/{n}.png"} for n in "abc"])
    held = b"".join(f.read_bytes() for f in (tmp_path / "i.lance").rglob("*") if f.is_file())
    assert picture not in held and f"{server}/a.png".encode() in held
    best = wikiblob.rows_of(dataset, nearest={"column": "vector", "q": [1.0], "k": 3})
    found = wikiblob.rows_of(dataset)
    assert len(best) == 3 and _Server.asked == []
    data = _read(dataset, [r["_rowid"] for r in found])
    assert data[0] == picture
    assert [wikiblob.image_status(d, r) for d, r in zip(data, found)] == ["ok", "changed", "missing"]


def test_a_failing_server_is_an_error_and_not_a_missing_image(tmp_path, server):
    dataset = wikiblob.write(str(tmp_path / "i.lance"), [{"id": "a", "uri": f"{server}/broken", "vector": [1.0]}])
    with pytest.raises(ValueError, match="HTTP 500"):
        _read(dataset, [wikiblob.rows_of(dataset)[0]["_rowid"]])
    assert wikiblob.read(dataset, []) == []
