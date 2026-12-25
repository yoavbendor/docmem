"""Word and Visio files as markdown, for ``docmem.readers``: read from the file's own XML, standard library only.

A document is converted as a whole, and a passage is a byte range of the result. So the result must depend on the
file's bytes alone and stay the same: raise the reader's number in ``readers`` when a change here alters it.
"""

from __future__ import annotations

import io
from pathlib import Path
import re
from xml.etree import ElementTree as ET
import zipfile

MAX_UNZIPPED = 256 * 1024 * 1024  # a file that unpacks to more is refused (zip bomb)

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"  # the same content once more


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
        self.levels, self.lists = self._styles(_xml(archive, "word/styles.xml"))
        self.notes = {n.get(_W + "id"): self._block_text(n) for n in _children(_xml(archive, "word/footnotes.xml"))
                      if n.get(_W + "type") is None}

    @staticmethod
    def _styles(styles: ET.Element | None) -> tuple[dict[str, int], set[str]]:
        """(style id -> heading level, ids of list styles). A heading's level is in its name ("heading 2", in every
        language of Word), else the outline level it sets, else that of the style it is based on."""
        found, based, lists = {}, {}, set()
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
        return found, lists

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
                out.append(f" {self._inline(child)} ")
            elif tag not in (_W + "pPr", _W + "rPr", _W + "del", _W + "moveFrom", _FALLBACK):
                out.append(self._inline(child))
        return "".join(out)

    def _block_text(self, node: ET.Element) -> str:
        return " ".join(" ".join(self._inline(p) for p in node.iter(_W + "p")).split())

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


def _joined(blocks) -> str:
    """Blocks with an empty line between them, list items on lines that follow each other."""
    out, was_item = [], False
    for item, text in blocks:
        if text:
            out.append(("\n" if item and was_item else "\n\n" if out else "") + text)
            was_item = item
    return "".join(out) + "\n" if out else ""


def docx_markdown(raw: bytes, path: Path) -> str:
    """A Word document's headings, paragraphs, lists, tables, links and footnotes. Headers, footers, comments and
    pictures are left out."""
    word = _Word(_open(raw))
    return _joined(word.blocks(word.body))


# ---------------------------------------------------------------- Visio


def vsdx_markdown(raw: bytes, path: Path) -> str:
    """A Visio drawing, page by page: the texts of its shapes and what is connected to what. A connection that the
    file does not state, only the drawing's geometry suggests, is marked."""
    from .vsdx_extract import extract_vsdx

    _open(raw).close()
    blocks = []
    for page in extract_vsdx(path, raw).pages:
        texts = list(dict.fromkeys(t for s in page.shapes if (t := " ".join(s.text.split()))))
        edges = [_edge(e, note) for found, note in ((page.edges, ""), (page.inferred_edges, " (from its position)"))
                 for e in found]
        edges = list(dict.fromkeys(e for e in edges if e))
        if texts or edges:
            blocks.append((False, "## " + (" ".join(page.page_name.split()) or f"Page {page.page_num}")))
            blocks += [(True, f"- {t}") for t in texts]
        if edges:
            blocks += [(False, "Connections:"), *((True, f"- {e}") for e in edges)]
    return _joined(blocks)


def _edge(edge, note: str) -> str:
    ends = [" ".join(t.split()) for t in (edge.from_text, edge.to_text)]
    label = " ".join(edge.label.split())
    return f"{ends[0]} -> {ends[1]}{f': {label}' if label else ''}{note}" if all(ends) else ""


# ---------------------------------------------------------------- samples (tests/test_reader_contract.py)


def _zipped(files: dict[str, str]) -> bytes:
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
    names = f'xmlns:w="{_W[1:-1]}" xmlns:r="{_R[1:-1]}"'
    body = "".join([
        p("Pump P40", "Titel"), p("The pump moves cooling water at 5 °C."), p("Parts", "Kop1"),
        p("Impeller, cast bronze", more=item), p("Shaft seal", more=item),
        '<w:p><w:r><w:t xml:space="preserve">See the </w:t></w:r><w:hyperlink r:id="rId1"><w:r><w:t>P20 page</w:t></w:r>'
        '</w:hyperlink><w:r><w:t>.</w:t><w:footnoteReference w:id="2"/></w:r>'
        "<w:del><w:r><w:delText>Old text.</w:delText></w:r></w:del></w:p>",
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
            'Id="rId1" Target="https://example.org/p20" TargetMode="External" Type="hyperlink"/></Relationships>'})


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
