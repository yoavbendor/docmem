"""Images, galleries, infoboxes and tables of a wiki article, by section, from its wikitext.

wikiplain drops all of these from the indexed text. This reads the same wikitext (the revision the index
holds) and lists them with the section they sit in, using the section paths of the extracted text
("Title › Heading › Subheading"), so `docmem export` can save them beside the text and `docmem vault` can put
them back where they were. Nothing here touches the index.

    extract(title, wikitext) -> {"media": [...], "tables": [...]}

media:  {"section", "kind": image | gallery | infobox | multiple-image, "file", "caption"}
tables: {"section", "kind": table | infobox, "caption", "markdown", "rows", "columns"}

A table becomes a markdown table: header from the first row, colspan cells repeated, rowspan values carried
down, templates rendered as wikiplain/2 renders value templates ({{convert}} ...) and the rest stripped.
Files are named as on the wiki ("Pump P40.jpg", no "File:"); file_url / page_url give their web addresses.
`docmem export` writes the result per document to assets/NNNNNN/media.json (and, with --media-width, the
thumbnails to assets/NNNNNN/media/).
"""

import re
from urllib.parse import quote

import mwparserfromhell

from .extract import wikiplain
from .extract.wikivalues import render_values

FILE_PREFIXES = ("file:", "image:")
OPTION = re.compile(
    r"^(thumb|thumbnail|frame|framed|frameless|border|left|right|center|centre|none|upright"
    r"|baseline|middle|sub|super|text-top|text-bottom|top|bottom|\d*x?\d+\s*px"
    r"|(upright|alt|link|page|class|lang|thumbtime|start|end)\s*=.*)$", re.I | re.S)
IMAGE_PARAM = re.compile(r"^(image|logo|photo|picture|image_?\w*?)(\d*)$", re.I)
MEDIA_EXT = re.compile(r"\.(jpe?g|png|gif|svg|tiff?|webp|ogv|webm|ogg|oga|mp3|wav|flac|pdf|djvu|stl)$", re.I)
SEP = " › "


def file_url(index, name, width=None):
    """The file through Special:FilePath of the wiki whose index.php is `index` (redirects to the file, or
    to a `width` px thumbnail: a PNG of an SVG, a still of a video)."""
    url = f"{index}?title=Special:FilePath/{quote(name.replace(' ', '_'))}"
    return f"{url}&width={width}" if width else url


def page_url(index, name):
    """The file's description page: author, source and licence."""
    return f"{index}?title=File:{quote(name.replace(' ', '_'))}"


def _plain(wikicode):
    code = mwparserfromhell.parse(str(wikicode))
    render_values(code)
    text = code.strip_code(normalize=True, collapse=True, keep_template_params=False)
    return re.sub(r"\s+", " ", text).strip()


def _file_name(value):
    """'File:X.jpg', '[[File:X.jpg|...]]' or a bare 'X.jpg' as 'X.jpg' (None if it names no media file)."""
    value = str(value).strip()
    m = re.match(r"^\[\[\s*(?:file|image)\s*:\s*([^|\]]+)", value, re.I)
    name = m.group(1) if m else re.sub(r"^(?:file|image)\s*:\s*", "", value, flags=re.I)
    name = re.sub(r"<!--.*?-->", "", name, flags=re.S).strip()
    if not name or "{" in name or "|" in name or not MEDIA_EXT.search(name):
        return None
    return name[:1].upper() + name[1:].replace("_", " ")


def _params(link):
    """A file link's parameters, split on top-level "|" only (a caption may hold [[a|b]] links)."""
    parts, current = [], []
    for node in (link.text.nodes if link.text else []):
        if isinstance(node, mwparserfromhell.nodes.Text):
            pieces = str(node).split("|")
            current.append(pieces[0])
            for piece in pieces[1:]:
                parts.append("".join(current))
                current = [piece]
        else:
            current.append(str(node))
    parts.append("".join(current))
    return [p for p in parts if p.strip()] if link.text else []


def _caption(params):
    captions = [p for p in params if not OPTION.match(p.strip())]
    return _plain(captions[-1]) if captions else ""


def _table(tag):
    """(caption, rows of cell texts) of one wiki table; colspans repeated, rowspans carried down."""
    caption, rows, current = "", [], []
    for node in tag.contents.filter_tags(recursive=False):
        if node.tag == "td" and str(node).startswith("|+"):
            caption = _plain(str(node.contents).lstrip("+"))
        elif node.tag in ("td", "th"):
            current.append(node)
        elif node.tag == "tr":
            if current:
                rows.append(current)
                current = []
            cells = [c for c in node.contents.filter_tags(recursive=False) if c.tag in ("td", "th")]
            if cells:
                rows.append(cells)
    if current:
        rows.append(current)
    grid, carry = [], {}  # carry: column -> (text, rows left)
    for cells in rows:
        out, col, queue = [], 0, list(cells)
        while queue or col in carry:
            if col in carry:
                text, left = carry[col]
                out.append(text)
                carry = {**carry, col: (text, left - 1)} if left > 1 else {k: v for k, v in carry.items() if k != col}
                col += 1
                continue
            cell = queue.pop(0)
            attrs = {str(a.name).strip().lower(): str(a.value).strip() for a in cell.attributes}
            text = _plain(cell.contents)
            span = int(attrs["colspan"]) if attrs.get("colspan", "").isdigit() else 1
            down = int(attrs["rowspan"]) if attrs.get("rowspan", "").isdigit() else 1
            for _ in range(max(1, min(span, 50))):
                out.append(text)
                if down > 1:
                    carry[col] = (text, min(down, 500) - 1)
                col += 1
        if any(out):
            grid.append(out)
    return caption, grid


def table_markdown(caption, grid):
    if not grid:
        return ""
    width = max(len(r) for r in grid)
    cell = lambda t: t.replace("|", "\\|") or " "  # noqa: E731
    rows = [[cell(c) for c in r] + [" "] * (width - len(r)) for r in grid]
    lines = ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * width]
    lines += ["| " + " | ".join(r) + " |" for r in rows[1:]]
    return (f"**{caption}**\n\n" if caption else "") + "\n".join(lines)


def _sections(title, wikitext):
    """(section path, body wikitext) in order, with the heading names wikiplain writes."""
    stack, out = [], []
    for level, heading, body in wikiplain._sections(wikitext.replace("\r", "")):
        if heading is not None:
            name = wikiplain._clean(wikiplain._plain(heading, [])).strip()
            stack = [(lv, n) for lv, n in stack if lv < level] + [(level, name)]
        out.append((SEP.join([title] + [n for _, n in stack if n]), body))
    return out


def extract(title, wikitext):
    media, tables, seen = [], [], set()

    def add(section, kind, name, caption=""):
        if name and (section, name) not in seen:
            seen.add((section, name))
            media.append({"section": section, "kind": kind, "file": name, "caption": caption})

    for section, body in _sections(title, wikitext):
        code = mwparserfromhell.parse(body)
        for tpl in code.filter_templates(recursive=False):
            name = str(tpl.name).strip().lower()
            if name.startswith("infobox"):
                rows, captions = [], {}
                for p in tpl.params:
                    key = str(p.name).strip()
                    if re.match(r"^(image_?)?caption\d*$|^caption_?image\d*$", key, re.I):
                        captions[re.sub(r"\D", "", key)] = _plain(p.value)
                for p in tpl.params:
                    key = str(p.name).strip()
                    m = IMAGE_PARAM.match(key)
                    if m and _file_name(p.value):
                        add(section, "infobox", _file_name(p.value), captions.get(m.group(2), ""))
                    elif not m and not re.search(r"caption|alt|size|upright", key, re.I):
                        value = _plain(p.value)
                        if value and not key.isdigit():
                            rows.append([key.replace("_", " "), value])
                if rows:
                    label = str(tpl.name).strip()
                    tables.append({"section": section, "kind": "infobox", "caption": label,
                                   "markdown": table_markdown("", [["Field", "Value"]] + rows),
                                   "rows": len(rows), "columns": 2})
            elif name in ("multiple image", "multiple images"):
                values = {str(p.name).strip(): p.value for p in tpl.params}
                for key, value in values.items():
                    m = re.match(r"^image(\d+)$", key)
                    if m and _file_name(value):
                        add(section, "multiple-image", _file_name(value),
                            _plain(values.get(f"caption{m.group(1)}", "")))
        for link in code.filter_wikilinks():
            target = str(link.title).strip()
            if target.lower().startswith(FILE_PREFIXES):
                add(section, "image", _file_name(target), _caption(_params(link)))
        for tag in code.filter_tags(recursive=False):
            tagname = str(tag.tag).strip().lower()
            if tagname == "gallery" and tag.contents:
                for line in str(tag.contents).splitlines():
                    name, _, caption = line.partition("|")
                    add(section, "gallery", _file_name(name), _plain(caption) if caption else "")
            elif tagname == "table":
                caption, grid = _table(tag)
                md = table_markdown(caption, grid)
                if md:
                    tables.append({"section": section, "kind": "table", "caption": caption, "markdown": md,
                                   "rows": len(grid), "columns": max(len(r) for r in grid)})
    return {"media": media, "tables": tables}
