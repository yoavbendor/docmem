"""ReqIF 1.2 reader (Polarion and IBM DOORS exports): one markdown section per requirement, headed by its ID.

``reqif_markdown`` renders a ``.reqif`` document, or a ``.reqifz`` archive (every ``.reqif`` member, in name
order), as markdown: ``#`` the document title, ``##`` each specification, and each specification object at its
hierarchy depth as a heading ``<ID> <title>``, with its text, its other attributes and its relations under it.
Standard library only (ElementTree, zipfile).
"""
from __future__ import annotations

import io
import re
import xml.etree.ElementTree as ET
import zipfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

ID_NAMES = ("ReqIF.ForeignID", "Absolute Number")
TITLE_NAMES = ("ReqIF.ChapterName", "Object Heading", "ReqIF.Name", "Title")
BODY_NAMES = ("ReqIF.Text", "Object Text", "Description", "ReqIF.Description")

XHTML, ENUM = "XHTML", "ENUMERATION"
MAX_UNZIPPED = 256 * 1024 * 1024  # a .reqifz whose documents unpack to more is refused (zip bomb)
_DEF, _VAL = "ATTRIBUTE-DEFINITION-", "ATTRIBUTE-VALUE-"
_BLOCK = {"p", "div", "blockquote", "pre", "section", "article", "header", "footer", "figure", "figcaption",
          "dl", "dt", "dd", "address"}
_HEAD = {"h1", "h2", "h3", "h4", "h5", "h6"}
_LISTS = {"ul", "ol"}
_SKIP = {"style", "script"}
_BR = "\x00"  # line break marker inside inline text, turned into "\n" by _tidy


# ---------------------------------------------------------------- XML helpers

def _local(tag) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _child(el, name):
    if el is None:
        return None
    for c in el:
        if _local(c.tag) == name:
            return c
    return None


def _path(el, *names):
    for n in names:
        el = _child(el, n)
    return el


def _ref(el, *names) -> str:
    t = _path(el, *names)
    return (t.text or "").strip() if t is not None else ""


def _def_ref(v) -> str:
    """The attribute definition id a value points at: the text of its DEFINITION/<...-REF> child."""
    d = _child(v, "DEFINITION")
    if d is None:
        return ""
    for c in d:
        if isinstance(c.tag, str):
            return (c.text or "").strip()
    return ""


def _one_line(s: str) -> str:
    return " ".join((s or "").split())


def _heading_text(s: str) -> str:
    """One line, and no leading '#' (it would start a new section)."""
    return re.sub(r"^[#\s]+", "", _one_line(s))


# ---------------------------------------------------------------- XHTML to markdown

def _tidy(s: str) -> str:
    s = re.sub(r"[ \t\r\n\f\v]+", " ", s)
    s = re.sub(r" ?\x00 ?", "\n", s)
    text = "\n".join(ln.strip() for ln in s.split("\n"))
    text = re.sub(r"\n{2,}", "\n", text).strip()
    return re.sub(r"(?m)^#", r"\\#", text)  # a line of body text never starts a heading


def _flush(buf: list, out: list):
    text = _tidy("".join(buf))
    buf.clear()
    if text:
        out.append(text)


def _children(node, buf: list, out: list):
    if node.text:
        buf.append(node.text)
    for child in node:
        if isinstance(child.tag, str):
            _emit(child, buf, out)
        if child.tail:
            buf.append(child.tail)


def _emit(node, buf: list, out: list):
    tag = _local(node.tag)
    if tag in _SKIP:
        return
    if tag == "br":
        buf.append(_BR)
        return
    if tag in _LISTS:
        _flush(buf, out)
        lst = _list(node, tag == "ol")
        if lst:
            out.append(lst)
        return
    if tag == "table":
        _flush(buf, out)
        tbl = _table(node)
        if tbl:
            out.append(tbl)
        return
    if tag in _BLOCK or tag in _HEAD:
        _flush(buf, out)
        sub_buf, sub_out = [], []
        _children(node, sub_buf, sub_out)
        _flush(sub_buf, sub_out)
        if tag in _HEAD:  # headings in body text become bold lines, so they do not cut sections
            out.extend("**" + _one_line(b) + "**" for b in sub_out)
        else:
            out.extend(sub_out)
        return
    if tag in ("b", "strong", "i", "em"):
        mark = "**" if tag in ("b", "strong") else "*"
        inner: list = []
        _children(node, inner, out)
        s = "".join(inner)
        core = s.strip()
        if core:
            lead = s[:len(s) - len(s.lstrip())]
            trail = s[len(s.rstrip()):]
            buf.append(f"{lead}{mark}{core}{mark}{trail}")
        return
    if tag in ("object", "img"):
        name = next((node.get(k) for k in ("data", "alt", "src", "name") if node.get(k)), "image")
        buf.append(f"[image: {_one_line(name)}]")
        return
    _children(node, buf, out)  # span, a, font and other inline elements keep their text


def _blocks(el) -> list[str]:
    buf, out = [], []
    if el is not None:
        _children(el, buf, out)
    _flush(buf, out)
    return out


def _list(node, ordered: bool) -> str:
    lines: list[str] = []
    n = 0
    for li in node:
        if _local(li.tag) != "li":
            continue
        n += 1
        marker = f"{n}. " if ordered else "- "
        items = _blocks(li)
        body = "\n".join(items).split("\n") if items else [""]
        lines.append(marker + body[0])
        lines.extend((" " * len(marker) + ln) if ln else "" for ln in body[1:])
    return "\n".join(lines)


def _table(node) -> str:
    rows: list[list[str]] = []

    def collect(el):
        for c in el:
            t = _local(c.tag)
            if t == "tr":
                cells = []
                for cell in c:
                    if _local(cell.tag) in ("td", "th"):
                        text = " ".join(_blocks(cell)).replace("\n", " ").replace("|", "\\|")
                        cells.append(text)
                rows.append(cells)
            elif t in ("thead", "tbody", "tfoot", "table"):
                collect(c)

    collect(node)
    rows = [r for r in rows if r]
    if not rows:
        return ""
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    lines = ["| " + " | ".join(rows[0]) + " |", "| " + " | ".join(["---"] * width) + " |"]
    lines += ["| " + " | ".join(r) + " |" for r in rows[1:]]
    return "\n".join(lines)


def _xhtml_body(the) -> str:
    return "\n\n".join(_blocks(the))


def _flat(the) -> str:
    return " ".join(" ".join(b.split()) for b in _blocks(the))


# ---------------------------------------------------------------- model

@dataclass
class _Val:
    def_id: str
    name: str
    kind: str  # XHTML, ENUMERATION, STRING, INTEGER, REAL, BOOLEAN, DATE
    el: object
    enums: list = field(default_factory=list)


@dataclass
class _Obj:
    ident: str
    long_name: str = ""
    type_id: str = ""
    vals: list = field(default_factory=list)  # one per attribute definition, in document order


def _raw(v: _Val) -> str:
    raw = v.el.get("THE-VALUE")
    if raw is None:
        t = _child(v.el, "THE-VALUE")
        raw = t.text if t is not None and t.text else ""
    return raw


def _text(v: _Val) -> str:
    """The value on one line."""
    if v.kind == XHTML:
        return _flat(_child(v.el, "THE-VALUE"))
    if v.kind == ENUM:
        return ", ".join(x for x in v.enums if x)
    return _one_line(_raw(v))


def _body(v: _Val) -> str:
    """The value as body markdown: XHTML converted, plain text as paragraphs."""
    if v.kind == XHTML:
        return _xhtml_body(_child(v.el, "THE-VALUE"))
    paragraphs = re.split(r"\n\s*\n", _raw(v))
    return "\n\n".join(p for p in (_tidy(p) for p in paragraphs) if p)


class _Document:
    def __init__(self, root, name: str):
        if _local(root.tag) != "REQ-IF":
            raise ValueError(f"{name}: not a ReqIF document (root element {_local(root.tag)!r})")
        self.name = name
        header = _path(root, "THE-HEADER", "REQ-IF-HEADER", "TITLE")
        self.title = _one_line(header.text or "") if header is not None else ""
        content = _path(root, "CORE-CONTENT", "REQ-IF-CONTENT")
        if content is None:
            raise ValueError(f"{name}: ReqIF document has no REQ-IF-CONTENT")
        self._read_types(content)
        self._read_objects(content)
        self._read_relations(content)
        self.specs = self._read_specs(content)

    def _read_types(self, content):
        self.enum_names: dict[str, str] = {}
        self.attr_defs: dict[str, tuple[str, str]] = {}
        self.type_attrs: dict[str, list[str]] = {}
        self.rel_type_names: dict[str, str] = {}
        dt = _child(content, "DATATYPES")
        for el in (dt.iter() if dt is not None else []):
            if _local(el.tag) == "ENUM-VALUE" and el.get("IDENTIFIER"):
                self.enum_names.setdefault(el.get("IDENTIFIER"), el.get("LONG-NAME") or el.get("IDENTIFIER"))
        st = _child(content, "SPEC-TYPES")
        for el in (st.iter() if st is not None else []):
            tag, ident = _local(el.tag), el.get("IDENTIFIER", "")
            if tag.startswith(_DEF) and ident:
                self.attr_defs.setdefault(ident, (el.get("LONG-NAME") or ident, tag[len(_DEF):]))
            elif tag == "SPEC-OBJECT-TYPE":
                attrs = _child(el, "SPEC-ATTRIBUTES")
                self.type_attrs[ident] = [d.get("IDENTIFIER", "") for d in (attrs if attrs is not None else [])
                                          if _local(d.tag).startswith(_DEF)]
            elif tag == "SPEC-RELATION-TYPE":
                self.rel_type_names[ident] = el.get("LONG-NAME") or ident

    def _read_objects(self, content):
        self.objs: dict[str, _Obj] = {}
        ob = _child(content, "SPEC-OBJECTS")
        for el in (ob.iter() if ob is not None else []):
            if _local(el.tag) != "SPEC-OBJECT" or not el.get("IDENTIFIER"):
                continue
            ident = el.get("IDENTIFIER")
            if ident in self.objs:
                continue
            obj = _Obj(ident, el.get("LONG-NAME") or "", _ref(el, "TYPE", "SPEC-OBJECT-TYPE-REF"))
            values = _child(el, "VALUES")
            seen: set[str] = set()
            for v in (values if values is not None else []):
                if not _local(v.tag).startswith(_VAL):
                    continue
                kind = _local(v.tag)[len(_VAL):]
                def_id = _def_ref(v)
                if def_id in seen:
                    continue
                seen.add(def_id)
                name = self.attr_defs.get(def_id, (def_id, kind))[0]
                enums = []
                if kind == ENUM:
                    refs = _child(v, "VALUES")
                    for r in (refs if refs is not None else []):
                        if _local(r.tag) == "ENUM-VALUE-REF":
                            ref = (r.text or "").strip()
                            enums.append(self.enum_names.get(ref, ref))
                obj.vals.append(_Val(def_id, name, kind, v, enums))
            self.objs[ident] = obj

    def _read_relations(self, content):
        self.rel_out: dict[str, list] = {}
        self.rel_in: dict[str, list] = {}
        rl = _child(content, "SPEC-RELATIONS")
        for el in (rl.iter() if rl is not None else []):
            if _local(el.tag) != "SPEC-RELATION":
                continue
            src = _ref(el, "SOURCE", "SPEC-OBJECT-REF")
            tgt = _ref(el, "TARGET", "SPEC-OBJECT-REF")
            if not src or not tgt:
                continue
            tref = _ref(el, "TYPE", "SPEC-RELATION-TYPE-REF")
            tname = self.rel_type_names.get(tref, tref or "relates to")
            self.rel_out.setdefault(src, []).append((tname, tgt))
            self.rel_in.setdefault(tgt, []).append((tname, src))

    @staticmethod
    def _hierarchy(el) -> list:
        nodes = []
        for h in (el if el is not None else []):
            if _local(h.tag) != "SPEC-HIERARCHY":
                continue
            ref = _ref(h, "OBJECT", "SPEC-OBJECT-REF")
            if ref:
                nodes.append((ref, _Document._hierarchy(_child(h, "CHILDREN"))))
        return nodes

    def _read_specs(self, content) -> list:
        specs = []
        sp = _child(content, "SPECIFICATIONS")
        for s in (sp if sp is not None else []):
            if _local(s.tag) != "SPECIFICATION":
                continue
            title = _one_line(s.get("LONG-NAME") or "") or s.get("IDENTIFIER", "")
            specs.append((title, self._hierarchy(_child(s, "CHILDREN"))))
        return specs

    # -- rendering

    def _pick(self, obj: _Obj, names):
        for n in names:
            for v in obj.vals:
                if v.name == n and _text(v):
                    return v
        return None

    def _names(self, obj: _Obj):
        """(ID, title, id value, title value, body value) of an object."""
        id_v = self._pick(obj, ID_NAMES)
        title_v = self._pick(obj, TITLE_NAMES)
        body_v = self._pick(obj, BODY_NAMES)
        ident = _text(id_v) if id_v is not None else obj.ident
        if title_v is not None:
            title = _text(title_v)
        elif obj.long_name:
            title = _one_line(obj.long_name)
        elif body_v is not None:
            title = _text(body_v)[:80].rstrip()
        else:
            title = ""
        return ident, title, id_v, title_v, body_v

    def _label(self, ident: str) -> tuple[str, str]:
        """(ID, 'ID title') of another object, by identifier."""
        obj = self.objs.get(ident) or _Obj(ident)
        disp, title = self._names(obj)[:2]
        return disp, _one_line(" ".join(x for x in (disp, title) if x))

    def _object(self, obj: _Obj, level: int, out: list):
        disp, title, id_v, title_v, body_v = self._names(obj)
        head = _heading_text(" ".join(x for x in (disp, title) if x))
        out.append("#" * level + (" " + head if head else ""))
        if body_v is not None:
            body = _body(body_v)
            if body:
                out.append(body)
        rank = {d: i for i, d in enumerate(self.type_attrs.get(obj.type_id, []))}
        lines = []
        for v in sorted(obj.vals, key=lambda v: rank.get(v.def_id, len(rank))):
            if v is id_v or v is title_v or v is body_v:
                continue
            t = _text(v)
            if t:
                lines.append(f"- **{_one_line(v.name)}:** {t}")
        rels = []
        for tname, tid in self.rel_out.get(obj.ident, []):
            disp_t, label = self._label(tid)
            rels.append((tname, disp_t, 0, f"- **{tname} →** {label}"))
        for tname, sid in self.rel_in.get(obj.ident, []):
            disp_s, label = self._label(sid)
            rels.append((tname, disp_s, 1, f"- **← {tname}:** {label}"))
        rels.sort(key=lambda r: r[:3])
        lines += [r[3] for r in rels]
        if lines:
            out.append("\n".join(lines))

    def _walk(self, ref: str, kids: list, depth: int, path: tuple, out: list):
        if ref in path:  # a cycle in the hierarchy: stop at the repeat
            return
        self.placed.add(ref)
        obj = self.objs.get(ref) or _Obj(ref)
        self._object(obj, min(2 + depth, 6), out)
        for r, k in kids:
            self._walk(r, k, depth + 1, path + (ref,), out)

    def render(self) -> list[str]:
        out = [f"# {_heading_text(self.title or self.name)}"]
        self.placed: set[str] = set()
        for title, nodes in self.specs:
            out.append("## " + _heading_text(title))
            for ref, kids in nodes:
                self._walk(ref, kids, 1, (), out)
        left = sorted((o for o in self.objs.values() if o.ident not in self.placed),
                      key=lambda o: (self._names(o)[0], o.ident))
        if left:
            out.append("## Unplaced requirements")
            for o in left:
                self._object(o, 3, out)
        return out


def _parse(data: bytes, name: str):
    try:
        return ET.fromstring(data)
    except ET.ParseError as exc:
        raise ValueError(f"{name}: not well-formed XML ({exc})") from exc


def reqif_markdown(raw: bytes, path: Path) -> str:
    """Markdown for a ReqIF file: a ``.reqif`` document, or a zip (``.reqifz``) of them, in member name order."""
    name = Path(path).name
    if raw[:2] == b"PK":
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                members = sorted(n for n in z.namelist() if n.lower().endswith(".reqif") and not n.endswith("/"))
                if not members:
                    raise ValueError(f"{name}: the archive holds no .reqif document")
                total = sum(z.getinfo(n).file_size for n in members)
                if total > MAX_UNZIPPED:
                    raise ValueError(f"{name}: the archive's .reqif documents unpack to {total} bytes "
                                     f"(limit {MAX_UNZIPPED})")
                docs = [(PurePosixPath(n).name, z.read(n)) for n in members]
        except (zipfile.BadZipFile, zipfile.LargeZipFile, KeyError, RuntimeError, zlib.error) as exc:
            raise ValueError(f"{name}: not a valid ReqIF archive ({exc})") from exc
    else:
        docs = [(name, raw)]
    blocks: list[str] = []
    for doc_name, data in docs:
        blocks.extend(_Document(_parse(data, doc_name), doc_name).render())
    return ("\n\n".join(blocks) + "\n").replace("\r", "")


_SAMPLE = """<?xml version="1.0" encoding="UTF-8"?>
<REQ-IF xmlns="http://www.omg.org/spec/ReqIF/20110401/reqif.xsd" xmlns:xhtml="http://www.w3.org/1999/xhtml">
<THE-HEADER><REQ-IF-HEADER IDENTIFIER="HDR-1"><TITLE>Pump P40 requirements</TITLE></REQ-IF-HEADER></THE-HEADER>
<CORE-CONTENT><REQ-IF-CONTENT>
<DATATYPES>
<DATATYPE-DEFINITION-STRING IDENTIFIER="DT-STRING" LONG-NAME="String" MAX-LENGTH="255"/>
<DATATYPE-DEFINITION-XHTML IDENTIFIER="DT-XHTML" LONG-NAME="XHTML"/>
<DATATYPE-DEFINITION-ENUMERATION IDENTIFIER="DT-STATUS" LONG-NAME="Status">
<SPECIFIED-VALUES>
<ENUM-VALUE IDENTIFIER="EV-DRAFT" LONG-NAME="Draft"/>
<ENUM-VALUE IDENTIFIER="EV-APPROVED" LONG-NAME="Approved"/>
</SPECIFIED-VALUES>
</DATATYPE-DEFINITION-ENUMERATION>
</DATATYPES>
<SPEC-TYPES>
<SPEC-OBJECT-TYPE IDENTIFIER="OT-HEADING" LONG-NAME="Heading">
<SPEC-ATTRIBUTES>
<ATTRIBUTE-DEFINITION-STRING IDENTIFIER="AD-FID" LONG-NAME="ReqIF.ForeignID"><TYPE><DATATYPE-DEFINITION-STRING-REF>DT-STRING</DATATYPE-DEFINITION-STRING-REF></TYPE></ATTRIBUTE-DEFINITION-STRING>
<ATTRIBUTE-DEFINITION-STRING IDENTIFIER="AD-CHAPTER" LONG-NAME="ReqIF.ChapterName"><TYPE><DATATYPE-DEFINITION-STRING-REF>DT-STRING</DATATYPE-DEFINITION-STRING-REF></TYPE></ATTRIBUTE-DEFINITION-STRING>
</SPEC-ATTRIBUTES>
</SPEC-OBJECT-TYPE>
<SPEC-OBJECT-TYPE IDENTIFIER="OT-REQ" LONG-NAME="Requirement">
<SPEC-ATTRIBUTES>
<ATTRIBUTE-DEFINITION-STRING IDENTIFIER="AD-FID2" LONG-NAME="ReqIF.ForeignID"><TYPE><DATATYPE-DEFINITION-STRING-REF>DT-STRING</DATATYPE-DEFINITION-STRING-REF></TYPE></ATTRIBUTE-DEFINITION-STRING>
<ATTRIBUTE-DEFINITION-STRING IDENTIFIER="AD-NAME" LONG-NAME="ReqIF.Name"><TYPE><DATATYPE-DEFINITION-STRING-REF>DT-STRING</DATATYPE-DEFINITION-STRING-REF></TYPE></ATTRIBUTE-DEFINITION-STRING>
<ATTRIBUTE-DEFINITION-XHTML IDENTIFIER="AD-TEXT" LONG-NAME="ReqIF.Text"><TYPE><DATATYPE-DEFINITION-XHTML-REF>DT-XHTML</DATATYPE-DEFINITION-XHTML-REF></TYPE></ATTRIBUTE-DEFINITION-XHTML>
<ATTRIBUTE-DEFINITION-ENUMERATION IDENTIFIER="AD-STATUS" LONG-NAME="Status"><TYPE><DATATYPE-DEFINITION-ENUMERATION-REF>DT-STATUS</DATATYPE-DEFINITION-ENUMERATION-REF></TYPE></ATTRIBUTE-DEFINITION-ENUMERATION>
</SPEC-ATTRIBUTES>
</SPEC-OBJECT-TYPE>
<SPEC-RELATION-TYPE IDENTIFIER="RT-SAT" LONG-NAME="satisfies"/>
<SPECIFICATION-TYPE IDENTIFIER="ST-SPEC" LONG-NAME="Specification"/>
</SPEC-TYPES>
<SPEC-OBJECTS>
<SPEC-OBJECT IDENTIFIER="SO-H1">
<VALUES>
<ATTRIBUTE-VALUE-STRING THE-VALUE="PUMP-1"><DEFINITION><ATTRIBUTE-DEFINITION-STRING-REF>AD-FID</ATTRIBUTE-DEFINITION-STRING-REF></DEFINITION></ATTRIBUTE-VALUE-STRING>
<ATTRIBUTE-VALUE-STRING THE-VALUE="Pump P40"><DEFINITION><ATTRIBUTE-DEFINITION-STRING-REF>AD-CHAPTER</ATTRIBUTE-DEFINITION-STRING-REF></DEFINITION></ATTRIBUTE-VALUE-STRING>
</VALUES>
<TYPE><SPEC-OBJECT-TYPE-REF>OT-HEADING</SPEC-OBJECT-TYPE-REF></TYPE>
</SPEC-OBJECT>
<SPEC-OBJECT IDENTIFIER="SO-R1">
<VALUES>
<ATTRIBUTE-VALUE-STRING THE-VALUE="PUMP-101"><DEFINITION><ATTRIBUTE-DEFINITION-STRING-REF>AD-FID2</ATTRIBUTE-DEFINITION-STRING-REF></DEFINITION></ATTRIBUTE-VALUE-STRING>
<ATTRIBUTE-VALUE-STRING THE-VALUE="Flow rate"><DEFINITION><ATTRIBUTE-DEFINITION-STRING-REF>AD-NAME</ATTRIBUTE-DEFINITION-STRING-REF></DEFINITION></ATTRIBUTE-VALUE-STRING>
<ATTRIBUTE-VALUE-XHTML><DEFINITION><ATTRIBUTE-DEFINITION-XHTML-REF>AD-TEXT</ATTRIBUTE-DEFINITION-XHTML-REF></DEFINITION>
<THE-VALUE><xhtml:div><xhtml:p>The P40 delivers <xhtml:b>40 m3/h</xhtml:b> at 6 bar.</xhtml:p></xhtml:div></THE-VALUE></ATTRIBUTE-VALUE-XHTML>
<ATTRIBUTE-VALUE-ENUMERATION><DEFINITION><ATTRIBUTE-DEFINITION-ENUMERATION-REF>AD-STATUS</ATTRIBUTE-DEFINITION-ENUMERATION-REF></DEFINITION>
<VALUES><ENUM-VALUE-REF>EV-APPROVED</ENUM-VALUE-REF></VALUES></ATTRIBUTE-VALUE-ENUMERATION>
</VALUES>
<TYPE><SPEC-OBJECT-TYPE-REF>OT-REQ</SPEC-OBJECT-TYPE-REF></TYPE>
</SPEC-OBJECT>
<SPEC-OBJECT IDENTIFIER="SO-R2">
<VALUES>
<ATTRIBUTE-VALUE-STRING THE-VALUE="PUMP-102"><DEFINITION><ATTRIBUTE-DEFINITION-STRING-REF>AD-FID2</ATTRIBUTE-DEFINITION-STRING-REF></DEFINITION></ATTRIBUTE-VALUE-STRING>
<ATTRIBUTE-VALUE-STRING THE-VALUE="Motor rating"><DEFINITION><ATTRIBUTE-DEFINITION-STRING-REF>AD-NAME</ATTRIBUTE-DEFINITION-STRING-REF></DEFINITION></ATTRIBUTE-VALUE-STRING>
<ATTRIBUTE-VALUE-XHTML><DEFINITION><ATTRIBUTE-DEFINITION-XHTML-REF>AD-TEXT</ATTRIBUTE-DEFINITION-XHTML-REF></DEFINITION>
<THE-VALUE><xhtml:div><xhtml:p>The motor is rated 7.5 kW and is:</xhtml:p><xhtml:ul><xhtml:li>three phase</xhtml:li><xhtml:li>IE3 efficiency</xhtml:li></xhtml:ul></xhtml:div></THE-VALUE></ATTRIBUTE-VALUE-XHTML>
<ATTRIBUTE-VALUE-ENUMERATION><DEFINITION><ATTRIBUTE-DEFINITION-ENUMERATION-REF>AD-STATUS</ATTRIBUTE-DEFINITION-ENUMERATION-REF></DEFINITION>
<VALUES><ENUM-VALUE-REF>EV-DRAFT</ENUM-VALUE-REF></VALUES></ATTRIBUTE-VALUE-ENUMERATION>
</VALUES>
<TYPE><SPEC-OBJECT-TYPE-REF>OT-REQ</SPEC-OBJECT-TYPE-REF></TYPE>
</SPEC-OBJECT>
</SPEC-OBJECTS>
<SPEC-RELATIONS>
<SPEC-RELATION IDENTIFIER="SR-1">
<SOURCE><SPEC-OBJECT-REF>SO-R2</SPEC-OBJECT-REF></SOURCE>
<TARGET><SPEC-OBJECT-REF>SO-R1</SPEC-OBJECT-REF></TARGET>
<TYPE><SPEC-RELATION-TYPE-REF>RT-SAT</SPEC-RELATION-TYPE-REF></TYPE>
</SPEC-RELATION>
</SPEC-RELATIONS>
<SPECIFICATIONS>
<SPECIFICATION IDENTIFIER="SP-1" LONG-NAME="Pump P40 specification">
<TYPE><SPECIFICATION-TYPE-REF>ST-SPEC</SPECIFICATION-TYPE-REF></TYPE>
<CHILDREN>
<SPEC-HIERARCHY IDENTIFIER="SH-1">
<OBJECT><SPEC-OBJECT-REF>SO-H1</SPEC-OBJECT-REF></OBJECT>
<CHILDREN>
<SPEC-HIERARCHY IDENTIFIER="SH-2"><OBJECT><SPEC-OBJECT-REF>SO-R1</SPEC-OBJECT-REF></OBJECT></SPEC-HIERARCHY>
<SPEC-HIERARCHY IDENTIFIER="SH-3"><OBJECT><SPEC-OBJECT-REF>SO-R2</SPEC-OBJECT-REF></OBJECT></SPEC-HIERARCHY>
</CHILDREN>
</SPEC-HIERARCHY>
</CHILDREN>
</SPECIFICATION>
</SPECIFICATIONS>
</REQ-IF-CONTENT></CORE-CONTENT>
</REQ-IF>
"""


def reqif_sample() -> tuple[str, bytes]:
    """A small ReqIF 1.2 document for the reader contract test (docmem.readers sample)."""
    return "requirements.reqif", _SAMPLE.encode("utf-8")
