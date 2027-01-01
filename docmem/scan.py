"""Scanner: cut markdown files into documents, sections and passages, and write them to stdout as JSON lines.

The stream (protocol 1), per document:
  {"type": "doc", "uri", "sha256", "size", "mtime", "title"}
  {"type": "section", "uri", "path": [...], "level", "offset", "length", "line"}      (one per heading)
  {"type": "passage", "uri", "path": [...], "offset", "length", "line", "end_line", "sha256", "text"}
  {"type": "link", "uri", "offset", "length", "anchor", "target", "kind", "fragment"}              (one per link,
                                                                                    after the passages)
  {"type": "image", "uri", "path": [...], "line", "source", "file", "caption", "alt", "hash", "size", "mime", ...}
                                                    (one per picture shown, after the links; docmem.images)
  {"type": "end", "uri", "sections", "passages", "links"}
The doc has "images", their number, when the scanner looked for them; without it the index leaves those it has.
Once at the end: {"type": "scan_end", "roots": [...], "uris": [...]}.

Offsets and lengths are in bytes of the file as it was scanned; "sha256" of a passage hashes exactly
those bytes, so a reader can tell when the file has changed under the index. "text" is the passage's
text for the indexer to embed; the indexer does not store it.

Passages ("meaning" units): a section's blocks (paragraphs, lists, tables, code fences) are merged
while they fit --target-words, and a block longer than --max-words is split at sentence ends. A
passage never crosses a heading.

Other formats: ``--reader html`` (repeatable, or ``--reader all``) also scans the files a registered reader
handles (``docmem.readers``: HTML, reStructuredText, PDF, CSV, Excel, ARXML, plus any plugin): the reader renders the
file to markdown, which is cut like a markdown page; the document's "extractor" names the reader, and a read-back
renders the file again. ``--list-readers`` lists them.

Code and text files: ``--ext .h,.cpp,.yml`` and ``--name CMakeLists.txt`` scan those files too, cut like markdown
but with no headings (a "#" comment is not a section) and long blocks split at line ends. Their one section is the
file: passage path [file name], no links. Hidden directories (``.github``) are skipped unless ``--include-hidden``.
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

from . import PROTOCOL
from .images import markdown_images
from .links import closes_fence, markdown_links

# a closing run of # needs a space before it ("# Learn C#" is about C#)
HEADING = re.compile(rb"^(#{1,6})[ \t]+(.+?)(?:[ \t]+#+)?[ \t]*$")
FENCE = re.compile(rb"^[ \t]{0,3}(`{3,}(?=[^`]*$)|~{3,})")
BOM = b"\xef\xbb\xbf"
SENTENCE_END = re.compile(rb"[.!?][\"')\]]*[ \t\n]+(?=[A-Z0-9\"'(\[])")
SUFFIXES = (".md", ".markdown", ".mdx", ".txt")


def blocks(data: bytes, headings: bool = True, start_at: int = 0):
    """Yield ("heading", level, title, start, end, line) and ("block", None, None, start, end, line):
    byte ranges of headings and of blank-line separated blocks (a fenced code block is one block).
    With headings=False (code and text files) no line is a heading or a fence: every blank-line
    separated run is a block, so a '#' comment (CMake, YAML) is not a section. Reading starts at byte
    ``start_at``, the start of a line; offsets and line numbers are those of the whole ``data``."""
    pos, line_no = start_at, 1 + data.count(b"\n", 0, start_at)
    cur_start = cur_line = None
    in_fence = None
    for raw in data[start_at:].splitlines(keepends=True):
        start, end = pos, pos + len(raw)
        line = raw.rstrip(b"\r\n")
        pos = end
        this_line = line_no
        line_no += 1
        if headings and in_fence is not None:
            if closes_fence(line, in_fence):
                in_fence = None
            continue
        m = FENCE.match(line) if headings else None
        if m:
            in_fence = m.group(1)
            if cur_start is None:
                cur_start, cur_line = start, this_line
            continue
        h = HEADING.match(line) if headings else None
        if h or not line.strip():
            if cur_start is not None:
                yield ("block", None, None, cur_start, start, cur_line)
                cur_start = None
            if h:
                yield ("heading", len(h.group(1)), h.group(2).decode("utf-8", "replace").strip(),
                       start, end, this_line)
            continue
        if cur_start is None:
            cur_start, cur_line = start, this_line
    if cur_start is not None:
        yield ("block", None, None, cur_start, pos, cur_line)


def trim(data: bytes, start: int, end: int):
    while end > start and data[end - 1] in b" \t\r\n":
        end -= 1
    return start, end


def split_long(data: bytes, start: int, end: int, max_words: int, target_words: int):
    """Split one long block at sentence ends into pieces of about target_words (never above max_words
    unless a single sentence is)."""
    cuts = [start] + [start + m.end() for m in SENTENCE_END.finditer(data[start:end])] + [end]
    pieces, piece_start, words = [], start, 0
    for a, b in zip(cuts, cuts[1:]):
        w = len(data[a:b].split())
        if words and words + w > target_words:
            pieces.append((piece_start, a))
            piece_start, words = a, 0
        words += w
    pieces.append((piece_start, end))
    return [trim(data, a, b) for a, b in pieces if data[a:b].strip()]


def split_lines(data: bytes, start: int, end: int, max_words: int, target_words: int):
    """Split one long code or text block at line ends into pieces of about target_words. Code has few sentence
    ends, so split_long would return the whole block; a line is the unit a reader can cite."""
    cuts = [start] + [start + m.end() for m in re.finditer(rb"\n", data[start:end])] + [end]
    pieces, piece_start, words = [], start, 0
    for a, b in zip(cuts, cuts[1:]):
        w = len(data[a:b].split())
        if words and words + w > target_words:
            pieces.append((piece_start, a))
            piece_start, words = a, 0
        words += w
    pieces.append((piece_start, end))
    return [trim(data, a, b) for a, b in pieces if data[a:b].strip()]


def passages_of(data: bytes, items, target_words: int, max_words: int, split=split_long):
    """Merge a section's blocks into passages; items are (start, end, line) byte ranges. A block over max_words
    is cut by ``split`` (sentence ends for markdown, lines for code and text)."""
    out, cur, words = [], None, 0
    for start, end, _ in items:
        start, end = trim(data, start, end)
        w = len(data[start:end].split())
        if w > max_words:
            if cur:
                out.append(cur)
                cur, words = None, 0
            out.extend(split(data, start, end, max_words, target_words))
            continue
        if cur and words + w > target_words:
            out.append(cur)
            cur, words = None, 0
        cur = (cur[0], end) if cur else (start, end)
        words += w
    if cur:
        out.append(cur)
    return out


YAML_SUFFIXES = (".yaml", ".yml")
FRONT_MATTER = re.compile(rb"\A---[ \t]*\r?\n(.*?\r?\n)?---[ \t]*(?:\r?\n|\Z)", re.S)
FRONT_TITLE = re.compile(rb"^title:[ \t]*(.+?)[ \t]*$", re.M)
MD_LINK = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")
MD_EMPHASIS = re.compile(r"(\*\*|__)(.+?)\1")


def file_label(path: Path, name: str) -> str:
    """``parent/name``: files of the same name in sibling directories (``variant_a/config.yaml``,
    ``variant_b/config.yaml``, ``obc/index``) are variants a reader and a title scope must tell apart. Derived from
    the path alone, so scan, refresh and rebuild agree."""
    return f"{path.parent.name}/{name}" if path.parent.name else name


def front_matter(data: bytes):
    """(end, title) of a leading YAML front matter block (Jekyll, Hugo, MkDocs): where the text starts, after a
    byte order mark if there is one."""
    lead = len(BOM) if data.startswith(BOM) else 0
    m = FRONT_MATTER.match(data[lead:])
    if not m:
        return lead, None
    t = FRONT_TITLE.search(m.group(1) or b"")
    title = t.group(1).decode("utf-8", "replace").strip().strip("\"'") if t else None
    return lead + m.end(), title or None


def heading_text(title: str) -> str:
    """A heading's plain text: ``[OBC]({{site.url}}/obc/)`` is ``OBC``, ``**Structure**`` is ``Structure``."""
    return MD_EMPHASIS.sub(r"\2", MD_LINK.sub(r"\1", title)).strip() or title


def yaml_context(data: bytes):
    """A function from a 1-based line to the names of the YAML nodes enclosing it, outermost first: a mapping key
    (``objects``) and, for a list item, its ``name`` (or first scalar ``key: value``). None if the file does not
    parse, so a malformed file is still scanned as plain text."""
    try:
        import yaml
        text = data.decode("utf-8", "replace")
        root = yaml.compose(text, Loader=yaml.SafeLoader)
    except Exception:
        return None
    lines = text.splitlines()
    spans = []  # (first line, last line, depth, label), lines 1-based

    def last_line(node):
        """A node's end mark is where the next token starts; a mark after only indentation ends the line before."""
        m = node.end_mark
        prefix = lines[m.line][:m.column] if m.line < len(lines) else ""
        return m.line if not prefix.strip() else m.line + 1

    def item_label(node):
        if not isinstance(node, yaml.MappingNode):
            return None
        scalars = [(k.value, v.value) for k, v in node.value
                   if isinstance(k, yaml.ScalarNode) and isinstance(v, yaml.ScalarNode)]
        for k, v in scalars:
            if k == "name":
                return v
        return f"{scalars[0][0]}: {scalars[0][1]}" if scalars else None

    def visit(node, depth):
        if isinstance(node, yaml.MappingNode):
            for k, v in node.value:
                if isinstance(k, yaml.ScalarNode) and not isinstance(v, yaml.ScalarNode):
                    spans.append((k.start_mark.line + 1, last_line(v), depth, k.value))
                    visit(v, depth + 1)
        elif isinstance(node, yaml.SequenceNode):
            for item in node.value:
                label = item_label(item)
                if label:
                    spans.append((item.start_mark.line + 1, last_line(item), depth, label))
                visit(item, depth + 1)

    if root is not None:
        visit(root, 0)
    spans.sort(key=lambda s: s[2])

    def at(line: int):
        return [label for first, last, _, label in spans
                if first <= line <= last and (first < line or last > line)]
    return at


def scan_file(path: Path, target_words: int, max_words: int, id_patterns=(), text: bool = False, reader=None,
              image_describer=None):
    """Scan one file. ``reader`` (a ``docmem.readers.Reader``) renders a non-markdown format to markdown first. ``text`` (code and text files, see iter_files; any file whose suffix is not a markdown one)
    cuts it with no heading detection, so its one section is the file: passages carry the path [parent/file name]
    and the file has no links. A YAML file's passages also carry the names of their enclosing nodes.
    ``image_describer`` (a ``docmem.vision.Describer``) describes the pictures a reader reports."""
    if reader is not None and not text:
        from .readers import render_file, render_with_pictures
        images = None
        try:
            raw, md, images = render_with_pictures(path, reader)
        except Exception as e:  # the text matters more; without "images" the index keeps those it has
            if reader.pictures is None:
                raise
            raw, md = render_file(path, reader)
            print(f"docmem scan: no pictures of {path}: {type(e).__name__}: {e}", file=sys.stderr)
        if image_describer is not None and images:
            from .readers import describe_picture_records

            images = describe_picture_records(raw, path, reader, images, image_describer)
        doc = {"uri": path.resolve().as_uri(), "sha256": hashlib.sha256(raw).hexdigest(), "size": len(raw),
               "mtime": path.stat().st_mtime, "title": None, "format": path.suffix.lower(), "extractor": reader.name}
        links = markdown_links(md, doc["uri"], id_patterns) if reader.links else []
        yield from scan_bytes(md, doc, file_label(path, path.stem), target_words, max_words, links=links,
                              images=images)
        return
    data = path.read_bytes()
    doc = {"uri": path.resolve().as_uri(), "sha256": hashlib.sha256(data).hexdigest(), "size": len(data),
           "mtime": path.stat().st_mtime, "title": None}
    if text or path.suffix.lower() not in SUFFIXES:
        label = file_label(path, path.name)
        doc["title"] = label
        context = yaml_context(data) if path.suffix.lower() in YAML_SUFFIXES else None
        yield from scan_bytes(data, doc, label, target_words, max_words, links=[], markdown=False, context=context)
        return
    yield from scan_bytes(data, doc, file_label(path, path.stem), target_words, max_words, id_patterns=id_patterns)


def scan_bytes(data: bytes, doc: dict, fallback_title: str, target_words: int, max_words: int,
               links=None, id_patterns=(), markdown: bool = True, context=None, images=None):
    """Cut markdown ``data`` into the doc's records. ``doc`` holds the doc record's fields (uri, sha256,
    size, mtime, and for a derived text "format", "extractor", ...); title None means the first "# "
    heading, else fallback_title. Offsets are into ``data``. ``markdown=False`` cuts code or text: no headings,
    blocks split at line ends.

    ``links`` are the document's links (docmem.links), given by a derived text's extractor. Without them a
    markdown document (no "extractor") has its links read from ``data`` with ``id_patterns``; a derived text
    without them has none. ``images`` likewise: records with their "path", or an "offset" into ``data``."""
    uri = doc["uri"]
    if images is None and markdown and "extractor" not in doc and uri.startswith("file://"):
        images = markdown_images(data, uri)
    if links is None:
        links = [] if "extractor" in doc else markdown_links(data, uri, id_patterns)
    links = sorted(links, key=lambda r: r["offset"])
    # a leading front matter block is metadata, not a passage; its title names a page with no "# " heading
    text_at, fm_title = front_matter(data) if markdown else (0, None)
    events = list(blocks(data, markdown, text_at))
    if markdown:
        events = [(k, lvl, heading_text(t), s, e, ln) if k == "heading" else (k, lvl, t, s, e, ln)
                  for k, lvl, t, s, e, ln in events]
    title = doc.get("title") or next((t for kind, lvl, t, *_ in events if kind == "heading" and lvl == 1),
                                     fm_title or fallback_title)
    split = split_long if markdown else split_lines
    yield {"type": "doc", **doc, "title": title, **({} if images is None else {"images": len(images)})}

    # sections: (path, level, start, line) in order; a section spans to the next heading of the same or
    # a higher level. The text before the first heading is the section with path [title].
    heads = [(lvl, t, s, ln) for kind, lvl, t, s, e, ln in events if kind == "heading"]
    stack, sections = [], []
    for lvl, t, s, ln in heads:
        stack = [x for x in stack if x[0] < lvl] + [(lvl, t)]
        sections.append(([x[1] for x in stack], lvl, s, ln))
    ends, open_ = [len(data)] * len(sections), []  # open_: the sections a next heading may still close
    for i, (_, lvl, s, _) in enumerate(sections):
        while open_ and sections[open_[-1]][1] >= lvl:
            ends[open_.pop()] = s
        open_.append(i)
    for (spath, lvl, s, ln), end in zip(sections, ends):
        yield {"type": "section", "uri": uri, "path": spath, "level": lvl, "offset": s, "length": end - s,
               "line": ln}

    # passages, section by section (a heading closes the current group of blocks)
    n_passages = 0
    group, cur_path = [], [title] if not heads or heads[0][0] != 1 else []
    head_i = -1
    counted_to, line = 0, 1  # passages come in order, so lines are counted once

    def flush():
        nonlocal n_passages, counted_to, line
        for a, b in passages_of(data, group, target_words, max_words, split):
            span = data[a:b]
            line += data.count(b"\n", counted_to, a)
            counted_to = a
            n_passages += 1
            path = cur_path or [title]
            if context is not None:  # the YAML nodes enclosing the whole passage, not only its first line
                first, last = context(line), context(line + span.count(b"\n"))
                common = 0
                while common < min(len(first), len(last)) and first[common] == last[common]:
                    common += 1
                path = path + first[:common]
            yield {"type": "passage", "uri": uri, "path": path, "offset": a, "length": b - a,
                   "line": line, "end_line": line + span.count(b"\n"),
                   "sha256": hashlib.sha256(span).hexdigest(), "text": span.decode("utf-8", "replace")}

    for kind, lvl, t, s, e, ln in events:
        if kind == "heading":
            yield from flush()
            group = []
            head_i += 1
            cur_path = sections[head_i][0]
        else:
            group.append((s, e, ln))
    yield from flush()
    for r in links:
        yield {"type": "link", "uri": uri, "offset": r["offset"], "length": r["length"], "anchor": r["anchor"],
               "target": r["target"], "kind": r["kind"], "fragment": r["fragment"]}
    at, line = 0, 1
    for r in sorted(images or (), key=lambda r: r.get("offset", 0)):
        r = dict(r)
        if (offset := r.pop("offset", None)) is not None:
            line += data.count(b"\n", at, offset)
            at = offset
            inside = [p for p, _, s, _ in sections if s <= offset]
            r = {"path": inside[-1] if inside else [title], "line": line, **r}
        yield {"type": "image", "uri": uri, **r}
    yield {"type": "end", "uri": uri, "sections": len(sections), "passages": n_passages, "links": len(links)}


def scan_indexed_file(path: Path, extractor: str | None, target_words: int = 180, max_words: int = 320):
    """Scan a file again the way it was indexed: with the reader named by its passages' extractor, else as
    markdown or text (refresh and rebuild use this)."""
    reader = None
    if extractor:
        from .readers import get
        reader = get(extractor)
    yield from scan_file(path, target_words, max_words, reader=reader)


def is_text(path: Path, exts=(), names=()) -> bool:
    """A code or text file (--ext / --name): cut like markdown with no headings, its path the file name."""
    return path.suffix.lower() in exts or path.name in names


def iter_files(roots, exts=(), names=(), include_hidden: bool = False, reader_suffixes=()):
    """The files to scan: markdown suffixes, plus the code and text files named by ``exts`` (suffixes) or
    ``names`` (exact file names). Directories are walked recursively; hidden directories (a name starting with
    a dot) are skipped unless include_hidden."""
    for root in roots:
        p = Path(root)
        if p.is_dir():
            yield from sorted(f for f in p.rglob("*")
                              if f.is_file() and (f.suffix.lower() in SUFFIXES or is_text(f, exts, names)
                                                  or f.suffix.lower() in reader_suffixes)
                              and (include_hidden or not any(part.startswith(".")
                                                             for part in f.relative_to(p).parts)))
        elif p.is_file():
            yield p
        else:
            raise SystemExit(f"docmem scan: no such file or directory: {root}")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="docmem scan", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("roots", nargs="+", help="markdown files or directories (scanned recursively)")
    ap.add_argument("--target-words", type=int, default=180, help="merge blocks up to this many words")
    ap.add_argument("--max-words", type=int, default=320, help="split blocks longer than this")
    ap.add_argument("--id-pattern", action="append", default=[], metavar="REGEX",
                    help="every match is an id link (repeatable), e.g. '\\b[A-Z]{2,8}-\\d{1,6}\\b'")
    ap.add_argument("--ext", default="", metavar=".h,.cpp,...",
                    help="also scan files with these suffixes as code or text: blank-line blocks, no headings, "
                         "passage path [file name], no links")
    ap.add_argument("--name", action="append", default=[], metavar="FILE",
                    help="also scan files with this exact name as code or text (repeatable), e.g. CMakeLists.txt")
    ap.add_argument("--include-hidden", action="store_true",
                    help="scan hidden directories too (e.g. .github/workflows)")
    ap.add_argument("--reader", action="append", default=[], metavar="NAME",
                    help="also scan the files this reader handles (repeatable; `all` = every reader), e.g. html, pdf, "
                         "rst; see --list-readers. A suffix given to --ext stays plain text.")
    ap.add_argument("--describe-images", action="store_true",
                    help="let a vision model describe the pictures of Word, PDF and Visio files, so that `docmem images` "
                         "finds them by what they show. Sends each picture, its caption and the text around it, and the file's name to the "
                         "model's server")
    ap.add_argument("--vision-model", default=None, help="the model for --describe-images (default: ANTHROPIC_MODEL or DOCMEM_VISION_MODEL)")
    ap.add_argument("--list-readers", action="store_true", help="list the registered readers and exit")
    a = ap.parse_args(argv)
    from . import readers as readers_mod
    if a.list_readers:
        for r in readers_mod.all_readers():
            print(f"{r.short:8} {r.name:18} {' '.join(r.suffixes):22} {r.description}")
        return
    use_readers = readers_mod.select(a.reader)
    describer = None
    if a.describe_images:
        if not any(r.picture for r in use_readers):
            ap.error("--describe-images needs a reader that has pictures: --reader visio, docx, pdf or all")
        from .vision import Describer, build_vision_chat
        try:
            describer = Describer(build_vision_chat(vision_model=a.vision_model))
        except RuntimeError as e:
            raise SystemExit(f"docmem scan: {e}") from None
    for pattern in a.id_pattern:
        try:
            re.compile(pattern)
        except re.error as e:
            ap.error(f"--id-pattern {pattern!r}: {e}")
    exts = tuple(x.strip().lower() for x in a.ext.split(",") if x.strip())
    for x in exts:
        if not x.startswith("."):
            ap.error(f"--ext: {x!r} is not a suffix (start it with a dot)")
    out = sys.stdout
    uris, unread = [], []
    out.write(json.dumps({"type": "scan_start", "protocol": PROTOCOL}) + "\n")
    reader_suffixes = tuple(x for r in use_readers for x in r.suffixes if x not in exts)
    for f in iter_files(a.roots, exts, a.name, a.include_hidden, reader_suffixes):
        reader = None if f.suffix.lower() in SUFFIXES else readers_mod.for_path(f, use_readers)
        if is_text(f, exts, a.name):
            recs = scan_file(f, a.target_words, a.max_words, text=True)
        elif reader is not None:
            recs = scan_file(f, a.target_words, a.max_words, a.id_pattern, reader=reader,
                             image_describer=describer if reader.picture else None)
        else:
            recs = scan_file(f, a.target_words, a.max_words, a.id_pattern)
        uris.append(f.resolve().as_uri())  # a file that cannot be read still exists: --prune keeps what is indexed
        try:
            recs = list(recs)
        except Exception as e:  # a reader's library may raise anything on a damaged file
            unread.append(f)
            print(f"docmem scan: skipped {f}: {type(e).__name__}: {e}", file=sys.stderr)
            continue
        for rec in recs:
            out.write(json.dumps(rec, ensure_ascii=False) + "\n")
    out.write(json.dumps({"type": "scan_end", "roots": [Path(r).resolve().as_uri() for r in a.roots],
                          "uris": uris}) + "\n")
    out.flush()
    if describer:
        print(f"docmem scan: {describer.summary()}", file=sys.stderr)
    if unread:
        print(f"docmem scan: {len(unread)} of {len(uris)} files could not be read", file=sys.stderr)


if __name__ == "__main__":
    main()
