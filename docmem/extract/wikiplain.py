"""wikiplain/1: a Wikipedia article's wikitext as plain markdown, deterministically.

Output: "# Title", the lead, then each section as a heading of depth = the wikitext level ("==" is "##")
followed by its paragraphs. Templates, references, files and images, categories, tables, comments and
galleries are dropped (mwparserfromhell's strip_code does the rest). Sections titled as bibliography or
link lists are skipped with their subsections. Each non-blank line of a section is one paragraph.

to_markdown_with_links also returns the article's links (docmem.links): the display text of each wiki link
that stays in the markdown, with its byte range there, and one "category" link per category. The rendering is
the same either way: each wiki link's display is bracketed by marks while the text is built, and the marks are
located and removed afterwards. Every whitespace and newline rule looks through the marks, so removing them
gives exactly the text the rules give without them.
"""

import re

import mwparserfromhell

from ..links import wiki_target

EXTRACTOR = "wikiplain/1"
HEADING = re.compile(r"^(={2,6})[ \t]*(.+?)[ \t]*\1[ \t]*$", re.MULTILINE)
TABLE = re.compile(
    r"\{\|(?:(?!\{\|).)*?\|\}", re.DOTALL
)  # innermost wiki table, repeated until none is left
DROP_TAGS = {"ref", "references", "gallery", "math", "chem", "timeline", "score", "table"}
DROP_LINK_PREFIXES = ("file:", "image:", "media:", "category:")
SKIP_SECTIONS = {
    "references",
    "external links",
    "see also",
    "further reading",
    "notes",
    "bibliography",
    "sources",
    "citations",
    "footnotes",
}

# Marks, in plane 15 private use. A wiki link's display text starts with START and four DIGIT characters
# (the link's index, most significant byte first) and ends with END. The range is never used in article text;
# a wikitext that contains it is refused.
MARK_LO, MARK_HI = "\U000f0000", "\U000f01ff"
START, END, DIGIT0 = "\U000f0000", "\U000f0001", 0xF0100
MARK_RE = re.compile("[\U000f0000-\U000f01ff]")
MARK_CLASS = "[\U000f0000-\U000f01ff]"


def _is_mark(c: str) -> bool:
    return MARK_LO <= c <= MARK_HI


def _is_space(c: str) -> bool:
    return c.isspace()


def _clean(s: str) -> str:
    return MARK_RE.sub("", s)


def _mstrip(s: str, drop) -> str:
    """s without the characters that drop() accepts at either end, as str.strip does, looking through marks:
    the marks stay where they are."""
    content = [i for i, c in enumerate(s) if not (_is_mark(c) or drop(c))]
    if not content:
        return "".join(c for c in s if _is_mark(c))
    first, last = content[0], content[-1]
    head = "".join(c for c in s[:first] if _is_mark(c))
    tail = "".join(c for c in s[last + 1 :] if _is_mark(c))
    return head + s[first : last + 1] + tail


def _squeeze(s: str) -> str:
    """s with every run of newlines cut to two, looking through marks (what the three-newline replacement does)."""
    out, run = [], 0
    for c in s:
        if _is_mark(c):
            out.append(c)
            continue
        if c == "\n":
            run += 1
            if run > 2:
                continue
        else:
            run = 0
        out.append(c)
    return "".join(out)


def _start(k: int) -> str:
    return START + "".join(chr(DIGIT0 + ((k >> shift) & 0xFF)) for shift in (24, 16, 8, 0))


def _remove(code, node) -> None:
    try:
        code.remove(node)
    except ValueError:
        pass


def _mark(code, infos: list) -> None:
    """Bracket the display text of each article link in the tree (nested ones too) with its marks; infos gets the
    link's target. Namespace links (other than Category:) and categories get no marks."""
    for link in list(code.filter_wikilinks()):
        kind, target, fragment = wiki_target(str(link.title))
        if kind != "wiki":
            continue
        infos.append({"kind": kind, "target": target, "fragment": fragment})
        code.insert_before(link, _start(len(infos) - 1))
        code.insert_after(link, END)


def _split_cells(line: str, sep: str) -> list[str]:
    """A table line's cells, split on sep ("||" or "!!") outside [[links]] and {{templates}}."""
    cells, depth, cur, i = [], 0, [], 0
    while i < len(line):
        two = line[i : i + 2]
        if two in ("[[", "{{"):
            depth += 1
        elif two in ("]]", "}}") and depth:
            depth -= 1
        if depth == 0 and two == sep:
            cells.append("".join(cur))
            cur, i = [], i + 2
            continue
        cur.append(line[i])
        i += 1
    cells.append("".join(cur))
    return cells


CELL_ATTRS = re.compile(r"^\s*[\w-]+\s*=")


def _cell_text(cell: str) -> str:
    """A cell without its attributes (``style="..." | text``) and with line breaks as ", "."""
    depth = 0
    for i in range(len(cell)):
        two = cell[i : i + 2]
        if two in ("[[", "{{"):
            depth += 1
        elif two in ("]]", "}}") and depth:
            depth -= 1
        elif depth == 0 and cell[i] == "|" and cell[i : i + 2] != "||":
            if CELL_ATTRS.match(cell[:i]):
                cell = cell[i + 1 :]
            break
    cell = re.sub(r"\s*<br\s*/?>\s*", ", ", cell, flags=re.I)
    return " ".join(cell.split())


def _table_rows(table: str) -> str:
    """A wiki table as wikitext lines, one per data row: "Header: value; Header: value" (or the values alone
    when the table has no header row). The caption is a line of its own. Row and column spans are not followed,
    so a row with a rowspan above it pairs its values with the headers from the left."""
    rows, cur, caption = [], None, ""
    for raw in table.strip()[2:-2].split("\n"):
        line = raw.strip()
        if line.startswith("|-"):
            cur = None
            continue
        if line.startswith("|+"):
            caption = _cell_text(line[2:])
            continue
        if line[:1] in ("!", "|"):
            kind, body = line[0], line[1:]
            if cur is None:
                cur = []
                rows.append(cur)
            for c in _split_cells(body, "!!" if kind == "!" else "||"):
                for cc in (_split_cells(c, "||") if kind == "!" else [c]):
                    cur.append((kind, _cell_text(cc)))
        elif cur and line:  # a cell continued on the next line
            k, t = cur[-1]
            cur[-1] = (k, (t + " " + line).strip())
        elif rows == [] and line:  # table attributes on the opening line
            continue
    headers = []
    if rows and all(k == "!" for k, _ in rows[0]):
        headers = [t for _, t in rows.pop(0)]
    out = [caption] if caption else []
    for row in rows:
        vals = [t for _, t in row]
        if not any(v.strip() for v in vals):
            continue
        if headers:
            pairs = [f"{h}: {v}" if h else v for h, v in zip(headers, vals) if v.strip()]
            pairs += [v for v in vals[len(headers):] if v.strip()]
            out.append("; ".join(pairs))
        else:
            out.append("; ".join(v for v in vals if v.strip()))
    return "\n".join(out)


def _plain(wikitext: str, infos: list, prepare=None, tables: bool = False) -> str:
    """Plain text of a fragment, with the marks of its article links. prepare(code), when given, changes the parsed
    fragment before anything is dropped (wikiplain/2 renders value templates there). tables: each wiki table
    becomes its rows ("Header: value; ...", one line each) instead of being dropped (wikiplain/3)."""
    wikitext = wikitext.replace("\r", "")
    if tables:
        while True:
            # innermost first; a table nested in a cell becomes one line of that cell
            cut = TABLE.sub(lambda m: "\n" + _table_rows(m.group(0)) + "\n", wikitext, count=1)
            if cut == wikitext:
                break
            wikitext = cut
    while True:
        cut = TABLE.sub("", wikitext)
        if cut == wikitext:
            break
        wikitext = cut
    code = mwparserfromhell.parse(wikitext)
    if prepare is not None:
        prepare(code)
    for link in code.filter_wikilinks(recursive=False):
        if str(link.title).strip().lower().startswith(DROP_LINK_PREFIXES):
            _remove(code, link)
    for tag in code.filter_tags(recursive=False):
        if str(tag.tag).strip().lower() in DROP_TAGS:
            _remove(code, tag)
    _mark(code, infos)
    # strip_code, node by node: its join and collapse step is redone here so that marks are transparent to it
    kwargs = {"normalize": True, "collapse": True, "keep_template_params": False}
    parts = []
    for node in code.nodes:
        stripped = node.__strip__(**kwargs)
        if stripped:
            parts.append(str(stripped))
    return _squeeze(_mstrip("".join(parts), lambda c: c == "\n"))


def _sections(wikitext: str):
    """(level, heading wikitext, body wikitext) for the lead (level 0, heading None) and each section."""
    out, level, heading, last = [], 0, None, 0
    for m in HEADING.finditer(wikitext):
        out.append((level, heading, wikitext[last : m.start()]))
        level, heading, last = len(m.group(1)), m.group(2), m.end()
    out.append((level, heading, wikitext[last:]))
    return out


def _categories(wikitext: str) -> list[str]:
    """Each category of the article once, in order of first appearance."""
    names = []
    for link in mwparserfromhell.parse(wikitext.replace("\r", "")).filter_wikilinks():
        kind, name, _ = wiki_target(str(link.title))
        if kind == "category" and name not in names:
            names.append(name)
    return names


def _render(title: str, wikitext: str, infos: list, prepare=None, tables: bool = False) -> str:
    """The article as markdown, marks included."""
    blocks, skip_level = [], None
    for level, heading, body in _sections(wikitext):
        if skip_level is not None:
            if level > skip_level:
                continue
            skip_level = None
        if heading is not None:
            name = _mstrip(_plain(heading, infos, prepare, tables), _is_space)
            if _clean(name).lower() in SKIP_SECTIONS:
                skip_level = level
                continue
            if _clean(name):
                blocks.append("#" * level + " " + name)
        for line in _plain(body, infos, prepare, tables).split("\n"):
            if _clean(line).strip():
                blocks.append(_mstrip(line, _is_space))
    out = (
        f"# {title}\n\n"
        + "".join(b + "\n\n" for b in blocks[:-1])
        + (blocks[-1] + "\n" if blocks else "")
    )
    out = re.sub(r"[ \t]+(?=" + MARK_CLASS + r"*$)", "", out, flags=re.MULTILINE)
    return _squeeze(out)


def _extract(marked: str):
    """(markdown, [(index, start byte, end byte)]) with the marks removed; the spans are in bytes of the markdown."""
    out, spans, stack, byte, i = [], [], [], 0, 0
    while i < len(marked):
        ch = marked[i]
        if ch == START:
            k = 0
            for d in marked[i + 1 : i + 5]:
                k = (k << 8) | (ord(d) - DIGIT0)
            stack.append((k, byte))
            i += 5
            continue
        if ch == END:
            k, a = stack.pop()
            spans.append((k, a, byte))
        elif _is_mark(ch):
            raise ValueError(f"unexpected mark in rendered text at {i}")
        else:
            out.append(ch)
            byte += len(ch.encode("utf-8"))
        i += 1
    if stack:
        raise ValueError("unclosed link mark in rendered text")
    return "".join(out), spans


def to_markdown_with_links(title: str, wikitext: str):
    """(markdown, links): to_markdown(title, wikitext) and its links, as dicts without "type" or "uri"
    (docmem.links): "wiki" links with offset and length in UTF-8 bytes of the markdown, then "category" links."""
    return markdown_with_links(title, wikitext, None)


def markdown_with_links(title: str, wikitext: str, prepare, tables: bool = False):
    """to_markdown_with_links, with prepare(code) applied to each parsed fragment (see _plain). The extractors
    share this one renderer; prepare=None is wikiplain/1."""
    if MARK_RE.search(wikitext):
        raise ValueError(f"{title!r}: the wikitext contains characters docmem uses for link marks")
    infos: list = []
    md, spans = _extract(_render(title, wikitext, infos, prepare, tables))
    md_bytes = md.encode("utf-8")
    links = []
    for k, a, b in spans:
        if b == a:
            continue
        info = infos[k]
        links.append({"offset": a, "length": b - a, "anchor": md_bytes[a:b].decode("utf-8", "replace"),
                      "target": info["target"] or title, "kind": "wiki", "fragment": info["fragment"]})
    links.sort(key=lambda r: r["offset"])
    links += [{"offset": 0, "length": 0, "anchor": "", "target": name, "kind": "category", "fragment": ""}
              for name in _categories(wikitext)]
    return md, links


def to_markdown(title: str, wikitext: str) -> str:
    return to_markdown_with_links(title, wikitext)[0]
