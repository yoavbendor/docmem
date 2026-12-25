"""The pictures of Word and PDF files: which ones, with which caption and place, and reading them back."""

import asyncio
import io
import json
from pathlib import Path
import zipfile

import pytest

pytest.importorskip("nanolance")

import pymupdf

from docmem import images, index, office, pdf, readers, scan
from docmem.captions import is_caption
import test_passage_table

open_kb = test_passage_table.open_kb

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NAMES = (f'xmlns:w="{W}" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
         'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:v="urn:schemas-microsoft-com:vml" '
         'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
         'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"')


def png(color=0, size=(80, 60)):
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, *size))
    pix.clear_with(color)
    return pix.tobytes("png")


def p(text="", style="", inner=""):
    style = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
    return f"<w:p>{style}{inner}<w:r><w:t>{text}</w:t></w:r></w:p>"


def pic(n, alt=""):
    return (f'<w:r><w:drawing><wp:inline><wp:docPr id="{n}" descr="{alt}"/><a:blip r:embed="r{n}"/></wp:inline>'
            "</w:drawing></w:r>")


def docx(body, files=None, compress=zipfile.ZIP_STORED):
    files = files or {n: png(n * 20) for n in range(1, 5)}
    styles = (f"<w:styles {NAMES}>" '<w:style w:styleId="H1"><w:name w:val="heading 1"/></w:style>'
              '<w:style w:styleId="Beschriftung"><w:name w:val="caption"/></w:style>'
              '<w:style w:styleId="Mine"><w:name w:val="My caption"/><w:basedOn w:val="Beschriftung"/></w:style></w:styles>')
    rels = "".join(f'<Relationship Id="r{n}" Target="media/i{n}.png"/>' for n in files)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", compress) as z:
        z.writestr("word/document.xml", f"<w:document {NAMES}><w:body>{body}</w:body></w:document>")
        z.writestr("word/styles.xml", styles)
        z.writestr("word/_rels/document.xml.rels", f"<Relationships>{rels}</Relationships>")
        for n, data in files.items():
            z.writestr(f"word/media/i{n}.png", data)
    return out.getvalue()


def shown(raw):
    text, found = office.docx_pictures(raw, Path("a.docx"))
    assert text == office.docx_markdown(raw, Path("a.docx"))
    return [(x["file"], x["caption"], x["alt"], x["nearby"]) for x in found]


def test_captions():
    for text in ("Figure 3. Valves", "Figure 3 Valves", "Fig. 3", "fig. 2: x", "Figure 2-1.- First", "Abb. 4: Pumpe",
                 "Figure A-3 – Pump", "איור 3 משאבה", "Figure 3a) Pump"):
        assert is_caption(text), text
    for text in ("Figure 3 shows the valve", "Figure 2-15 is a photograph", "Figure 2.15 is one", "image 34-layer",
                 "figure 3-1 and others", "Figures of speech", "Table 3. Valves"):
        assert not is_caption(text), text


def test_a_word_caption_is_below_or_above_and_known_by_its_style():
    assert shown(docx(p("Pumps", "H1") + p(inner=pic(1)) + p() + p("The pump", "Beschriftung") + p("Text."))) == [
        ("i1.png", "The pump", "", "")]
    assert shown(docx(p("Figure 1. The pump") + p(inner=pic(1)) + p("Text."))) == [("i1.png", "Figure 1. The pump", "", "")]
    assert shown(docx(p(inner=pic(1)) + p("Its own style", "Mine")))[0][1] == "Its own style"
    # two pictures over one caption share it; the caption of one is not that of the next
    assert [x[1] for x in shown(docx(p(inner=pic(1)) + p(inner=pic(2)) + p("Both", "Mine") + p(inner=pic(3)) + p("Text.")))
            ] == ["Both", "Both", ""]
    assert shown(docx(p(inner=pic(1)) + p("One", "Mine") + p(inner=pic(2)) + p("After it.")))[1] == (
        "i2.png", "", "", "One After it.")
    # the caption of a table below is not the picture's
    assert shown(docx(p(inner=pic(1)) + p("Table 1. Flows", "Beschriftung")))[0][1] == ""


def test_word_pictures_in_tables_text_boxes_and_old_shapes():
    table = f"<w:tbl><w:tr><w:tc>{p(inner=pic(1))}</w:tc></w:tr><w:tr><w:tc>{p('Figure 2. In a table')}</w:tc></w:tr></w:tbl>"
    assert shown(docx(table)) == [("i1.png", "Figure 2. In a table", "", "")]
    box = f"<w:r><w:drawing><wp:anchor><wp:docPr descr=''/>{p(inner=pic(2)) + p('Figure 3. In a box')}</wp:anchor></w:drawing></w:r>"
    assert shown(docx(p("Text", inner=box))) == [("i2.png", "Figure 3. In a box", "", "")]
    old = '<w:r><w:pict><v:shape alt="An old one"><v:imagedata r:id="r3"/></v:shape></w:pict></w:r>'
    both = f"<w:r><mc:AlternateContent><mc:Choice>{pic(1, 'New')}</mc:Choice><mc:Fallback>{old}</mc:Fallback></mc:AlternateContent></w:r>"
    assert shown(docx(p(inner=old))) == [("i3.png", "", "An old one", "")]
    assert shown(docx(p(inner=both))) == [("i1.png", "", "New", "")]
    assert shown(docx(p(inner=f"<w:del>{pic(1)}</w:del>"))) == []


@pytest.mark.parametrize("alt", ["C:\\Users\\someone\\pump.png", "\\\\server\\share\\x", "pump 3.png", "/home/someone/a.gif",
                                 "A pump. Description automatically generated"])
def test_word_alt_texts_that_nobody_wrote_are_left_out(alt):
    raw = docx(p("Before.") + p(inner=pic(1, alt)) + p("After."))
    assert shown(raw) == [("i1.png", "", "", "Before. After.")]
    assert "someone" not in json.dumps(office.docx_pictures(raw, Path("a.docx"))[1])


def test_word_leaves_out_icons_logos_and_files_that_are_not_there():
    small = docx(p(inner=pic(1)) + p(inner=pic(2)), {1: png(size=(16, 90)), 2: png()})
    assert [x[0] for x in shown(small)] == ["i2.png"]
    assert [x[0] for x in shown(docx(p("a", inner=pic(1)) * 4 + p("b", inner=pic(2)) * 3))] == ["i2.png"] * 3
    assert shown(docx(p(inner=pic(9)))) == []


@pytest.mark.parametrize("data, size", [
    (png(size=(80, 60)), (80, 60)), (pymupdf.Pixmap(png(size=(300, 40))).tobytes("jpeg"), (300, 40)),
    (office._GIF, (64, 64)), (b"BM" + bytes(16) + (70).to_bytes(4, "little") + (-50).to_bytes(4, "little", signed=True), (70, 50)),
    (b"\xff\xd8\xff", (0, 0)), (b"", (0, 0)), (b"\xd7\xcd\xc6\x9a", (0, 0))])
def test_image_sizes(data, size):
    assert office.image_size(data) == size


# ---------------------------------------------------------------- PDF

LONG = "Running text that goes on for a good many words so that it is taken for a paragraph and nothing else at all."


def paper(draw, pages=1):
    doc = pymupdf.open()
    for n in range(pages):
        draw(doc.new_page(), n)
    return doc.tobytes()


def found_in(raw):
    text, found = pdf.pictures(raw, Path("a.pdf"))
    assert text == pdf.markdown(raw, Path("a.pdf"))
    return found


def area(x):
    return [int(v) for v in x["part"].split("rect=")[1].split(",")]


def test_a_stored_image_alone_is_itself_and_a_jpeg_has_its_place():
    jpeg = pymupdf.Pixmap(png(90, (200, 150))).tobytes("jpeg")

    def draw(page, _):
        page.insert_text((72, 60), LONG[:90])
        page.insert_image((100, 100, 300, 250), stream=jpeg)
        page.insert_text((100, 270), "Figure 1. A pump")

    raw = paper(draw)
    (x,) = found_in(raw)
    assert (x["caption"], x["mime"], x["width"], x["height"], x["file"]) == ("Figure 1. A pump", "image/jpeg", 200, 150, "a p1.jpg")
    at, length = x["at"]
    assert raw[at:at + length] == jpeg == pdf.picture(raw, x["part"])


def test_a_drawing_is_the_area_above_its_caption():
    def draw(page, _):
        page.insert_textbox((72, 72, 500, 120), LONG)
        page.draw_circle((200, 250), 70)
        page.draw_rect((300, 200, 400, 300))
        page.insert_text((405, 250), "label")
        page.insert_text((150, 350), "Figure 1. The circuit")
        page.insert_textbox((72, 380, 500, 430), LONG)

    (x,) = found_in(paper(draw))
    left, top, right, bottom = area(x)
    assert 120 <= top <= 181 and 319 <= bottom <= 350 and left <= 131 and 420 <= right < 450


def test_figures_side_by_side_are_told_apart_and_one_below_its_caption_is_found():
    def draw(page, _):
        page.draw_rect((72, 100, 280, 300))
        page.draw_rect((320, 100, 520, 300))
        page.insert_text((100, 320), "Figure 1. Left")
        page.insert_text((350, 320), "Figure 2. Right")
        page.insert_textbox((72, 400, 520, 450), LONG)
        page.insert_text((100, 480), "Figure 3. Below")
        page.draw_rect((100, 500, 300, 600))

    one, two, three = found_in(paper(draw))
    assert area(one)[2] <= 300 <= area(two)[0]
    assert area(three)[1] >= 480 and area(three)[3] >= 600


def test_a_scanned_page_gives_its_figures_and_not_itself():
    def draw(page, n):
        page.insert_image(page.rect, stream=png(200, (600, 800)))
        if n == 0:
            page.insert_textbox((72, 72, 500, 120), LONG)
            page.insert_text((150, 500), "Figure 1. A scanned drawing")

    (x,) = found_in(paper(draw, 2))
    assert x["caption"] == "Figure 1. A scanned drawing" and 90 < area(x)[1] < 130 and 480 < area(x)[3] < 500


def test_sentences_contents_and_captions_without_a_figure_are_no_pictures():
    def draw(page, _):
        page.insert_text((72, 80), "Figure 1. Valves ................ 12")
        page.insert_text((72, 200), "Figure 2 shows a valve.")
        page.insert_text((72, 300), "Figure 3. Text only")

    assert found_in(paper(draw)) == []


def test_logos_icons_and_pieces():
    logo, strip = png(10, (90, 90)), [png(c, (400, 50)) for c in (30, 60, 90)]

    def draw(page, n):
        page.insert_image((500, 20, 560, 80), stream=logo)
        page.insert_image((72, 700, 80, 708), stream=png(5, (8, 8)))
        if n == 1:
            for i, s in enumerate(strip):
                page.insert_image((100, 200 + 50 * i, 500, 250 + 50 * i), stream=s, keep_proportion=False)
            page.insert_text((100, 380), "The strips are one picture.")

    (x,) = found_in(paper(draw, 5))
    assert area(x) == [100, 200, 500, 350] and x["nearby"] == "The strips are one picture."


def test_a_transparent_image_is_cut_from_the_page():
    clear = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 100, 100), True)
    clear.clear_with(0)
    clear.set_alpha(bytes(100 * 100))

    def draw(page, _):
        page.insert_image((100, 100, 300, 300), stream=clear.tobytes("png"))

    raw = paper(draw)
    (x,) = found_in(raw)
    assert "rect=" in x["part"]
    assert pymupdf.Pixmap(pdf.picture(raw, x["part"])).pixel(50, 50) == (255, 255, 255)


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_a_figure_on_a_turned_page(rotation):
    doc = pymupdf.open()
    page = doc.new_page()
    page.set_rotation(rotation)  # as landscape pages are stored: turned, with content that reads upright
    page.draw_rect(pymupdf.Rect(100, 100, 300, 250) * page.derotation_matrix, fill=(1, 0, 0))
    page.insert_text(pymupdf.Point(100, 270) * page.derotation_matrix, "Figure 1. A red box", rotate=rotation)
    raw = doc.tobytes()
    for x in found_in(raw):
        assert x["caption"] == "Figure 1. A red box" and x["offset"] > 0
        pix = pymupdf.Pixmap(pdf.picture(raw, x["part"]))
        assert pix.pixel(pix.width // 2, pix.height // 2) == (255, 0, 0)
    assert len(found_in(raw)) == 1


def test_an_empty_and_an_encrypted_pdf():
    assert found_in(paper(lambda page, n: None)) == []
    doc = pymupdf.open()
    doc.new_page().insert_image((100, 100, 300, 250), stream=pymupdf.Pixmap(png(90, (200, 150))).tobytes("jpeg"))
    raw = doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="o", user_pw="")
    (x,) = found_in(raw)
    assert "at" not in x and pdf.picture(raw, x["part"])


# ---------------------------------------------------------------- in the index


def scanned(*files):
    lines = [{"type": "scan_start", "protocol": 1}]
    for f in files:
        lines += scan.scan_file(f, 40, 80, reader=readers.for_path(f, readers.all_readers()))
    return [json.dumps(x) for x in lines]


def index_(kb, *files):
    a = index.parser().parse_args(["--db", str(kb.root), "--no-enrich", "--no-ontology"])
    return asyncio.run(index.run(scanned(*files), a))


def held(kb):
    return sorted(kb._nodes_where(types=["DocImage"]), key=lambda x: x["source"])


@pytest.mark.parametrize("compress", [zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED])
def test_word_pictures_through_the_index(open_kb, tmp_path, compress):
    kb, f = open_kb(), tmp_path / "a pump #1.docx"
    body = p("Pumps", "H1") + p(inner=pic(1)) + p("Figure 1. The pump") + p("Drives", "H1") + p("Near.", inner=pic(2))
    f.write_bytes(docx(body, compress=compress))
    assert index_(kb, f)["images_embedded"] == 2
    one, two = held(kb)
    assert (one["path"], one["caption"], two["path"], two["caption"]) == ("Pumps", "Figure 1. The pump", "Drives", "")
    assert [images.read(kb, x) for x in (one, two)] == [(png(20), "ok"), (png(40), "ok")]
    linked = kb.linked_bytes("DocImage", one["id"], by="id")
    assert linked == (png(20) if compress == zipfile.ZIP_STORED else f.read_bytes())
    assert "Near." not in json.dumps(held(kb))  # used to find the picture, not stored

    # an edit before a picture moves it: the link follows, and only what has no caption is embedded again
    f.write_bytes(docx(p("New text.") * 50 + body, compress=compress))
    assert images.read(kb, one)[1] == "changed"
    assert index_(kb, f)["images_embedded"] == 1
    linked = kb.linked_bytes("DocImage", one["id"], by="id")
    assert linked == (png(20) if compress == zipfile.ZIP_STORED else f.read_bytes())
    assert images.read(kb, held(kb)[0]) == (png(20), "ok")


def test_pdf_pictures_through_the_index(open_kb, tmp_path):
    def draw(page, _):
        page.insert_text((72, 60), "Seals", fontsize=20)
        page.draw_circle((200, 250), 70)
        page.insert_text((150, 350), "Figure 1. The seal")

    kb, f = open_kb(), tmp_path / "seals.pdf"
    f.write_bytes(paper(draw))
    index_(kb, f)
    (x,) = held(kb)
    assert x["path"] == "Seals" and x["source"].startswith(f.as_uri() + "#page=1&rect=")
    data, status = images.read(kb, x)
    assert status == "ok" and data[:8] == b"\x89PNG\r\n\x1a\n"
    (found,) = asyncio.run(images.find(kb, "the seal"))
    assert found["id"] == x["id"]
    f.unlink()
    assert images.read(kb, x) == (b"", "missing")


def test_a_document_whose_pictures_fail_keeps_its_text(tmp_path, monkeypatch, capsys):
    import dataclasses

    f = tmp_path / "a.docx"
    f.write_bytes(docx(p("Text.")))

    def broken(raw, path):
        raise RuntimeError("no")

    reader = dataclasses.replace(readers.get("docx"), pictures=broken)
    records = list(scan.scan_file(f, 40, 80, reader=reader))
    assert "images" not in records[0] and any(r["type"] == "passage" for r in records)
    assert "no pictures of" in capsys.readouterr().err
