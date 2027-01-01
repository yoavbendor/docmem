"""`docmem scan --describe-images`: a model's words about the pictures of documents, and a new version of a reader."""

import asyncio
import base64
import json
from pathlib import Path
from types import SimpleNamespace

import anthropic
import pytest

pytest.importorskip("nanolance")

from docmem import images, index, kb as kb_mod, readers, scan, store, vision
from test_facts_and_scope import FakeEmbedder

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")


def pages(raw, path):
    """A format for these tests: a line "name|caption" is a page with a picture."""
    text, found = "", []
    for n, line in enumerate(raw.decode().splitlines(), 1):
        name, caption = line.split("|")
        found.append({"offset": len(text.encode()), "part": f"page={n}", "file": f"{name}.png", "caption": caption, "alt": "",
                      "mime": "image/png", "nearby": f"text of {name}"})
        text += f"## {name}\n\nAll about {name} and how it is used.\n\n"
    return text, found


def reader(version=1, picture=lambda raw, part: PNG):
    return readers.Reader(f"test-pages/{version}", "testpages", (".tpg",), lambda raw, path: pages(raw, path)[0], pictures=pages, picture=picture)


class Model:
    model = "m1"

    def __init__(self, say="A pump feeds a tank."):
        self.say, self.seen = say, []

    def complete_with_image(self, system, user, path, max_tokens=0):
        self.seen.append((user, path.suffix, path.read_bytes()))
        said = self.say(len(self.seen)) if callable(self.say) else self.say
        if isinstance(said, BaseException):
            raise said
        return said


@pytest.fixture
def kb(tmp_path, monkeypatch):
    db = tmp_path / "kb"
    db.mkdir()
    cfg = {"protocol": 1, "store": store.STORE_FORMAT, "embed": FakeEmbedder.spec, "dims": FakeEmbedder.dims,
           "id_prefixes": [], "embed_entities": True}
    (db / "docmem.json").write_text(json.dumps(cfg), encoding="utf-8")
    monkeypatch.setattr(store, "_cfg", cfg)
    graph = kb_mod.KB(db, FakeEmbedder())
    monkeypatch.setattr(store, "_kb", graph)
    monkeypatch.setattr(store, "configure", lambda *a, **k: None)
    monkeypatch.setattr(readers, "_REGISTRY", dict(readers._REGISTRY) if readers.all_readers() else {})
    return graph


@pytest.fixture
def doc(tmp_path):
    f = tmp_path / "plant.tpg"
    f.write_text("Cooling|Figure 1. The loop\nPower|\n", encoding="utf-8")
    return f


def describer(tmp_path, model):
    return vision.Describer(model, tmp_path / "descriptions")


def recs(doc, chat=None, version=1, **kw):
    return list(scan.scan_file(doc, 180, 320, reader=reader(version, **kw), image_describer=chat))


def put(graph, records, *args):
    a = index.parser().parse_args(["--db", str(graph.root), "--no-enrich", "--no-keywords", *args])
    lines = [{"type": "scan_start", "protocol": 1}, *records, {"type": "scan_end", "roots": [], "uris": []}]
    return asyncio.run(index.run([json.dumps(r) for r in lines], a))


def stored(graph):
    rows = asyncio.run(graph.get_filtered_graph_data([{"type": ["DocImage"]}]))[0]
    return {r["path"]: r for _, r in rows}


def test_a_description_is_found_marked_and_keeps_the_authors_words(kb, doc, tmp_path):
    model = Model("Pump P40\nfeeds  the tank.")
    records = recs(doc, describer(tmp_path, model))
    assert len(model.seen) == 2
    user, suffix, data = model.seen[0]
    assert "plant.tpg" in user and "Figure 1. The loop" in user and "text of Cooling" in user and suffix == ".png" and data == PNG
    put(kb, records)
    got = stored(kb)
    assert got["Cooling"]["caption"] == "Figure 1. The loop"
    assert got["Cooling"]["alt"] == got["Power"]["alt"] == "AI description: Pump P40 feeds the tank."
    pictures = [r for r in records if r["type"] == "image"]
    words = {n.path: n.embed_text for n in images.nodes(records[0], pictures)}
    assert words["Cooling"] == "Cooling\n\nFigure 1. The loop\nPump P40 feeds the tank."
    assert words["Power"] == "Power\n\ntext of Power\nPump P40 feeds the tank."  # the text at the picture still counts


def test_a_later_scan_without_a_model_keeps_the_description(kb, doc, tmp_path):
    put(kb, recs(doc, describer(tmp_path, Model())))
    for args in ((), ("--force",)):
        put(kb, recs(doc), *args)
        assert stored(kb)["Power"]["alt"] == "AI description: A pump feeds a tank."
    put(kb, recs(doc, vision.Describer(Model("Something better."), tmp_path / "other")))
    assert stored(kb)["Power"]["alt"] == "AI description: Something better."
    doc.write_text("Cooling|Figure 1. The loop\nPower|\nNew|\n", encoding="utf-8")  # other pictures, perhaps
    put(kb, recs(doc))
    assert {x["alt"] for x in stored(kb).values()} == {""}


def test_a_picture_is_paid_for_once(doc, tmp_path):
    first, again, other = Model(), Model(), Model()
    want = recs(doc, describer(tmp_path, first))
    chat = describer(tmp_path, again)
    assert recs(doc, chat, picture=lambda raw, part: pytest.fail("drawn again")) == want and again.seen == []
    assert chat.summary() == "pictures described: 0 now, 2 known from before, 0 without a description"
    other.model = "m2"
    recs(doc, describer(tmp_path, other))
    assert len(other.seen) == 2
    [kept, *_] = (tmp_path / "descriptions").glob("*.json")
    assert kept.stat().st_mode & 0o077 == 0


def test_one_bad_picture_costs_only_itself(doc, tmp_path, capsys):
    model = Model(lambda n: ValueError("too large") if n == 1 else "Fine.")
    records = recs(doc, describer(tmp_path, model))
    assert [r.get("description") for r in records if r["type"] == "image"] == [None, "Fine."]
    assert "page=1" in capsys.readouterr().err
    assert recs(doc, describer(tmp_path, Model("Now.")))[0]["type"] == "doc"
    assert [r["description"] for r in recs(doc, describer(tmp_path, Model("No."))) if r["type"] == "image"] == ["Now.", "Fine."]


def test_a_dead_server_is_not_asked_for_every_picture(doc, tmp_path):
    doc.write_text("".join(f"P{n}|\n" for n in range(9)), encoding="utf-8")
    model = Model(lambda n: ConnectionError("down"))
    chat = describer(tmp_path, model)
    records = recs(doc, chat)
    assert len(model.seen) == vision.GIVE_UP_AFTER and chat.failed == 9 and records[0]["images"] == 9
    assert sum(r["type"] == "passage" for r in records) == 9  # the text is there all the same


def test_a_refused_login_stops_the_scan(doc, tmp_path):
    import httpx

    response = httpx.Response(401, request=httpx.Request("POST", "http://x"))
    model = Model(lambda n: anthropic.AuthenticationError("no", response=response, body=None))
    with pytest.raises(SystemExit, match="login"):
        recs(doc, describer(tmp_path, model))


def test_other_formats_are_sent_as_what_they_are(monkeypatch, tmp_path):
    import pymupdf

    pix = pymupdf.Pixmap(PNG)
    assert vision.media_type(PNG) == "image/png" and vision.media_type(pymupdf.Pixmap(pix, 0).tobytes("jpg")) == "image/jpeg"
    model = Model()
    ppm = pymupdf.Pixmap(pix, 0).tobytes("ppm")
    assert describer(tmp_path, model).describe(lambda: ppm, "x", "", "x") and model.seen[0][1:][0] == ".png"

    sent = {}
    monkeypatch.setattr(vision.egress, "check_url", lambda *a, **k: None)
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "t")
    create = lambda **k: sent.update(k) or SimpleNamespace(content=[SimpleNamespace(type="text", text="ok")])  # noqa: E731
    monkeypatch.setattr(vision.anthropic, "Anthropic", lambda **k: SimpleNamespace(messages=SimpleNamespace(create=create)))
    (tmp_path / "a.jpg").write_bytes(pymupdf.Pixmap(pix, 0).tobytes("jpg"))
    vision.ApiVision("m", "http://x").complete_with_image("s", "u", tmp_path / "a.jpg")
    assert sent["messages"][0]["content"][0]["source"]["media_type"] == "image/jpeg"


def test_the_command_line(doc, tmp_path, monkeypatch, capsys, kb):
    readers.register(reader())
    monkeypatch.setenv("DOCMEM_DESCRIPTIONS_DIR", str(tmp_path / "d"))
    asked = {}
    monkeypatch.setattr(vision, "build_vision_chat", lambda **k: asked.update(k) or Model())
    scan.main([str(doc), "--reader", "testpages", "--describe-images", "--vision-model", "mine"])
    out, err = capsys.readouterr()
    assert asked == {"vision_model": "mine"} and out.count("A pump feeds a tank.") == 2 and "2 now" in err
    scan.main([str(doc), "--reader", "testpages"])
    assert "A pump" not in capsys.readouterr().out
    with pytest.raises(SystemExit):
        scan.main([str(doc), "--describe-images"])
    assert "--reader" in capsys.readouterr().err


def test_a_new_reader_version_is_indexed_again_without_force(kb, doc):
    readers.register(reader(1))
    assert put(kb, recs(doc))["docs_new"] == 1
    assert put(kb, recs(doc))["docs_unchanged"] == 1
    del readers._REGISTRY["test-pages/1"]
    readers.register(reader(2))
    assert readers.outdated("test-pages/1") and not readers.outdated("test-pages/2") and not readers.outdated("confluence/1")
    assert not readers.outdated("") and not readers.outdated(None)
    assert put(kb, recs(doc, version=2)).get("docs_changed") == 1
    assert set(kb.extractors()) == {"test-pages/2"}
    assert put(kb, recs(doc, version=2))["docs_unchanged"] == 1


def test_the_visio_reader_has_the_version_of_its_new_text():
    assert readers.get("visio").name == "vsdx-md/2" and readers.outdated("vsdx-md/1")


def test_a_passage_of_an_older_reader_reads_as_changed(tmp_path):
    from docmem import sources

    f = tmp_path / "a.vsdx"
    f.write_bytes(b"PK")
    assert sources.converted("vsdx-md/1") and not sources.converted("nobody/1")
    assert readers.read_local(f.as_uri(), None, "vsdx-md/1") == (None, "changed")
    assert readers.read_local(f.as_uri(), None, "nobody/1") == (None, "unknown")
