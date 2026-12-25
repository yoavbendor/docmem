"""Pictures of Visio pages: which pages are reported, what they are found by, and that the right page is drawn."""

import subprocess
import time
from pathlib import Path

import pytest

from docmem import images, libreoffice_convert, office, readers
from docmem.scan import scan_file

NAMES = 'xmlns="http://schemas.microsoft.com/office/visio/2012/main" ' \
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
needs_libreoffice = pytest.mark.skipif(not libreoffice_convert.resolve_libreoffice_cmd(), reason="no LibreOffice")


def cells(**values):
    return "".join(f'<Cell N="{n}" V="{v}"/>' for n, v in values.items())


def box(text, x=2, y=2, color="#ff0000", sid=1):
    line = "".join(f'<Row T="{"LineTo" if i else "MoveTo"}" IX="{i + 1}">{cells(X=a, Y=b)}</Row>'
                   for i, (a, b) in enumerate([(0, 0), (2, 0), (2, 1), (0, 1), (0, 0)]))
    return (f'<Shape ID="{sid}" Type="Shape">'
            f'{cells(PinX=x, PinY=y, Width=2, Height=1, LocPinX=1, LocPinY=0.5, FillForegnd=color, FillPattern=1)}'
            f'<Section N="Geometry" IX="0">{line}</Section>{f"<Text>{text}</Text>" if text else ""}</Shape>')


def drawing(pages):
    """A .vsdx of (name, shapes, attributes) in this order; the files are numbered the other way round."""
    ms = "http://schemas.microsoft.com/visio/2010/relationships"
    rels = '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{}</Relationships>'
    number = lambda i: len(pages) - i  # noqa: E731
    sheet = f"<PageSheet>{cells(PageWidth=8, PageHeight=6, PageScale=1, DrawingScale=1)}</PageSheet>"
    parts = {"/visio/document.xml": "drawing.main", "/visio/pages/pages.xml": "pages",
             **{f"/visio/pages/page{number(i)}.xml": "page" for i in range(len(pages))}}
    return office._zipped({
        "[Content_Types].xml": '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            + "".join(f'<Override PartName="{p}" ContentType="application/vnd.ms-visio.{k}+xml"/>' for p, k in parts.items())
            + "</Types>",
        "_rels/.rels": rels.format(f'<Relationship Id="rId1" Type="{ms}/document" Target="visio/document.xml"/>'),
        "visio/document.xml": f"<VisioDocument {NAMES}/>",
        "visio/_rels/document.xml.rels": rels.format(f'<Relationship Id="rId1" Type="{ms}/pages" Target="pages/pages.xml"/>'),
        "visio/pages/pages.xml": f"<Pages {NAMES}>" + "".join(
            f'<Page ID="{i}" Name="{name}" NameU="{name}" {more}>{sheet}<Rel r:id="rId{i + 1}"/></Page>'
            for i, (name, _, more) in enumerate(pages)) + "</Pages>",
        "visio/pages/_rels/pages.xml.rels": rels.format("".join(
            f'<Relationship Id="rId{i + 1}" Type="{ms}/page" Target="page{number(i)}.xml"/>' for i in range(len(pages)))),
        **{f"visio/pages/page{number(i)}.xml": f"<PageContents {NAMES}><Shapes>{shapes}</Shapes></PageContents>"
           for i, (_, shapes, _) in enumerate(pages)}})


PAGES = [("Cooling", box("Pump P40"), 'BackPage="1"'), ("Frame", box("ACME", 7, 5.5, "#0000ff"), 'Background="1"'),
         ("Blank", "", ""), ("Photo", box("", color="#00ff00"), ""), ("Power", box("Battery", 6, 4, "#ffff00"), "")]


@pytest.fixture(autouse=True)
def forget():
    office._drawn.cache_clear()
    yield
    office._drawn.cache_clear()


def scanned(tmp_path, raw):
    f = tmp_path / "plant.vsdx"
    f.write_bytes(raw)
    return list(scan_file(f, 180, 320, reader=readers.get("visio")))


def test_each_foreground_page_with_shapes_is_a_picture_under_its_own_heading(tmp_path):
    found = [r for r in scanned(tmp_path, drawing(PAGES)) if r["type"] == "image"]
    assert {r["file"]: (r["path"], r["source"].partition("#")[2], r["nearby"]) for r in found} == {
        "plant - Cooling.png": (["Cooling"], "page=1", "Pump P40"),
        "plant - Photo.png": (["Photo"], "page=4", ""),  # no text, so it has no section
        "plant - Power.png": (["Power"], "page=5", "Battery")}


def test_a_page_is_found_by_its_name_and_the_texts_in_it(tmp_path):
    doc, *records = scanned(tmp_path, drawing(PAGES))
    said = [n.embed_text for n in images.nodes(doc, [r for r in records if r["type"] == "image"])]
    assert "Cooling\n\nPump P40" in said and "Photo\n\nplant - Photo" in said


def test_scanning_starts_no_program(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: pytest.fail("a program was started"))
    assert scanned(tmp_path, drawing(PAGES))[0]["images"] == 3


@needs_libreoffice
def test_the_page_asked_for_is_drawn_cut_to_its_content():
    import pymupdf

    raw = drawing(PAGES)
    middle = {}
    for n in (1, 4, 5):
        pix = pymupdf.Pixmap(office.vsdx_picture(raw, f"page={n}"))
        middle[n] = pix.pixel(pix.width // 2, pix.height // 4)[:3], pix.width / pix.height
    # page 1 has a box at the bottom left and its background's at the top right: nothing in the middle
    assert middle[1][0] == (255, 255, 255) and middle[1][1] < 1.7
    assert middle[4][0] == (0, 255, 0) and middle[5][0] == (255, 255, 0)
    assert middle[4][1] > 1.7 and middle[5][1] > 1.7  # a box of 2 by 1, not the page of 8 by 6
    assert office.vsdx_picture(raw, "page=3") is None


def failing(tmp_path, monkeypatch, script):
    program = tmp_path / "soffice"
    program.write_text(f"#!/bin/sh\necho run >> {tmp_path}/runs\n{script}\n")
    program.chmod(0o755)
    monkeypatch.setenv("DOCMEM_LIBREOFFICE_BIN", str(program))


def test_a_failed_drawing_says_why_and_is_not_tried_again_for_the_next_page(tmp_path, monkeypatch):
    failing(tmp_path, monkeypatch, "echo broken file >&2; exit 1")
    for page in (1, 4):
        with pytest.raises(OSError, match="broken file"):
            office.vsdx_picture(drawing(PAGES), f"page={page}")
    assert (tmp_path / "runs").read_text() == "run\n"


def test_a_drawing_that_takes_too_long_is_stopped_with_what_it_started(tmp_path, monkeypatch):
    failing(tmp_path, monkeypatch, f"sleep 60 & echo $! > {tmp_path}/child; wait")
    monkeypatch.setattr(libreoffice_convert, "TIMEOUT", 0.5)
    start = time.monotonic()
    with pytest.raises(OSError, match="did not finish"):
        office.vsdx_picture(drawing(PAGES), "page=1")
    assert time.monotonic() - start < 10
    child = Path("/proc") / (tmp_path / "child").read_text().strip() / "stat"
    for _ in range(50):
        if not child.exists() or child.read_text().rsplit(")", 1)[1].split()[0] == "Z":
            break
        time.sleep(0.1)
    else:
        pytest.fail("the program's child still runs")


def test_wrong_number_of_pages_is_an_error_not_another_page(tmp_path, monkeypatch):
    import pymupdf

    doc = pymupdf.open()
    doc.new_page()
    monkeypatch.setattr(office, "_drawn", lambda raw: doc.tobytes())
    with pytest.raises(OSError, match="1 pages of a drawing that has 5"):
        office.vsdx_picture(drawing(PAGES), "page=1")
