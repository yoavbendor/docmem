"""Links to pages of Confluence and of MediaWikis other than Wikipedia: which are stored, what they give, that a link
which does not give the page is no harm, and that an older index gets them without embedding again."""

import hashlib
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import numpy as np
import nanolance.lance as lance
import pytest

from docmem import confluence, scan, sources, store
from test_confluence import TOKEN, site  # noqa: F401  (a fixture)
from test_passage_table import index_lines, linked, open_kb, passages  # noqa: F401  (a fixture)

INDEX = "https://wiki.example/w/index.php"
TEXT = "'''Pump''' moves [[water]].\n\n== Größe ==\nIt is 5 m long.\n"
CONFLUENCE = "https://confluence.example/wiki"


class Web(BaseHTTPRequestHandler):
    asked, pages, status = [], {}, 200

    def do_GET(self):
        self.asked.append(self.path)
        kind, body = self.pages.get(self.path, ("text/plain", None))
        self.send_response(404 if body is None else self.status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body or b"")))
        self.end_headers()
        self.wfile.write(body or b"")

    def log_message(self, *args):
        pass


@pytest.fixture
def web(monkeypatch):
    """A local server that stands in for wiki.example, and the API of that wiki."""
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    monkeypatch.delenv("DOCMEM_CA_BUNDLE", raising=False)
    for name, value in (("asked", []), ("pages", {}), ("status", 200)):
        monkeypatch.setattr(Web, name, value)
    server = ThreadingHTTPServer(("127.0.0.1", 0), Web)
    threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
    monkeypatch.setattr(sources, "wikipedia_raw_url", lambda uri: f"http://127.0.0.1:{server.server_port}/{uri.rsplit('=')[-1]}")
    monkeypatch.setattr(sources, "_unlinked", set())
    api = []
    monkeypatch.setattr(sources, "_mediawiki_site", lambda url: type("Site", (), {
        "revision_text": lambda self, revid: api.append(revid) or TEXT})())
    sources.clear_read_cache()
    yield api
    sources.clear_read_cache()
    server.shutdown()
    server.server_close()


def index_pages(kb, *revids, index=INDEX):
    lines = ['{"type": "scan_start", "protocol": 1}']
    for revid in revids:
        md = sources.RENDERERS["wikiplain/2"]("Pump", TEXT)[0].encode()
        doc = {"uri": f"{index}?oldid={revid}", "sha256": hashlib.sha256(TEXT.encode()).hexdigest(), "title": "Pump",
               "size": len(md), "mtime": 0, "extractor": "wikiplain/2"}
        lines += scan.scan_bytes(md, doc, "Pump", 5, 20, links=[])
    index_lines(kb, lines)


def read(kb):
    return {sources.read_span(p["name"], p["offset"], p["length"], p["sha256"], p["extractor"], p["doc_sha256"], "Pump")[1]
            for p in passages(kb)}


def test_which_pages_have_a_link():
    assert store.source_link(INDEX + "?oldid=7", 5, 9, "wikiplain/2") == (INDEX + "?oldid=7&action=raw", None, None)
    uri = confluence.page_uri(CONFLUENCE, "ENG", "123", 4)
    assert store.source_link(uri, 5, 9, "confluence/2") == (
        CONFLUENCE + "/rest/api/content/123?status=historical&version=4&expand=body.storage%2Cversion", None, None)
    for bridge in ("http://127.0.0.1:8000", "http://localhost:8000", "http://[::1]:8000"):
        assert store.source_link(bridge + "/w/index.php?oldid=7", 5, 9, "wikiplain/2") is None


def test_the_link_of_a_page_gives_its_source_and_docmem_reads_through_it(web, open_kb):  # noqa: F811
    kb = open_kb()
    index_pages(kb, 7)
    Web.pages["/7"] = ("text/x-wiki", TEXT.encode())
    assert {data for _, data in linked(kb)} == {TEXT.encode()}
    assert read(kb) == {"ok"} and web == []


@pytest.mark.parametrize("answer", [("text/html", b"<html>Are you a robot?</html>"), ("text/plain", b"another text")])
def test_a_wiki_that_does_not_give_the_text_is_read_by_its_api_and_not_tried_again(web, open_kb, answer):  # noqa: F811
    kb = open_kb()
    index_pages(kb, 7, 8, 9)
    Web.pages.update({f"/{n}": answer for n in (7, 8, 9)})
    assert read(kb) == {"ok"}
    assert sorted(web) == [7, 8, 9] and len(set(Web.asked)) == 1


def test_a_busy_wiki_is_read_by_its_api_without_waiting(web, open_kb):  # noqa: F811
    kb = open_kb()
    index_pages(kb, 7)
    Web.pages["/7"] = ("text/plain", b"slow down")
    Web.status = 429
    assert read(kb) == {"ok"} and web == [7] and len(Web.asked) == 1


def test_a_page_that_is_gone_does_not_stop_the_links_of_the_others(web, open_kb):  # noqa: F811
    kb = open_kb()
    index_pages(kb, 7, 8)
    Web.pages["/8"] = ("text/x-wiki", TEXT.encode())
    assert read(kb) == {"ok"} and web == [7]


def test_an_older_index_gets_its_links_without_embedding(web, open_kb, monkeypatch):  # noqa: F811
    kb = open_kb()
    with monkeypatch.context() as m:
        m.setattr(store, "source_link", lambda *a: None)
        index_pages(kb, 7, 8)
        index_pages(kb, 9, index="http://127.0.0.1:8000/w/index.php")
    assert all(data is None for _, data in linked(kb))
    before, vectors = sorted(passages(kb), key=lambda p: p["id"]), kb.all_vectors(store.PASSAGES)
    monkeypatch.setattr(kb.embedder, "embed", lambda *a, **k: pytest.fail("embedded again"))
    wiki = [p for p in before if p["name"].startswith(INDEX)]
    assert store.relink(kb) == {"DocPassage": len(wiki), "DocUnit": 0}
    Web.pages.update({f"/{n}": ("text/x-wiki", TEXT.encode()) for n in (7, 8)})
    assert {(r["name"].startswith(INDEX), data) for r, data in linked(kb)} == {(True, TEXT.encode()), (False, None)}
    assert sorted(passages(kb), key=lambda p: p["id"]) == before
    after = kb.all_vectors(store.PASSAGES)
    assert after.keys() == vectors.keys() and all(np.array_equal(after[i], vectors[i]) for i in vectors)
    assert store.relink(kb) == {"DocPassage": 0, "DocUnit": 0}


def test_no_token_is_in_the_store(open_kb, monkeypatch):  # noqa: F811
    monkeypatch.setenv("DOCMEM_CONFLUENCE_URL", CONFLUENCE)
    monkeypatch.setenv("DOCMEM_CONFLUENCE_TOKEN", "very-secret-token")
    kb = open_kb()
    md = b"# Pump\n\nIt moves water.\n"
    uri = confluence.page_uri(CONFLUENCE, "ENG", "123", 4)
    doc = {"uri": uri, "sha256": "0", "title": "Pump", "size": len(md), "mtime": 0, "extractor": "confluence/2", "space": "ENG"}
    index_lines(kb, ['{"type": "scan_start", "protocol": 1}', *scan.scan_bytes(md, doc, "Pump", 5, 20, links=[])])
    rows = lance.dataset(kb._path(store.PASSAGES)).to_table(columns=["content"], blob_handling="all_descriptions").to_pylist()
    assert {r["content"]["blob_uri"] for r in rows} == {confluence.source_url(CONFLUENCE, "123", 4)}
    assert b"very-secret-token" not in b"".join(f.read_bytes() for f in kb.root.rglob("*") if f.is_file())


def test_the_confluence_link_gives_the_indexed_source(site):  # noqa: F811
    """The address, with a login, gives what ``page_version`` reads: the same version and the same source."""
    page_id = sorted(site.pages)[0]
    version = min(site.pages[page_id])
    got = json.loads(sources.fetch(confluence.source_url(site.base, page_id, version), {"Authorization": f"Bearer {TOKEN}"}))
    assert got["body"]["storage"]["value"] == confluence.page_version(page_id, version)["storage"]
    assert got["version"]["number"] == version
