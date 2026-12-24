"""Pluggable file readers: turn a file format into markdown that ``docmem scan`` cuts like any other page.

A reader is a deterministic function from a file's bytes to markdown text. The scanner cuts that text
into sections and passages (``scan.scan_bytes``) and records the reader's name as the document's
``extractor``; a later read-back renders the file again with the same reader and slices the same byte
range, so a quote is verified against exactly what was indexed. That contract is checked for every
registered reader by ``tests/test_reader_contract.py``.

Built-in readers: ``html`` (headings, paragraphs, lists, tables, links), ``rst`` (underlined
headings), ``pdf`` (page text with headings from font size, PyMuPDF) and ``csv``, ``excel`` and
``arxml`` (the row renderers of ``docmem.structured``), and ``reqif`` (ReqIF 1.2 ``.reqif``/``.reqifz`` from
Polarion or DOORS: one section per requirement, headed by its ID; ``docmem.reqif``), and ``docx`` and ``visio``
(Word documents and Visio drawings; ``docmem.office``).

Adding a format without touching docmem: publish a ``Reader`` under the ``docmem.readers`` entry
point group, for example in your package's ``pyproject.toml``::

    [project.entry-points."docmem.readers"]
    step = "mypkg.step_reader:READER"

or call ``register(Reader(...))`` before scanning. ``docmem scan --reader NAME`` (or ``--reader all``)
then scans files with the reader's suffixes too; ``docmem scan --list-readers`` lists them.
"""
from __future__ import annotations

import hashlib
import html
import re
from dataclasses import dataclass, field
from functools import lru_cache
from html.parser import HTMLParser
from pathlib import Path
from typing import Callable


@dataclass(frozen=True)
class Reader:
    """``name`` is the reader's id and the extractor recorded on each document (``html-md/1``); bump the
    number when the rendering changes, so passages indexed with the old one read back as ``changed``.
    ``render(raw, path)`` returns markdown; it must depend on the bytes only (and the path's name)."""
    name: str
    short: str
    suffixes: tuple[str, ...]
    render: Callable[[bytes, Path], str]
    description: str = ""
    links: bool = True  # read markdown links from the rendered text
    sample: Callable[[], tuple[str, bytes]] | None = field(default=None, compare=False)  # (file name, bytes)


_REGISTRY: dict[str, Reader] = {}
_LOADED = False


def register(reader: Reader) -> Reader:
    """Add (or replace) a reader. Returns it, so a module can do ``READER = register(Reader(...))``."""
    _REGISTRY[reader.name] = reader
    return reader


def _load():
    global _LOADED
    if _LOADED:
        return
    _LOADED = True
    _builtins()
    try:
        from importlib.metadata import entry_points
        for ep in entry_points(group="docmem.readers"):
            obj = ep.load()
            for r in (obj if isinstance(obj, (list, tuple)) else [obj]):
                if isinstance(r, Reader):
                    register(r)
    except Exception as exc:  # a broken plugin must not break scanning of the built-in formats
        import sys
        print(f"docmem readers: entry point failed: {exc}", file=sys.stderr)


def all_readers() -> list[Reader]:
    _load()
    return sorted(_REGISTRY.values(), key=lambda r: r.short)


def get(name: str | None) -> Reader | None:
    """A reader by extractor id (``html-md/1``) or short name (``html``)."""
    if not name:
        return None
    _load()
    return _REGISTRY.get(name) or next((r for r in _REGISTRY.values() if r.short == name), None)


def select(names) -> list[Reader]:
    """The readers named on the command line (``all`` = every registered reader)."""
    _load()
    names = [n for n in (names or []) if n]
    if "all" in names:
        return all_readers()
    out = []
    for n in names:
        r = get(n)
        if r is None:
            raise SystemExit(f"docmem: no reader named {n!r} (have: {', '.join(r.short for r in all_readers())})")
        out.append(r)
    return out


def for_path(path: Path, readers) -> Reader | None:
    suffix = Path(path).suffix.lower()
    return next((r for r in readers if suffix in r.suffixes), None)


def render_file(path: Path, reader: Reader) -> tuple[bytes, bytes]:
    """(raw file bytes, rendered markdown bytes)."""
    raw = Path(path).read_bytes()
    return raw, reader.render(raw, Path(path)).encode("utf-8")


def read_local(uri: str, doc_sha256: str | None, extractor: str):
    """Read-back for ``scan.scan_file`` documents made by a reader: render the file again. Returns
    (markdown bytes, status) with status ok, missing, changed (the file) or unknown (no such reader)."""
    from . import store
    reader = get(extractor)
    if reader is None:
        return None, "unknown"
    path = store.uri_path(uri)
    try:
        at = path.stat()
        return _rendered(reader, path, doc_sha256, at.st_mtime_ns, at.st_size)
    except (FileNotFoundError, NotADirectoryError):
        return None, "missing"


@lru_cache(maxsize=16)
def _rendered(reader: Reader, path: Path, doc_sha256: str | None, mtime_ns: int, size: int):
    """A question reads many passages of one document: render it once while the file stays as it is."""
    raw = path.read_bytes()
    if doc_sha256 and hashlib.sha256(raw).hexdigest() != doc_sha256:
        return None, "changed"
    return reader.render(raw, path).encode("utf-8"), "ok"


clear_cache = _rendered.cache_clear


# ---------------------------------------------------------------- HTML

class _HtmlToMarkdown(HTMLParser):
    """A small, dependency-free HTML to markdown converter: headings, paragraphs, line breaks, lists,
    tables (pipe tables), links and emphasis. Scripts, styles, navigation and footers are skipped."""
    SKIP = {"script", "style", "noscript", "nav", "footer", "svg", "template", "form", "button"}
    BLOCK = {"p", "div", "section", "article", "main", "header", "blockquote", "pre", "figure", "figcaption", "dl", "dt", "dd",
             "address", "details", "summary"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.buf: list[str] = []
        self.skip = 0
        self.title: str | None = None
        self.in_title = False
        self.lists: list[str] = []
        self.href: list[str | None] = []
        self.table: list[list[str]] | None = None
        self.row: list[str] | None = None
        self.cell: list[str] | None = None
        self.heading = 0

    def _text(self, s: str):
        if self.cell is not None:
            self.cell.append(s)
        else:
            self.buf.append(s)

    def _flush(self, prefix: str = ""):
        text = re.sub(r"[ \t\r\n]+", " ", "".join(self.buf)).strip()
        self.buf = []
        if text:
            self.out.append(prefix + text)

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
            return
        if self.skip:
            return
        if tag == "title":
            self.in_title = True
        elif re.fullmatch(r"h[1-6]", tag):
            self._flush()
            self.heading = int(tag[1])
        elif tag in ("ul", "ol"):
            self._flush()
            self.lists.append(tag)
        elif tag == "li":
            self._flush(self._li_prefix())
        elif tag == "br":
            self._text("\n")
        elif tag == "table":
            self._flush()
            self.table = []
        elif tag == "tr" and self.table is not None:
            self.row = []
        elif tag in ("td", "th") and self.row is not None:
            self.cell = []
        elif tag == "a":
            self.href.append(dict(attrs).get("href"))
            self._text("[")
        elif tag in ("strong", "b"):
            self._text("**")
        elif tag in self.BLOCK:
            self._flush(self._li_prefix() if self.lists else "")

    def _li_prefix(self) -> str:
        depth = max(len(self.lists) - 1, 0)
        return "  " * depth + ("1. " if self.lists and self.lists[-1] == "ol" else "- ")

    def handle_endtag(self, tag):
        if tag in self.SKIP:
            self.skip = max(self.skip - 1, 0)
            return
        if self.skip:
            return
        if tag == "title":
            self.in_title = False
        elif re.fullmatch(r"h[1-6]", tag) and self.heading:
            self._flush("#" * self.heading + " ")
            self.heading = 0
        elif tag in ("ul", "ol"):
            self._flush(self._li_prefix())
            if self.lists:
                self.lists.pop()
        elif tag == "li":
            self._flush(self._li_prefix())
        elif tag in ("td", "th") and self.cell is not None and self.row is not None:
            self.row.append(re.sub(r"\s+", " ", "".join(self.cell)).strip().replace("|", "\\|"))
            self.cell = None
        elif tag == "tr" and self.row is not None and self.table is not None:
            if any(c for c in self.row):
                self.table.append(self.row)
            self.row = None
        elif tag == "table" and self.table is not None:
            rows, self.table = self.table, None
            if rows:
                width = max(len(r) for r in rows)
                rows = [r + [""] * (width - len(r)) for r in rows]
                lines = ["| " + " | ".join(rows[0]) + " |", "|" + " --- |" * width]
                lines += ["| " + " | ".join(r) + " |" for r in rows[1:]]
                self.out.append("\n".join(lines))
        elif tag == "a":
            href = self.href.pop() if self.href else None
            self._text(f"]({href})" if href and not href.startswith(("javascript:", "#")) else "]")
        elif tag in ("strong", "b"):
            self._text("**")
        elif tag in self.BLOCK:
            self._flush(self._li_prefix() if self.lists else "")

    def handle_data(self, data):
        if self.skip:
            return
        if self.in_title:
            self.title = ((self.title or "") + data).strip()
            return
        self._text(data)

    def markdown(self) -> str:
        self._flush()
        parts = [re.sub(r"\[\]\([^)]*\)|\[\s*\]", "", p).replace("****", "").strip() for p in self.out]
        parts = [p for p in parts if p and p not in ("-", "1.")]
        if self.title and not any(p.startswith("# ") for p in parts):
            parts.insert(0, "# " + self.title)
        return "\n\n".join(parts) + "\n"


def html_markdown(raw: bytes, path: Path) -> str:
    text = raw.decode("utf-8", "replace")
    p = _HtmlToMarkdown()
    p.feed(text)
    p.close()
    return html.unescape(p.markdown())


def _html_sample():
    return "page.html", (
        b"<html><head><title>Pump P40</title><script>var x=1;</script></head><body><nav>Home | About</nav>"
        b"<h1>Pump P40</h1><p>The P40 pumps <b>40 m3/h</b> at 6 bar. See the <a href='p20.html'>P20</a>.</p>"
        b"<h2>Components</h2><ul><li>Impeller, cast bronze</li><li>Motor, 7.5 kW</li></ul>"
        b"<h2>Ratings</h2><table><tr><th>Model</th><th>Flow</th></tr><tr><td>P20</td><td>20 m3/h</td></tr>"
        b"<tr><td>P40</td><td>40 m3/h</td></tr></table><footer>(c) 2026</footer></body></html>")


# ---------------------------------------------------------------- reStructuredText

_RST_ADORN = re.compile(r"^([=\-~^\"'`#*+:._])\1{2,}\s*$")


def rst_markdown(raw: bytes, path: Path) -> str:
    """Underlined (and over/underlined) reST headings become markdown headings, levels in order of first
    use as the reST spec says; everything else is kept as text."""
    lines = raw.decode("utf-8", "replace").splitlines()
    order: list[str] = []
    out: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        nxt = lines[i + 1] if i + 1 < len(lines) else ""
        over = _RST_ADORN.match(line)
        if over and i + 2 < len(lines) and lines[i + 1].strip() and _RST_ADORN.match(lines[i + 2]) \
                and lines[i + 2].strip()[0] == line.strip()[0]:
            key = "o" + line.strip()[0]
            title = lines[i + 1].strip()
            i += 3
        elif line.strip() and not over and _RST_ADORN.match(nxt) and len(nxt.strip()) >= len(line.strip()) - 1:
            key = nxt.strip()[0]
            title = line.strip()
            i += 2
        else:
            out.append(line)
            i += 1
            continue
        if key not in order:
            order.append(key)
        out.append("#" * min(order.index(key) + 1, 6) + " " + title)
    return "\n".join(out).rstrip("\n") + "\n"


def _rst_sample():
    return "guide.rst", (b"Pump guide\n==========\n\nThe P-series pumps share one platform.\n\n"
                         b"Installation\n------------\n\nMount the P40 on a level base.\n\n"
                         b"Electrical\n~~~~~~~~~~\n\nThe motor needs 400 V.\n\nMaintenance\n-----------\n\n"
                         b"Replace the seal every 2000 h.\n")


# ---------------------------------------------------------------- PDF

def pdf_markdown(raw: bytes, path: Path) -> str:
    """Page text from PyMuPDF. A short line set in a clearly larger font than the page's body text is a
    heading (larger font = higher level); each page without a heading on top starts with ``## Page N``."""
    import pymupdf

    doc = pymupdf.open(stream=raw, filetype="pdf")
    pages = []
    sizes: list[float] = []
    for page in doc:
        lines = []
        for block in page.get_text("dict").get("blocks", []):
            if block.get("type") != 0:
                continue
            for ln in block.get("lines", []):
                text = "".join(s.get("text", "") for s in ln.get("spans", [])).strip()
                if not text:
                    continue
                size = max((s.get("size", 0) for s in ln.get("spans", [])), default=0)
                lines.append((round(size, 1), text, block.get("number", 0)))
                sizes.extend([round(size, 1)] * len(text))
        pages.append(lines)
    if not sizes:
        return ""
    body = sorted(sizes)[len(sizes) // 2]
    head_sizes = sorted({s for p in pages for s, t, _ in p if s >= body * 1.25 and len(t.split()) <= 14},
                        reverse=True)
    level = {s: min(i + 1, 5) for i, s in enumerate(head_sizes)}
    out = []
    for n, lines in enumerate(pages, 1):
        if not lines or lines[0][0] not in level:
            out.append(f"## Page {n}")
        para, last_block = [], None
        for size, text, blk in lines:
            if size in level:
                if para:
                    out.append(" ".join(para)); para = []
                out.append("#" * level[size] + " " + text)
                last_block = None
                continue
            if last_block is not None and blk != last_block and para:
                out.append(" ".join(para)); para = []
            para.append(text)
            last_block = blk
        if para:
            out.append(" ".join(para))
    return "\n\n".join(out) + "\n"


def _pdf_sample():
    import pymupdf

    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Pump P40 datasheet", fontsize=20)
    page.insert_text((72, 110), "Ratings", fontsize=15)
    page.insert_text((72, 140), "The P40 delivers 40 m3/h at 6 bar.", fontsize=10)
    page.insert_text((72, 155), "Its motor is rated 7.5 kW.", fontsize=10)
    page = doc.new_page()
    page.insert_text((72, 72), "Maintenance", fontsize=15)
    page.insert_text((72, 100), "Replace the seal every 2000 h.", fontsize=10)
    return "datasheet.pdf", doc.tobytes(deflate=False, garbage=0, no_new_id=True)


# ---------------------------------------------------------------- structured rows (docmem.structured)

def _structured(extractor: str):
    def render(raw: bytes, path: Path) -> str:
        from . import scan, structured
        label = scan.file_label(path, path.name) if extractor in (structured.CSV, structured.CSV_JSON) else None
        return structured.render(raw, extractor, label)
    return render


def _csv_sample():
    return "cards.csv", b"name,processor,count\nbattery,none,2\nsolar,MSP430,4\n"


def _reqif_render(raw: bytes, path: Path) -> str:
    from .reqif import reqif_markdown
    return reqif_markdown(raw, path)


def _reqif_sample():
    from .reqif import reqif_sample
    return reqif_sample()


def _builtins():
    from . import office, structured
    register(Reader("reqif-md/1", "reqif", (".reqif", ".reqifz"), _reqif_render,
                    "ReqIF 1.2 requirements (Polarion, DOORS): one section per requirement, headed by its ID",
                    sample=_reqif_sample))
    register(Reader("html-md/1", "html", (".html", ".htm", ".xhtml"), html_markdown,
                    "HTML pages: headings, paragraphs, lists, tables and links (no scripts, navigation or footers)",
                    sample=_html_sample))
    register(Reader("rst-md/1", "rst", (".rst",), rst_markdown, "reStructuredText: underlined headings",
                    sample=_rst_sample))
    register(Reader("pdf-text/1", "pdf", (".pdf",), pdf_markdown,
                    "PDF text (PyMuPDF), headings from font size, one section per page otherwise", links=False,
                    sample=_pdf_sample))
    register(Reader("docx-md/1", "docx", (".docx", ".docm"), office.docx_markdown,
                    "Word documents: headings, paragraphs, lists, tables, links and footnotes",
                    sample=office.docx_sample))
    register(Reader("vsdx-md/1", "visio", (".vsdx", ".vsdm"), office.vsdx_markdown,
                    "Visio drawings: per page, the shapes' texts and what is connected to what", links=False,
                    sample=office.vsdx_sample))
    register(Reader(structured.CSV, "csv", (".csv",), _structured(structured.CSV), "CSV: one row per passage",
                    sample=_csv_sample))
    register(Reader(structured.EXCEL, "excel", (".xlsx", ".xlsm"), _structured(structured.EXCEL), "Excel rows"))
    register(Reader(structured.ARXML, "arxml", (".arxml",), _structured(structured.ARXML), "AUTOSAR ARXML elements"))
