"""Word and Visio files as markdown, for ``docmem.readers``: read from the file's own XML, standard library only.

A document is converted as a whole, and a passage is a byte range of the result. So the result must depend on the
file's bytes alone and stay the same: raise the reader's number in ``readers`` when a change here alters it.
"""

from __future__ import annotations

from collections import Counter
from functools import lru_cache
import io
import mimetypes
from pathlib import Path
import posixpath
import re
import tempfile
from xml.etree import ElementTree as ET
import zipfile

from .captions import is_caption, is_table_caption, words

MAX_UNZIPPED = 256 * 1024 * 1024  # a file that unpacks to more is refused (zip bomb)

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"  # the same content once more
_BLIP = "{http://schemas.openxmlformats.org/drawingml/2006/main}blip"
_IMAGEDATA = "{urn:schemas-microsoft-com:vml}imagedata"
_DRAWN = ("{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}inline",
          "{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}anchor",
          "{http://schemas.openxmlformats.org/drawingml/2006/picture}pic", "{urn:schemas-microsoft-com:vml}shape")
_FILE_NAME = re.compile(r"^(?:[A-Za-z]:\\|\\\\)|^\S*\.\w{3,4}$|[\\/][^\\/]*\.\w{3,4}$|\.(?:png|jpe?g|gif|bmp|tiff?|emf|wmf|svg|pict)$", re.I)
_VISIO_DPI, _VISIO_PIXELS = 300, 2000  # a page is drawn 2000 pixels long, a small drawing at most at 300 dpi
_PICTURES = {"emf": "image/emf", "wmf": "image/wmf", "svg": "image/svg+xml"}


def _open(raw: bytes) -> zipfile.ZipFile:
    try:
        archive = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile as e:  # also a password-protected file, which is not a zip archive
        raise ValueError("not an Office file that can be read (damaged, or protected by a password)") from e
    if sum(i.file_size for i in archive.infolist()) > MAX_UNZIPPED:
        raise ValueError(f"unpacks to more than {MAX_UNZIPPED // 2**20} MB")
    return archive


def _xml(archive: zipfile.ZipFile, name: str) -> ET.Element | None:
    return ET.fromstring(archive.read(name)) if name in archive.namelist() else None


# ---------------------------------------------------------------- Word


class _Word:
    def __init__(self, archive: zipfile.ZipFile):
        self.body = _xml(archive, "word/document.xml")
        if self.body is None:
            raise ValueError("not a Word document: it has no word/document.xml")
        self.links = {r.get("Id"): r.get("Target", "") for r in _children(_xml(archive, "word/_rels/document.xml.rels"))
                      if r.get("TargetMode") == "External"}
        self.parts = {r.get("Id"): r.get("Target", "") for r in _children(_xml(archive, "word/_rels/document.xml.rels"))
                      if r.get("TargetMode") != "External"}
        self.levels, self.lists, self.captions = self._styles(_xml(archive, "word/styles.xml"))
        self.found, self.alt = [], ""  # the pictures and captions of the block being read, see ``pictures``
        self.notes = {n.get(_W + "id"): self._block_text(n) for n in _children(_xml(archive, "word/footnotes.xml"))
                      if n.get(_W + "type") is None}

    @staticmethod
    def _styles(styles: ET.Element | None) -> tuple[dict[str, int], set[str], set[str]]:
        """(style id -> heading level, ids of list styles, ids of picture caption styles). A heading's level is in its name ("heading 2", in every
        language of Word), else the outline level it sets, else that of the style it is based on."""
        found, based, lists, captions = {}, {}, set(), set()
        for style in _children(styles):
            sid = style.get(_W + "styleId")
            name = _value(style.find(_W + "name")).lower()
            outline = _value(style.find(f"{_W}pPr/{_W}outlineLvl"))
            if name == "title":
                found[sid] = 1
            elif m := re.fullmatch(r"heading (\d)", name):
                found[sid] = min(int(m[1]), 6)
            elif outline.isdigit() and int(outline) < 6:
                found[sid] = int(outline) + 1
            if name == "caption":
                captions.add(sid)
            if style.find(f"{_W}pPr/{_W}numPr") is not None:
                lists.add(sid)
            based[sid] = _value(style.find(_W + "basedOn"))
        for sid in based:
            at, seen = sid, set()
            while at in based and at not in found and at not in seen:
                seen.add(at)
                at = based[at]
            if at in found:
                found[sid] = found[at]
        for sid in based:  # a caption style of the document's own, made from Word's
            if based[sid] in captions and "tab" not in sid.lower():
                captions.add(sid)
        return found, lists, captions

    def _inline(self, node: ET.Element) -> str:
        """The text of a paragraph or a part of it, with its links; not what a tracked change deleted."""
        out = []
        for child in node:
            tag = child.tag
            if tag == _W + "t":
                out.append(child.text or "")
            elif tag in (_W + "tab", _W + "br", _W + "cr"):
                out.append(" ")
            elif tag == _W + "noBreakHyphen":
                out.append("-")
            elif tag == _W + "footnoteReference" and self.notes.get(child.get(_W + "id")):
                out.append(f" (note: {self.notes[child.get(_W + 'id')]})")
            elif tag == _W + "hyperlink":
                text, target = self._inline(child), self.links.get(child.get(_R + "id"))
                out.append(f"[{text}]({target})" if text.strip() and target else text)
            elif tag == _W + "p":  # a paragraph within a drawing (a text box)
                out.append(f" {self._paragraph(child)} ")
            elif tag in _DRAWN:
                was, self.alt = self.alt, _alt(child) or self.alt
                out.append(self._inline(child))
                self.alt = was
            elif tag in (_BLIP, _IMAGEDATA):
                if part := self.parts.get(child.get(_R + "embed") or child.get(_R + "id")):
                    self.found.append((part, self.alt))
            elif tag not in (_W + "pPr", _W + "rPr", _W + "del", _W + "moveFrom", _FALLBACK):
                out.append(self._inline(child))
        return "".join(out)

    def _paragraph(self, p: ET.Element) -> str:
        """The text of a paragraph that is not a block of its own; notes it when it is a caption."""
        text = self._inline(p)
        if self._is_caption(_value(p.find(f"{_W}pPr/{_W}pStyle")), " ".join(text.split())):
            self.found.append((None, " ".join(text.split())))
        return text

    def _is_caption(self, style: str, text: str) -> bool:
        return bool(text) and (is_caption(text) or style in self.captions and not is_table_caption(text))

    def _block_text(self, node: ET.Element) -> str:
        return " ".join(" ".join(self._paragraph(p) for p in node.iter(_W + "p")).split())

    def _table(self, table: ET.Element) -> str:
        rows = [["".join(self._block_text(cell)).replace("|", "\\|") for cell in row.findall(_W + "tc")]
                for row in table.findall(_W + "tr")]
        rows = [r for r in rows if any(r)]
        if not rows:
            return ""
        width = max(map(len, rows))
        lines = ["| " + " | ".join(r + [""] * (width - len(r))) + " |" for r in rows]
        return "\n".join([lines[0], "|" + " --- |" * width, *lines[1:]])

    def blocks(self, node: ET.Element):
        """(is a list item, markdown) of every block, in document order."""
        for child in node:
            if child.tag == _W + "tbl":
                yield False, self._table(child)
            elif child.tag == _W + "p":
                text = " ".join(self._inline(child).split())
                props = child.find(_W + "pPr")
                style = _value(props.find(_W + "pStyle")) if props is not None else ""
                if self._is_caption(style, text):
                    self.found.append((None, text))
                level = self.levels.get(style)
                listed = style in self.lists or props is not None and props.find(_W + "numPr") is not None
                if level and text:
                    yield False, "#" * level + " " + text
                elif listed and text:
                    yield True, "- " + text
                else:
                    yield False, "\\" + text if text.startswith("#") else text
            elif child.tag not in (_W + "sectPr", _W + "del", _W + "moveFrom", _FALLBACK):
                yield from self.blocks(child)  # a content control or a tracked insertion around blocks


def _children(node: ET.Element | None) -> list[ET.Element]:
    return [] if node is None else list(node)


def _value(node: ET.Element | None) -> str:
    return "" if node is None else node.get(_W + "val", "")


def _pieces(blocks):
    """Each block with what goes before it: an empty line, or a line end between list items. An empty block is ""."""
    first, was_item = True, False
    for item, text in blocks:
        yield (("\n" if item and was_item else "" if first else "\n\n") + text) if text else ""
        if text:
            first, was_item = False, item


def _joined(blocks) -> str:
    text = "".join(_pieces(blocks))
    return text + "\n" if text else ""


def docx_markdown(raw: bytes, path: Path) -> str:
    """A Word document's headings, paragraphs, lists, tables, links and footnotes. Headers, footers and comments are
    left out; its pictures are for ``docx_pictures``."""
    word = _Word(_open(raw))
    return _joined(word.blocks(word.body))


def docx_pictures(raw: bytes, path: Path) -> tuple[str, list[dict]]:
    """(the text ``docx_markdown`` gives, the picture records of docmem.images), each with its "offset" in the text and
    its "part", the picture's file within the document. The caption is the paragraph in Word's caption style, or one that
    reads "Figure 3 ...", next to the picture: in the same paragraph or table, else below it, else above."""
    archive = _open(raw)
    word, blocks, found = _Word(archive), [], []
    word.found = []  # what footnotes show has its own list of files
    for block in word.blocks(word.body):
        blocks.append(block)
        found.append(word.found)
        word.found = []
    texts = [t for _, t in blocks]
    at, out, uses = 0, [], Counter(part for f in found for part, _ in f if part)
    for i, piece in enumerate(_pieces(blocks)):
        start = at + max(len(piece.encode("utf-8", "replace")) - len(texts[i].encode("utf-8", "replace")), 0)
        at += len(piece.encode("utf-8", "replace"))
        shown = [(part, alt) for part, alt in found[i] if part]
        caption = _caption_near(i, texts, found) if shown else ""
        for part, alt in dict.fromkeys(shown):
            if uses[part] > 3 and not caption:  # a logo or a warning sign
                continue
            if about := _picture_file(archive, raw, part):
                nearby = "" if caption or alt else words(" ".join(t for t in _text_near(i, texts)))
                out.append({**about, "offset": start, "caption": words(caption), "alt": words(alt), "nearby": nearby})
    return _joined(blocks), out


def _caption_near(i: int, texts: list[str], found: list) -> str:
    def caption(j):
        return next((text for part, text in found[j] if part is None), "")

    def pictures(j):
        return any(part for part, _ in found[j])

    if caption(i):
        return caption(i)
    below = next((j for j in range(i + 1, len(texts)) if texts[j]), None)
    if below is not None and caption(below) and not pictures(below):
        return caption(below)
    above = next((j for j in range(i - 1, -1, -1) if texts[j] or pictures(j)), None)
    # what is above belongs to a picture above it, if there is one
    if above is not None and caption(above) and not pictures(above) and not (above and pictures(above - 1)):
        return caption(above)
    return ""


def _text_near(i: int, texts: list[str]):
    """The text of the picture's own block, or of the ones around it."""
    if texts[i]:
        return [texts[i]]
    around = [next((t for t in reversed(texts[:i]) if t), ""), next((t for t in texts[i + 1:] if t), "")]
    return [words(t, 30) for t in around if not t.startswith("#")]


def _picture_file(archive: zipfile.ZipFile, raw: bytes, target: str) -> dict | None:
    name = posixpath.normpath(target.lstrip("/") if target.startswith("/") else "word/" + target)
    try:
        info = archive.getinfo(name)
    except KeyError:
        return None
    data = archive.read(info)
    width, height = image_size(data)
    if width and min(width, height) < 32:  # a bullet or a rule
        return None
    file = name.rsplit("/", 1)[-1]
    out = {"part": name, "file": file, "size": len(data), "width": width, "height": height,
           "mime": _PICTURES.get(file.rsplit(".", 1)[-1].lower()) or mimetypes.guess_type(file)[0] or ""}
    if info.compress_type == zipfile.ZIP_STORED:  # the file lies in the document as it is, after its zip header
        head = raw[info.header_offset:info.header_offset + 30]
        at = info.header_offset + 30 + int.from_bytes(head[26:28], "little") + int.from_bytes(head[28:30], "little")
        if raw[at:at + len(data)] == data:
            out["at"] = (at, len(data))
    return out


def docx_picture(raw: bytes, part: str) -> bytes | None:
    archive = _open(raw)
    return archive.read(part) if part in archive.namelist() else None


def _alt(node: ET.Element) -> str:
    """What the author wrote about a picture: on the drawing, or on an older kind of shape. Not Word's own guess, nor the
    path of the file it came from, which Word fills in and which says where on whose computer it was."""
    text = node.get("alt", "") or next((n.get("descr", "") for n in node if n.tag.endswith(("}docPr", "}nvPicPr"))
                                        for n in (n, *n) if n.get("descr")), "")
    return "" if "generated" in text and "automatically" in text or _FILE_NAME.search(text) else " ".join(text.split())


def image_size(data: bytes) -> tuple[int, int]:
    """(width, height) in pixels of a PNG, GIF, BMP or JPEG; 0 when not known."""
    def number(at, n=2, order="big"):
        return int.from_bytes(data[at:at + n], order)

    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return number(16, 4), number(20, 4)
    if data[:4] == b"GIF8":
        return number(6, 2, "little"), number(8, 2, "little")
    if data[:2] == b"BM":
        height = int.from_bytes(data[22:26], "little", signed=True)  # negative: stored from the top
        return number(18, 4, "little"), abs(height)
    if data[:2] == b"\xff\xd8":
        at = 2
        while at + 9 < len(data) and data[at] == 0xFF:
            kind = data[at + 1]
            if 0xC0 <= kind <= 0xCF and kind not in (0xC4, 0xC8, 0xCC):  # the frame header
                return number(at + 7), number(at + 5)
            at += 1 if kind == 0xFF else 2 + number(at + 2)
    return 0, 0


# ---------------------------------------------------------------- Visio


def vsdx_markdown(raw: bytes, path: Path) -> str:
    """A Visio drawing, page by page: the texts of its shapes and what is connected to what. A connection that the
    file does not state, only the drawing's geometry suggests, is marked."""
    return _joined(_visio(raw, path)[0])


def _visio(raw: bytes, path: Path) -> tuple[list, list[tuple]]:
    """(the blocks of the text, and per page that shows something: it, its texts and its first block, None without one)"""
    from .vsdx_extract import extract_vsdx

    _open(raw).close()
    blocks, pages = [], []
    for page in extract_vsdx(path, raw).pages:
        texts = list(dict.fromkeys(t for s in page.shapes if (t := " ".join(s.text.split()))))
        edges = [_edge(e, note) for found, note in ((page.edges, ""), (page.inferred_edges, " (from its position)"))
                 for e in found]
        edges = list(dict.fromkeys(e for e in edges if e))
        if not page.empty:
            pages.append((page, texts, len(blocks) if texts or edges else None))
        if texts or edges:
            blocks.append((False, "## " + (" ".join(page.page_name.split()) or f"Page {page.page_num}")))
            blocks += [(True, f"- {t}") for t in texts]
        if edges:
            blocks += [(False, "Connections:"), *((True, f"- {e}") for e in edges)]
    return blocks, pages


def vsdx_pictures(raw: bytes, path: Path) -> tuple[str, list[dict]]:
    """(the text ``vsdx_markdown`` gives, one record per page). A page is found by its name and the texts in it; it is
    drawn when it is wanted (``vsdx_picture``), so a scan needs no LibreOffice. A background is drawn with its pages."""
    blocks, pages = _visio(raw, path)
    starts, at = [], 0
    for (_, text), piece in zip(blocks, _pieces(blocks)):
        at += len(piece.encode("utf-8", "replace"))
        starts.append(at - len(text.encode("utf-8", "replace")))
    with _open(raw) as archive:
        numbers = _page_numbers(archive)
    out = []
    for page, texts, block in pages:
        number, background = numbers.get(page.file, (page.page_num, False))
        if background:
            continue
        name = " ".join(page.page_name.split()) or f"Page {page.page_num}"
        where = {"path": [name]} if block is None else {"offset": starts[block], "page_name": name}
        out.append({**where, "part": f"page={number}", "file": f"{path.stem} - {name}.png", "mime": "image/png",
                    "nearby": words(" ".join(texts), 120)})
    return _joined(blocks), out


def _page_numbers(archive: zipfile.ZipFile) -> dict[str, tuple[int, bool]]:
    """page file -> (its place in the drawing from 1, whether it is a background)"""
    from .vsdx_extract import page_list

    return {file: (i, background) for i, (file, _, background) in enumerate(page_list(archive), 1)}


def vsdx_picture(raw: bytes, part: str) -> bytes | None:
    """A page as a PNG, drawn by LibreOffice and cut to what is on it. None for an empty page; OSError when LibreOffice
    is not there or cannot draw it."""
    import pymupdf

    number = int(part.removeprefix("page="))
    with _open(raw) as archive:
        pages = list(_page_numbers(archive).values())
    if isinstance(pdf := _drawn(raw), str):
        raise OSError(pdf)
    with pymupdf.open(stream=pdf, filetype="pdf") as doc:
        if not pages:
            pages = [(i + 1, False) for i in range(len(doc))]
        if len(pages) != len(doc):
            raise OSError(f"LibreOffice drew {len(doc)} pages of a drawing that has {len(pages)}")
        # it puts the backgrounds last
        page = doc[[n for n, _ in sorted(pages, key=lambda p: p[1])].index(number)]
        boxes, area = [pymupdf.Rect(box) for _, box in page.get_bboxlog()], pymupdf.Rect()
        for box in boxes:
            if not box.contains(page.rect + (1, 1, -1, -1)):  # the paper itself
                area |= box
        if area.is_empty:
            if len(boxes) < 2:
                return None
            area = page.rect
        area = (area + (-6, -6, 6, 6)) & page.rect
        return page.get_pixmap(clip=area, dpi=int(min(_VISIO_DPI, _VISIO_PIXELS * 72 / max(area.width, area.height)))).tobytes("png")


@lru_cache(maxsize=1)
def _drawn(raw: bytes) -> bytes | str:
    """The drawing as a PDF, or why there is none; kept for its next page."""
    from .libreoffice_convert import prepare_pdf_input

    with tempfile.TemporaryDirectory(prefix="docmem_visio_") as folder:
        file = Path(folder) / "drawing.vsdx"
        file.write_bytes(raw)
        try:
            pdf, made = prepare_pdf_input(file)
        except RuntimeError as e:
            return " ".join(str(e).split())
        with made:
            return pdf.read_bytes()


def _edge(edge, note: str) -> str:
    ends = [" ".join(t.split()) for t in (edge.from_text, edge.to_text)]
    label = " ".join(edge.label.split())
    return f"{ends[0]} -> {ends[1]}{f': {label}' if label else ''}{note}" if all(ends) else ""


# ---------------------------------------------------------------- samples (tests/test_reader_contract.py)


_GIF = b"GIF89a@\x00@\x00\x80\x00\x00\xff\xff\xff\x00\x00\x00,\x00\x00\x00\x00@\x00@\x00\x00\x02F\x84\x8f\xa9;"  # 64 by 64


def _zipped(files: dict[str, str | bytes]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        for name, text in files.items():
            archive.writestr(zipfile.ZipInfo(name), text)
    return out.getvalue()


def docx_sample() -> tuple[str, bytes]:
    def p(text, style="", more=""):
        style = f'<w:pStyle w:val="{style}"/>' if style else ""
        return f"<w:p><w:pPr>{style}{more}</w:pPr><w:r><w:t>{text}</w:t></w:r></w:p>"

    item = '<w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr>'
    cell = "<w:tc><w:p><w:r><w:t>{}</w:t></w:r></w:p></w:tc>"
    rows = "".join("<w:tr>" + "".join(cell.format(c) for c in r) + "</w:tr>"
                   for r in (("Model", "Flow"), ("P40", "40 m³/h")))
    names = (f'xmlns:w="{_W[1:-1]}" xmlns:r="{_R[1:-1]}" xmlns:a="{_BLIP[1:-5]}" xmlns:wp="{_DRAWN[0][1:-7]}"')
    body = "".join([
        p("Pump P40", "Titel"), p("The pump moves cooling water at 5 °C."), p("Parts", "Kop1"),
        p("Impeller, cast bronze", more=item), p("Shaft seal", more=item),
        '<w:p><w:r><w:t xml:space="preserve">See the </w:t></w:r><w:hyperlink r:id="rId1"><w:r><w:t>P20 page</w:t></w:r>'
        '</w:hyperlink><w:r><w:t>.</w:t><w:footnoteReference w:id="2"/></w:r>'
        "<w:del><w:r><w:delText>Old text.</w:delText></w:r></w:del></w:p>",
        '<w:p><w:r><w:drawing><wp:inline><wp:docPr id="1" name="Picture 1" descr="The pump, cut open"/><a:graphic>'
        '<a:blip r:embed="rId2"/></a:graphic></wp:inline></w:drawing></w:r></w:p>',
        p("Ratings", "Kop1"), f"<w:tbl>{rows}</w:tbl>"])
    return "pump.docx", _zipped({
        "word/document.xml": f"<w:document {names}><w:body>{body}<w:sectPr/></w:body></w:document>",
        "word/styles.xml": f'<w:styles {names}><w:style w:styleId="Titel"><w:name w:val="Title"/></w:style>'
                           '<w:style w:styleId="Kop1"><w:name w:val="heading 2"/></w:style></w:styles>',
        "word/footnotes.xml": f'<w:footnotes {names}><w:footnote w:id="0" w:type="separator"><w:p/></w:footnote>'
                              '<w:footnote w:id="2"><w:p><w:r><w:t>Out of production.</w:t></w:r></w:p></w:footnote>'
                              "</w:footnotes>",
        "word/_rels/document.xml.rels":
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship '
            'Id="rId1" Target="https://example.org/p20" TargetMode="External" Type="hyperlink"/>'
            '<Relationship Id="rId2" Target="media/image1.gif" Type="image"/></Relationships>',
        "word/media/image1.gif": _GIF})


def vsdx_sample() -> tuple[str, bytes]:
    names = 'xmlns="http://schemas.microsoft.com/office/visio/2012/main"'

    def box(sid, text, x):
        cells = "".join(f'<Cell N="{n}" V="{v}"/>' for n, v in
                        (("PinX", x), ("PinY", 2), ("Width", 2), ("Height", 1), ("LocPinX", 1), ("LocPinY", 0.5)))
        return f'<Shape ID="{sid}" Type="Shape" NameU="Box.{sid}"><Text>{text}</Text>{cells}</Shape>'

    wire = "".join(f'<Cell N="{n}" V="{v}"/>' for n, v in (("BeginX", 3), ("BeginY", 2), ("EndX", 7), ("EndY", 2)))
    return "cooling.vsdx", _zipped({
        "visio/pages/pages.xml": f'<Pages {names}><Page ID="0" Name="Kühlkreis" NameU="Kühlkreis"/></Pages>',
        "visio/pages/page1.xml":
            f'<PageContents {names}><Shapes>{box(1, "Pump P40 with motor", 2)}{box(2, "Heat exchanger, 7.5 kW", 8)}'
            f'<Shape ID="3" Type="Shape" NameU="Dynamic connector"><OneD/>{wire}<Text>coolant</Text></Shape></Shapes>'
            '<Connects><Connect FromSheet="3" FromCell="BeginX" ToSheet="1"/>'
            '<Connect FromSheet="3" FromCell="EndX" ToSheet="2"/></Connects></PageContents>'})
