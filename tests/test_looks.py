"""What pictures look like: `docmem images --look` and the searches after it. The model is replaced by one that knows
colours, so nothing is downloaded."""

import asyncio
import io
import json

import numpy as np
import pytest

pytest.importorskip("nanolance")

from PIL import Image

from docmem import images, looks, readers, scan, store
import test_document_images
from test_images import _index, _scan
import test_passage_table

open_kb = test_passage_table.open_kb
COLOURS = {"red": (255, 0, 0), "green": (0, 255, 0), "blue": (0, 0, 255), "white": (255, 255, 255)}


def png(colour, mode="RGB", size=(60, 40), format="PNG"):
    out = io.BytesIO()
    Image.new(mode, size, colour).save(out, format)
    return out.getvalue()


def _vector(rgb):
    v = np.zeros(looks.DIMS, dtype=np.float32)
    v[:3], v[3] = rgb, 1
    return v


@pytest.fixture
def model(monkeypatch):
    """Stands in for the model. ``missing``: it is not on this machine until something downloads it."""
    state = {"missing": False, "downloads": 0, "pictures": 0}

    def load(kind, download=False):
        if state["missing"] and not download:
            raise ValueError("not here")
        state["downloads"] += state["missing"]
        state["missing"] = False

    def of_text(text):
        load("text")
        return _vector(next(rgb for name, rgb in COLOURS.items() if name in text))

    def of_pictures(pictures):
        state["pictures"] += len(pictures)
        return [_vector(p.getpixel((5, 5))) for p in pictures]

    monkeypatch.setattr(looks, "_model", load)
    monkeypatch.setattr(looks, "of_text", of_text)
    monkeypatch.setattr(looks, "of_pictures", of_pictures)
    return state


@pytest.fixture
def docs(tmp_path, open_kb, model):
    root = tmp_path / "docs"
    root.mkdir()
    for name in ("red", "green", "blue"):
        (root / f"{ord(name[0])}.png").write_bytes(png(COLOURS[name]))
    (root / "a.md").write_text('# A\n![one](114.png "Pump")\n![two](103.png "Valve")\n## B\n![three](98.png "Motor")\n'
                               '![again](114.png "Pump again")\n![far](https://example.org/x.png "Far away")\n', encoding="utf-8")
    open_kb()
    _index(tmp_path / "kb", _scan(root))
    return root


def look():
    kb = store.kb_()
    return asyncio.run(looks.look(kb, kb._nodes_where(types=["DocImage"]), lambda some: images.read_all(kb, some)))


def first(text, **options):
    return [x["file"] for x in asyncio.run(images.find(store.kb_(), text, **options))]


def test_a_picture_is_found_by_what_it_shows(docs, model):
    done = look()
    assert done == {"looked_at": 3, "unchanged": 0, "on_the_web": 1, "not_readable": [], "forgotten": 0}
    assert store.kb_()._vectors(looks.TABLE).count_rows() == 4  # a row per place, one look per picture
    for name in ("red", "green", "blue"):
        assert first(f"something {name}")[0] == f"{ord(name[0])}.png"
    assert sorted(first("something red")) == ["103.png", "114.png", "98.png", "x.png"]  # each once, the web one too


def test_only_new_and_changed_pictures_are_looked_at(docs, model, tmp_path):
    look()
    assert look() | {"on_the_web": 0} == {"looked_at": 0, "unchanged": 4, "on_the_web": 0, "not_readable": [], "forgotten": 0}
    (docs / "98.png").write_bytes(png(COLOURS["white"]))
    assert look()["not_readable"] == []  # the index does not know yet
    _index(tmp_path / "kb", _scan(docs))
    assert look()["looked_at"] == 1 and model["pictures"] == 4
    assert first("something white")[0] == "98.png"


def test_a_picture_that_left_the_index_is_forgotten(docs, tmp_path):
    look()
    text = (docs / "a.md").read_text(encoding="utf-8")
    (docs / "a.md").write_text(text.replace('![two](103.png "Valve")\n', ""), encoding="utf-8")
    _index(tmp_path / "kb", _scan(docs))
    assert store.kb_()._vectors(looks.TABLE).count_rows() == 3  # with its image, at once
    kb = store.kb_()
    asyncio.run(kb.delete_nodes([x["id"] for x in kb._nodes_where(types=["DocImage"]) if x["file"] == "98.png"]))
    assert look()["forgotten"] == 1
    assert sorted(first("something green")) == ["114.png", "x.png"]


def test_a_picture_that_cannot_be_read_is_named_and_the_rest_goes_on(docs, tmp_path):
    (docs / "103.png").write_bytes(b"no picture")
    (docs / "98.png").unlink()
    done = look()  # one changed since the scan, one gone
    assert done["looked_at"] == 1 and sorted(x["why"] for x in done["not_readable"]) == ["changed", "missing"]
    _index(tmp_path / "kb", _scan(docs))
    done = look()
    assert [x["why"].split(":")[0] for x in done["not_readable"]] == ["UnidentifiedImageError"]
    assert "103.png" in first("something red")  # still found by its words


def test_an_interrupted_run_goes_on_where_it_stopped(docs, monkeypatch):
    monkeypatch.setattr(looks, "_AT_ONCE", 1)
    whole, seen = looks.of_pictures, []

    def cut(pictures):
        if seen:
            raise KeyboardInterrupt
        seen.append(1)
        return whole(pictures)

    monkeypatch.setattr(looks, "of_pictures", cut)
    with pytest.raises(KeyboardInterrupt):
        look()
    monkeypatch.setattr(looks, "of_pictures", whole)
    assert look()["looked_at"] == 2


def test_the_model_is_downloaded_only_when_asked(docs, model, capsys):
    model["missing"] = True
    words = first("something red")
    assert model["downloads"] == 0 and capsys.readouterr().err == ""  # nothing was looked at: nothing to say
    look()
    assert model["downloads"] == 1
    model["missing"] = True  # the index on another machine
    assert first("something red") == words and "searching by words only" in capsys.readouterr().err
    assert model["downloads"] == 1


def test_nothing_to_look_at_downloads_nothing(tmp_path, open_kb, model):
    model["missing"] = True
    open_kb()
    assert look()["looked_at"] == 0 and model["downloads"] == 0
    assert store.kb_()._vectors(looks.TABLE) is None


def test_words_only(docs):
    before = first("something blue")
    look()
    assert first("something blue", words_only=True) == before


def test_scores_of_images_nobody_looked_at():
    words, some = np.array([.9, .5, .4, .3, .2]), np.array([np.nan, .5, .1, .3, .2])
    assert images._together(words, some).argmax() == 0  # by far the best words win without a look
    assert (images._together(words, np.full(5, np.nan)) == words).all()
    assert np.isfinite(images._together(np.ones(5), np.array([1, 1, 1, np.nan, 1.]))).all()
    assert np.isfinite(images._together(words, np.array([np.nan] * 4 + [.3]))).all()


@pytest.mark.parametrize("data, mime, want", [
    (png((255, 0, 0, 0), "RGBA"), "image/png", (255, 255, 255)),
    (png((0, 0, 255), format="GIF"), "image/gif", (0, 0, 255)),
    (png(0, "1", format="TIFF"), "image/tiff", (0, 0, 0)),
    (png((0, 0, 0, 0), "CMYK", format="JPEG"), "image/jpeg", (255, 255, 255)),
    (b'<svg xmlns="http://www.w3.org/2000/svg" width="20" height="10"><rect width="20" height="10" fill="#00ff00"/></svg>',
     "image/svg+xml", (0, 255, 0))])
def test_kinds_of_pictures(data, mime, want):
    picture = looks.opened(data, mime)
    assert picture.mode == "RGB" and max(abs(a - b) for a, b in zip(picture.getpixel((5, 5)), want)) < 4


def test_a_large_or_turned_picture():
    assert looks.opened(png("red", size=(3000, 1500))).size == (640, 320)
    out, turned = io.BytesIO(), Image.Exif()
    turned[0x0112] = 6
    Image.new("RGB", (60, 40)).save(out, "JPEG", exif=turned)
    assert looks.opened(out.getvalue()).size == (40, 60)


def test_pictures_in_a_document_are_looked_at_and_it_is_read_once(tmp_path, open_kb, model, monkeypatch):
    root = tmp_path / "docs"
    root.mkdir()
    d = test_document_images
    body = d.p("Parts", "H1") + d.p(inner=d.pic(1)) + d.p("Figure 1. Pump", "Beschriftung") + \
        d.p(inner=d.pic(2)) + d.p("Figure 2. Valve", "Beschriftung")
    (root / "a.docx").write_bytes(d.docx(body, {1: png(COLOURS["red"]), 2: png(COLOURS["green"])}))
    open_kb()
    f = root / "a.docx"
    lines = [json.dumps(r) for r in [{"type": "scan_start", "protocol": 1},
                                     *scan.scan_file(f, 180, 320, reader=readers.get("docx")),
                                     {"type": "scan_end", "roots": [root.as_uri()], "uris": [f.as_uri()]}]]
    _index(tmp_path / "kb", lines)
    whole, reads = images._whole, []
    monkeypatch.setattr(images, "_whole", lambda *a: reads.append(1) or whole(*a))
    assert look()["looked_at"] == 2 and len(reads) == 1
    ids, likeness = looks.nearness(store.kb_(), "something green")
    best = asyncio.run(store.kb_().get_nodes([ids[likeness.argmax()]], ["DocImage"]))
    assert best[0]["caption"] == "Figure 2. Valve"


def test_the_command(docs, tmp_path, capsys):
    db = str(tmp_path / "kb")
    images.main(["--db", db, "--look"])
    out = capsys.readouterr()
    assert out.out.startswith("Looked at 3 pictures") and "looked at 3 of 3" in out.err
    images.main(["--db", db, "--look", "something", "green", "-n", "1"])
    assert "103.png" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        images.main(["--db", db])
