"""Pictures of documents behind the local bridge, with a small bridge of our own: which are recorded, that a newer file
is never taken for the indexed one, and that a bridge that is down costs little."""

import asyncio
import hashlib
import io
import json
import re
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest

from docmem import bridge_pictures, crawl, docx_pdf, images, mediawiki, office, scan_mediawiki, sources, store
from docmem.source_cache import SourceCache
from test_visio_images import PAGES, drawing

PDF_TITLE = "SharePoint/team.sharepoint.com/sites/group/pump.pdf"
WORD_TITLE = "SharePoint/team.sharepoint.com/sites/group/design.docx"
SHARED_TITLE = "SharePoint/team.sharepoint.com/%3Ab%3A/s/group/opaque?e%3Dsecret"


def figure_pdf(caption):
    import pymupdf

    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "Nothing to see on this page.")
    page = doc.new_page()
    page.draw_rect(pymupdf.Rect(100, 150, 300, 300), color=(1, 0, 0), width=3)
    page.draw_line((100, 150), (300, 300))
    page.insert_text((100, 330), caption)
    return doc.tobytes(no_new_id=True)


class Bridge:
    """Titles with their revision and text, and the files behind them, as docmem asks for them."""

    def __init__(self):
        self.pages, self.files, self.versions, self.names, self.asked, self.on_file = {}, {}, {}, {}, [], None
        bridge = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                url = urlsplit(self.path)
                query = {k: v[0] for k, v in parse_qs(url.query).items()}
                bridge.asked.append(url.path)
                body = bridge.answer(url.path, query)
                self.send_response(404 if body is None else 200)
                self.end_headers()
                self.wfile.write(body or b"")

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.address = f"http://127.0.0.1:{self.server.server_port}"
        self.index = self.address + "/w/index.php"
        threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True).start()

    def put(self, title, revid, text, file=None, name=None):
        self.pages[title] = (revid, text)
        self.files[title], self.versions[revid], self.names[revid] = file, f"v{revid}", name

    def answer(self, path, query):
        if path == "/docmem/source-version":
            revid = int(query["oldid"])
            return json.dumps({"drive_id": "d", "item_id": "i", "version": self.versions[revid], "name": self.names[revid]}).encode()
        if path in ("/sharepoint", "/original"):
            title = query["title"] if path == "/original" else next(
                    t for t in self.files if query["url"] == sources._sharepoint_source(t))
            data = self.files[title]
            if self.on_file:
                self.on_file()
            return data
        assert path == "/w/api.php", path
        if query.get("meta"):
            return json.dumps({"query": {"general": {"server": self.address, "script": "/w/index.php", "articlepath": "/wiki/$1",
                                                     "sitename": "bridge", "generator": "x", "lang": "en"},
                                         "namespaces": {}, "namespacealiases": []}}).encode()
        if query["prop"] == "imageinfo":
            title = query["titles"]
            return json.dumps({"query": {"pages": [{"title": title, "imageinfo": [
                {"url": f"/original?title={title}", "size": 1, "mime": "x"}]}]}}).encode()
        found = [(t, r, text) for t, (r, text) in self.pages.items()
                 if t in query.get("titles", "").split("|") or str(r) == query.get("revids")]
        return json.dumps({"query": {"pages": [
            {"pageid": r, "ns": 0, "title": t, "revisions": [{"revid": r, "timestamp": "2026-01-01T00:00:00Z",
                                                              "slots": {"main": {"content": text}}}]}
            for t, r, text in found]}}).encode()


@pytest.fixture
def bridge(tmp_path, monkeypatch):
    monkeypatch.setattr(sources, "_disk_cache", SourceCache(tmp_path / "cache", 10_000_000))
    monkeypatch.setattr(sources.time, "sleep", lambda s: None)
    monkeypatch.setattr(office, "vsdx_picture", lambda raw, part: b"drawn " + part.encode())
    sources.clear_read_cache()
    b = Bridge()
    b.put(PDF_TITLE, 1, "== Page 1 ==\nIntro.\n== Page 2 ==\nThe pump.\n", figure_pdf("Figure 1. The pump, cut open"))
    b.put("File:Plant.vsdx", 2, "== Page Cooling ==\nPump P40.\n== Power ==\nBattery.\n", drawing(PAGES))
    b.put(SHARED_TITLE, 3, "Some text.\n", figure_pdf("Figure 1. The valve"), "Valve.pdf")
    b.put("SharePoint/team.sharepoint.com/sites/group/list.xlsx", 4, "A list.\n", b"PK")
    b.put("Polarion/P/S/Home", 5, "Home.\n")
    yield b
    b.server.shutdown()
    b.server.server_close()
    sources.clear_read_cache()


def scanned(bridge, title):
    site = mediawiki.Site(bridge.address + "/w/api.php")
    return scan_mediawiki.page_records(site, site.latest([title])[0], "wikiplain/2", 180, 320)


def pictures(bridge, title):
    stream = scanned(bridge, title)
    bridge_pictures.add(stream)
    return stream[0].get("images"), [r for r in stream if r["type"] == "image"]


def indexed(bridge, tmp_path, titles, with_pictures=False):
    store.configure(tmp_path / "kb", create=True)
    args = SimpleNamespace(db=tmp_path / "kb", enrich=False)
    for title in titles:
        stream = scanned(bridge, title)
        if with_pictures:
            bridge_pictures.add(stream)
        crawl.index_records(stream, args)
    return store.kb_()


def test_a_pdf_gives_its_figures_under_the_page_of_the_text(bridge):
    count, [x] = pictures(bridge, PDF_TITLE)
    assert count == 1 and x["caption"] == "Figure 1. The pump, cut open" and x["path"][-1] == "Page 2"
    assert x["file"] == "pump p2.png" and x["source"].startswith(bridge.address + "/sharepoint?url=https%3A%2F%2Fteam.sharepoint.com")
    assert x["hash"] == "sha256:" + hashlib.sha256(bridge.files[PDF_TITLE]).hexdigest()


def test_a_published_drawing_gives_its_pages(bridge):
    count, found = pictures(bridge, "File:Plant.vsdx")
    assert count == 3 and {x["source"].partition("#")[2]: x["path"][-1] for x in found} == {
        "page=1": "Cooling", "page=4": "Photo", "page=5": "Power"}


def test_a_sharing_link_is_known_by_the_name_the_bridge_gives(bridge):
    count, [x] = pictures(bridge, SHARED_TITLE)
    assert count == 1 and x["file"] == "Valve p2.png" and x["path"] == ["Valve.pdf", "Page 2"]


@pytest.mark.parametrize("title", ["SharePoint/team.sharepoint.com/sites/group/list.xlsx", "Polarion/P/S/Home"])
def test_other_pages_are_left_alone_and_no_file_is_downloaded(bridge, title):
    assert pictures(bridge, title) == (None, [])
    assert "/sharepoint" not in bridge.asked and "/original" not in bridge.asked


def test_a_file_that_is_newer_than_the_indexed_text_is_not_recorded(bridge, capsys):
    stream = scanned(bridge, PDF_TITLE)
    bridge.put(PDF_TITLE, 11, "New text.\n", figure_pdf("Figure 1. Another pump"))
    bridge_pictures.add(stream)
    assert "images" not in stream[0] and "another revision" in capsys.readouterr().err


def test_a_file_that_changes_during_the_download_is_not_recorded(bridge, capsys):
    stream = scanned(bridge, PDF_TITLE)
    bridge.on_file = lambda: bridge.versions.update({1: "later"})
    bridge_pictures.add(stream)
    assert "images" not in stream[0] and "changed while it was read" in capsys.readouterr().err


def test_a_picture_is_read_back_only_from_the_file_it_was_found_in(bridge):
    [x] = pictures(bridge, PDF_TITLE)[1]
    data, status = images.read(None, x)
    assert status == "ok" and data.startswith(b"\x89PNG")
    bridge.files[PDF_TITLE] = figure_pdf("Figure 1. Another pump")
    assert images.read(None, x) == (b"", "changed")
    bridge.files[PDF_TITLE] = None
    assert images.read(None, x) == (b"", "missing")


def word_document(bridge, version="v7"):
    bridge.put(WORD_TITLE, 7, "The design.\n")
    upstream = {"drive_id": "d", "item_id": "i", "version": version}
    uri = docx_pdf.derived_uri(bridge.index, 7, upstream)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("document.md", "## Page 1\n\nIntro.\n\n## Page 2\n\nThe design.\n")
        z.writestr("document.pdf", figure_pdf("Figure 1. The design"))
    assert sources._disk_cache.put("docx:" + uri, version, out.getvalue())
    return uri


def test_a_word_document_gives_the_figures_of_its_kept_pdf(bridge):
    uri = word_document(bridge)
    stream = docx_pdf.records_for(uri, WORD_TITLE)
    bridge_pictures.add(stream)
    [x] = [r for r in stream if r["type"] == "image"]
    assert x["path"][-1] == "Page 2" and x["file"] == "design p2.png" and x["source"].startswith(uri + "#page=2")
    assert images.read(None, x)[1] == "ok" and "/sharepoint" not in bridge.asked
    bridge.versions[7] = "v8"
    assert images.read(None, x) == (b"", "changed")


def test_pictures_are_indexed_found_and_have_no_link(bridge, tmp_path):
    kb = indexed(bridge, tmp_path, [PDF_TITLE, "File:Plant.vsdx"], with_pictures=True)
    [first, *_] = asyncio.run(images.find(kb, "the pump cut open", 1))
    assert first["caption"].endswith("The pump, cut open")
    assert kb.linked_bytes("DocImage", first["id"], by="id") is None


def test_pictures_of_an_indexed_document_are_added_without_its_text(bridge, tmp_path, monkeypatch):
    kb = indexed(bridge, tmp_path, bridge.pages)
    before = sorted(x["id"] for x in kb._nodes_where(types=["DocPassage"]))
    done = asyncio.run(bridge_pictures.collect(kb, lambda line: None))
    assert (done["documents"], done["pictures"], done["failed"]) == (3, 5, [])
    crawled = {(x["name"], x["path"], x["source"], x["id"]) for x in kb._nodes_where(types=["DocImage"])}
    assert len(crawled) == 5 and sorted(x["id"] for x in kb._nodes_where(types=["DocPassage"])) == before
    bridge.asked.clear()
    again = asyncio.run(bridge_pictures.collect(kb, lambda line: None))
    assert again["already_known"] == 3 and again["pictures"] == 0 and "/sharepoint" not in bridge.asked
    # the crawler gives the same rows, so a later visit changes nothing
    ids = {n.id for t in (PDF_TITLE, "File:Plant.vsdx", SHARED_TITLE)
           for n in images.nodes({"uri": scanned(bridge, t)[0]["uri"]}, pictures(bridge, t)[1])}
    assert {str(i) for i in ids} == {str(x[3]) for x in crawled}


def test_a_bridge_that_is_down_is_asked_once(bridge, tmp_path, monkeypatch):
    kb = indexed(bridge, tmp_path, [PDF_TITLE, "File:Plant.vsdx"], with_pictures=True)
    rows = kb._nodes_where(types=["DocImage"])
    calls = []
    down = ConnectionRefusedError("refused")
    monkeypatch.setattr(sources, "fetch", lambda *a, **k: calls.append(a) or (_ for _ in ()).throw(down))
    assert {status for *_, status in images.read_all(kb, rows)} == {"ConnectionRefusedError: refused"} and len(calls) == 1


def test_what_the_bridge_gives_must_be_a_pdf_or_a_drawing_and_its_own(bridge, monkeypatch, capsys):
    bridge.files[PDF_TITLE] = b"<html>Sign in</html>"
    assert pictures(bridge, PDF_TITLE) == (None, [])
    monkeypatch.setattr(mediawiki.Site, "call", lambda self, params, post=False, call=mediawiki.Site.call: {
        "query": {"pages": [{"imageinfo": [{"url": "https://elsewhere.example/plant.vsdx"}]}]}}
        if params.get("prop") == "imageinfo" else call(self, params, post))
    assert pictures(bridge, "File:Plant.vsdx") == (None, [])
    said = capsys.readouterr().err
    assert "neither a PDF nor a Visio file" in said and "no address of its own" in said and not re.search("elsewhere", said)
