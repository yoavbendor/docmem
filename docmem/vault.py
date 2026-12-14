"""Write a `docmem export` directory as an Obsidian vault, and check a vault's links.

    docmem vault EXPORT_DIR VAULT_DIR      # writes VAULT_DIR/<scope>/...
    docmem vault --check VAULT_DIR         # every [[link]], heading and ![[embed]] resolves
    docmem vault EXPORT_DIR /dev/shm/wiki --db DB --related 3 --min-sim 0.8   # + similar sections, in RAM

With --related K, each section is followed by a `Related:` line linking its K nearest sections of other documents
in the export, by the stored section vectors (docmem.vault_related; no embedding, no source read). Writing the vault
under /dev/shm keeps the text in memory only: it is gone at reboot, or when the folder is removed.
3 links at --min-sim 0.8 is what a link evaluation on a 400-page wiki supports (rsysdsl docs/eval/wiki_vs_docmem): a judge rated
30 % of links below 0.8 useful, 42 % at 0.80-0.85 and 55 % above, against 32 % for the links in the text.

One note per document, in export order, named after its title (made safe for file names and links; a
clash gets its folder, "SYS-A - ICD.xlsx", when the folders differ, else " (2)", " (3)"). Each note has YAML front matter (source, original URL, status, sections),
an "Open original" link, every indexed section in source order (a section whose text could not be read
is a warning callout with its status), and a folded list of all outgoing links. Links become
[[Note#Heading|text]] when the destination is in the export (Note is the shortest name that is unique in the
vault, so the link resolves whichever folder is opened as the vault; a heading in the same note is
[[#Heading]]), [text](url) when it has a web URL, and stay plain text otherwise. The scope gets an index
note and the coverage report.

Assets the export saved are copied to <scope>/_attachments/<Note>/: a Visio preview is embedded under the
source callout with a link to the .vsdx, and the figures of a rendered Word/PDF extraction are embedded
where its text references them (with a link to the PDF). Index pages (identifiers, concepts, ontology,
learned terms, your --terms phrases, link topics) go under <scope>/_index/: see docmem.vault_index.
"""

import argparse
import json
import re
import shutil
import sys
from collections import Counter, defaultdict
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit

import yaml

from . import store, vault_index
from .documents import filename_from_source

UNSAFE = re.compile(r'[\\/:*?"<>|#^\[\]]')
LINK_UNSAFE = re.compile(r"[#|^\[\]]")
MD_LINK = re.compile(r"(?<!!)\[([^\]\n]+)\]\(([^)\s]+)\)")
MD_IMAGE = re.compile(r"!\[([^\]\n]*)\]\(([^)\s]+)\)")
WIKI_SPAN = re.compile(r"!?\[\[[^\]\n]*\]\]")
ATTACHMENTS = "_attachments"
ASSETS = "_assets"
RENDERED_FILES = ("document.pdf",)
RENDERED_DIRS = ("document_figures",)
HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
HEADING_LINE = re.compile(r"^#{1,6}\s.*$", re.MULTILINE)
SEP = " › "


def safe_name(title, limit=120):
    name = UNSAFE.sub("-", title).strip().strip(".") or "untitled"
    return name[:limit].rstrip()


def load_export(export_dir):
    export_dir = Path(export_dir)
    plan = json.loads((export_dir / "plan.json").read_text(encoding="utf-8"))
    docs = [json.loads(line) for line in (export_dir / "documents.jsonl").read_text(encoding="utf-8").splitlines()]
    sections = defaultdict(list)
    for line in (export_dir / "sections.jsonl").read_text(encoding="utf-8").splitlines():
        s = json.loads(line)
        sections[s["uri"]].append(s)
    links = json.loads((export_dir / "links.json").read_text(encoding="utf-8"))["links"]
    coverage = json.loads((export_dir / "coverage.json").read_text(encoding="utf-8"))
    if coverage.get("check_only"):
        raise SystemExit("docmem vault: the export was made with --check-only and has no text")
    for ss in sections.values():
        own_text(ss)
    return plan["scope"], sorted(docs, key=lambda d: d["number"]), sections, links, coverage


def own_text(sections):
    """Cut each section's text where its first subsection starts, in place.

    An indexed section spans its whole subtree (offset and length are bytes of the extracted text), so
    the read-back text of "Program recovery" also holds "Command module redesign". The note writes
    every section, so each keeps only the part before the next section that starts inside it."""
    spans = sorted((s for s in sections if isinstance(s.get("offset"), int) and s.get("length")),
                   key=lambda s: s["offset"])
    for i, s in enumerate(spans):
        nxt = spans[i + 1]["offset"] if i + 1 < len(spans) else None
        if not s.get("text") or nxt is None or not s["offset"] < nxt < s["offset"] + s["length"]:
            continue
        data = s["text"].encode("utf-8")
        cut = nxt - s["offset"]
        if cut < len(data):
            s["text"] = data[:cut].decode("utf-8", errors="ignore").rstrip() + "\n"
    return sections


DOCUMENT_EXTENSIONS = (".docx", ".xlsx", ".xlsm", ".xls", ".pdf", ".pptx", ".vsdx", ".csv", ".arxml")
OPAQUE_TITLE = re.compile(r"%[0-9A-Fa-f]{2}|^SharePoint[-/]")
PDF_EXTRACTION = " (PDF extraction)"  # the title docx_pdf gives the PDF extraction of a DOCX


def display_title(doc):
    """The name a reader sees: the document's file name when its indexed title is an encoded SharePoint
    address (the file name is in the link's ?file= parameter); otherwise the title itself. The title stays
    as indexed: it is what the source lookup uses. An opaque sharing link has no file name, so it keeps its title."""
    title = doc["title"]
    if not OPAQUE_TITLE.search(title):
        return title
    # the file name the index stored (a reindex), else the one in the link; a sharing link has neither
    candidates = [doc.get("file_name") or ""]
    candidates += [PurePosixPath(filename_from_source(s)).name.strip() if s else "" for s in
                   (doc.get("original_uri") or "", title)]
    name = next((c for c in candidates if c.lower().endswith(DOCUMENT_EXTENSIONS)), "")
    if not name:
        return title
    if title.endswith(PDF_EXTRACTION):  # the extraction of the file, named apart from the file itself
        return PurePosixPath(name).stem + PDF_EXTRACTION
    return name


def _doc_path(doc):
    """The document's file path (a SharePoint library path, a local path), or None."""
    for s in (doc.get("original_uri") or "", doc["uri"]):
        path = filename_from_source(s) if "file=" in s else unquote(urlsplit(s).path)
        if path and PurePosixPath(path).parent.name:
            return PurePosixPath(path)
    return None


def _folder(doc):
    """The folder a document sits in (a SharePoint library folder, a directory), or ''."""
    path = _doc_path(doc)
    return path.parent.name if path else ""


# folders that hold old or unfinished revisions, and the status line a document states its own status in
SUPERSEDED_FOLDER = re.compile(r"^(?:archives?|archived|old(?: versions?)?|obsolete|superseded|previous(?: versions?)?|"
                               r"history|retired|withdrawn)$", re.I)
DRAFT_FOLDER = re.compile(r"^(?:drafts?|wip|work in progress|proposed|in review)$", re.I)
STATUS_LINE = re.compile(r"\bstatus\s*[:=]\s*\**\s*(superseded|obsolete|withdrawn|cancell?ed|retired|draft|proposed|"
                         r"in review|preliminary)\b", re.I)


def revision_status(doc, sections):
    """"superseded" or "draft" when the document's folder (`Archive/`, `Drafts/`) or its own status line near the
    top ("Status: Superseded") says so; None for a current document or one that does not say."""
    path = _doc_path(doc)
    folders = [p for p in (path.parent.parts if path else ())]
    found = set()
    if any(SUPERSEDED_FOLDER.match(f) for f in folders):
        found.add("superseded")
    if any(DRAFT_FOLDER.match(f) for f in folders):
        found.add("draft")
    head = "\n".join(s.get("text") or "" for s in sections if s.get("status", "ok") == "ok")[:2000]
    m = STATUS_LINE.search(head)
    if m:
        found.add("draft" if m.group(1).lower() in ("draft", "proposed", "in review", "preliminary") else "superseded")
    return "superseded" if "superseded" in found else ("draft" if found else None)


COPY_FORMATS = {*DOCUMENT_EXTENSIONS, ".html", ".htm", ".md", ".rst", ".txt", ".doc", ".ppt", ".odt", ".rtf",
                ".reqif", ".reqifz", ".xml"}


def same_documents(docs):
    """{uri: [uris of the same document in another format]}: files of one name in one folder with different
    suffixes (`Thermal ICD.pdf` and `.html`), and a DOCX with its PDF extraction."""
    groups = defaultdict(list)
    for d in docs:
        path = _doc_path(d)
        if path is None or path.suffix.lower() not in COPY_FORMATS:  # `John_F._Kennedy` has no format suffix
            continue
        stem = PurePosixPath(display_title(d).removesuffix(PDF_EXTRACTION)).stem if display_title(d).lower().endswith(
            DOCUMENT_EXTENSIONS) else path.stem
        groups[(str(path.parent).casefold(), stem.casefold())].append(d)
    out = {}
    for group in groups.values():
        kinds = {(_doc_path(d).suffix.lower(), display_title(d).endswith(PDF_EXTRACTION)) for d in group}
        if len(group) > 1 and len(kinds) == len(group):
            for d in group:
                out[d["uri"]] = [o["uri"] for o in group if o is not d]
    for src, extract in _extractions(docs):  # also when a sharing link names no file or folder
        for a, b in ((src, extract), (extract, src)):
            out.setdefault(a, [])
            if b not in out[a]:
                out[a].append(b)
    return out


def _extractions(docs):
    """(document uri, its PDF extraction's uri): a `docmem-docx://` URI names the bridge page and revision
    (`index?oldid=N`) it was made from, which is the original's own URI."""
    from .docx_pdf import uri_parts
    by_uri = {d["uri"] for d in docs}
    for d in docs:
        if not d["uri"].startswith("docmem-docx://"):
            continue
        try:
            index, oldid, _ = uri_parts(d["uri"])
        except (ValueError, KeyError):
            continue
        if f"{index}?oldid={oldid}" in by_uri:
            yield f"{index}?oldid={oldid}", d["uri"]


def note_names(docs, taken=()):
    """{uri: note name}, unique case-insensitively in export order and against `taken` (the names of notes
    already in the vault, so that a plain [[name]] link means one note in the whole vault)."""
    names, used = {}, Counter()
    taken = {t.casefold() for t in taken}
    bases = {d["uri"]: safe_name(display_title(d)) for d in docs}
    groups = defaultdict(list)
    for d in docs:
        groups[bases[d["uri"]].casefold()].append(d)
    for group in groups.values():  # files of one name in several folders: the folder tells them apart
        folders = [_folder(d) for d in group]
        if len(group) > 1 and all(folders) and len(set(f.casefold() for f in folders)) == len(group):
            for d, f in zip(group, folders):
                bases[d["uri"]] = safe_name(f"{f} - {bases[d['uri']]}")
    for d in docs:
        base = bases[d["uri"]]
        used[base.casefold()] += 1
        name = base if used[base.casefold()] == 1 else f"{base} ({used[base.casefold()]})"
        while name.casefold() in taken or name.casefold() in {n.casefold() for n in names.values()}:
            used[base.casefold()] += 1
            name = f"{base} ({used[base.casefold()]})"
        names[d["uri"]] = name
    return names


def heading_subpath(path, all_paths):
    """The Obsidian heading subpath for a section: its own heading, or with its parent when that heading
    text occurs more than once in the note. None when the heading cannot be written in a link."""
    parts = path.split(SEP)
    if len(parts) < 2:
        return None
    last = parts[-1]
    if LINK_UNSAFE.search(last):
        return None
    same = sum(1 for p in all_paths if p.split(SEP)[-1] == last)
    if same > 1 and len(parts) > 2 and not LINK_UNSAFE.search(parts[-2]):
        return f"{parts[-2]}#{last}"
    return last


def link_name(path):
    """What a link calls a vault file: a note by its name without ".md", any other file with its extension."""
    return path[:-3] if path.endswith(".md") else path


def suffix_index(paths):
    """{casefolded trailing part of a link name: [paths]}: every way of naming each file by its last parts."""
    index = defaultdict(list)
    for p in paths:
        parts = link_name(p).split("/")
        for k in range(1, len(parts) + 1):
            index["/".join(parts[-k:]).casefold()].append(p)
    return index


def shortest_forms(paths):
    """{path: its shortest link name}, Obsidian's "shortest path when possible" rule: the fewest trailing parts
    that name exactly one file. A name two files share keeps the parts that tell them apart."""
    index, forms = suffix_index(paths), {}
    for p in paths:
        parts = link_name(p).split("/")
        forms[p] = next(("/".join(parts[-k:]) for k in range(1, len(parts) + 1)
                         if len(index["/".join(parts[-k:]).casefold()]) == 1), link_name(p))
    return forms


class Targets:
    """The link names of every file in a vault, so a link is written the way Obsidian reads it from any root."""

    def __init__(self, paths):
        self.forms = shortest_forms(sorted(set(paths)))

    def form(self, path):
        return self.forms.get(path, link_name(path))


class Linker:
    def __init__(self, scope_dir, names, sections, targets):
        self.scope_dir, self.names, self.targets = scope_dir, names, targets
        self.paths = {uri: [s["path"] for s in ss] for uri, ss in sections.items()}
        self.section_path = {s["section_id"]: s["path"] for ss in sections.values() for s in ss}

    def note_form(self, uri):
        """The link name of a document's note in this vault (None if the document has none)."""
        name = self.names.get(uri)
        return self.targets.form(f"{self.scope_dir}/{name}.md") if name else None

    def internal(self, link):
        """(wikilink target, label) for a destination in the vault, else None."""
        for dest in link["destinations"]:
            target = self.note_form(dest["uri"])
            if not target:
                continue
            candidates = dest.get("section_candidates") or []
            if dest.get("section_status") == "resolved" and len(candidates) == 1:
                sub = heading_subpath(candidates[0]["path"], self.paths.get(dest["uri"], []))
                if sub:
                    target += "#" + sub
            return target
        return None

    def render(self, link, text):
        label = text.replace("|", "-").replace("]", ")").replace("[", "(")
        target = self.internal(link)
        if target:
            return f"[[{target}|{label}]]", "internal"
        if link.get("target_url"):
            return f"[{label}]({link['target_url']})", "external"
        return None, "plain"


def _row_record(line):
    """The JSON of one worksheet row (`docmem` excel/bridge row line), or None."""
    if not line.startswith("{"):
        return None
    try:
        value = json.loads(line)
    except ValueError:
        return None
    return value if isinstance(value, dict) and {"worksheet", "row", "cells"} <= value.keys() else None


def _is_header_row(rec):
    """A row whose every cell is its own inferred header (the sheet's header row)."""
    cells = rec["cells"]
    return bool(cells) and all(c.get("inferred_header") is not None and str(c.get("value")) == c["inferred_header"]
                               for c in cells)


def _table_text(text):
    """A table cell: pipes escaped, line breaks kept as <br>."""
    return text.replace("|", r"\|").replace("\r\n", "<br>").replace("\n", "<br>").replace("\r", "<br>")


def _cell_text(cell):
    text = "" if cell.get("value") is None else str(cell["value"])
    for label, key in (("Formula", "formula"), ("Link", "hyperlink")):
        if cell.get(key):
            text += ("<br>" if text else "") + f"{label}: {cell[key]}"
    return _table_text(text)


def _column_number(letters):
    n = 0
    for ch in letters:
        n = n * 26 + ord(ch) - 64
    return n


def _worksheet_table(run, raw_rows=False):
    """One worksheet's rows as a Markdown table; with ``raw_rows`` the JSON lines stay under it, folded (they
    double the note and every grep hit, so they are left to the export folder by default)."""
    name = run[0][0]["worksheet"]
    headers, letters = {}, set()
    for rec, _ in run:
        for cell in rec["cells"]:
            letters.add(cell["column"])
            if cell.get("inferred_header") and cell["column"] not in headers:
                headers[cell["column"]] = str(cell["inferred_header"])
    cols = sorted(letters, key=_column_number)
    head = ["Row"] + [f"{c} — {headers[c]}" if c in headers else c for c in cols]
    lines = [f"**Worksheet {_table_text(name)}**", "",
             "| " + " | ".join(_table_text(h) for h in head) + " |",
             "| " + " | ".join("---" for _ in head) + " |"]
    for rec, _ in run:
        if _is_header_row(rec):  # its names are the table's header line above
            continue
        by_column = {cell["column"]: cell for cell in rec["cells"]}
        row = [str(rec["row"])] + [_cell_text(by_column[c]) if c in by_column else "" for c in cols]
        lines.append("| " + " | ".join(row) + " |")
    if raw_rows:
        lines += ["", "> [!note]- Raw rows (JSON lines)", "> ```json"]
        lines += ["> " + line for _, line in run]
        lines.append("> ```")
    return "\n".join(lines)


def worksheet_tables(text, raw_rows=False):
    """Replace each run of worksheet row lines (same sheet, one after another) by a table view. The stored
    text stays JSON lines: the index, the units and the facts read those."""
    out, run = [], []
    for line in text.split("\n"):
        if not line.strip() and run:  # rows of one sheet are separated by blank lines
            continue
        rec = _row_record(line)
        if rec is not None and (not run or run[0][0]["worksheet"] == rec["worksheet"]):
            run.append((rec, line))
            continue
        if run:
            out.append(_worksheet_table(run, raw_rows))
            run = []
        if rec is not None:
            run.append((rec, line))
        else:
            out.append(line)
    if run:
        out.append(_worksheet_table(run, raw_rows))
    return "\n".join(out)


def place_links(text, links, linker, stats):
    """Rewrite the links of one section in its text; returns the new text."""
    # never place a link inside an image reference or an existing wikilink
    # nor on a heading line: a heading that becomes a link no longer matches links to it
    taken = [m.span() for m in MD_IMAGE.finditer(text)] + [m.span() for m in WIKI_SPAN.finditer(text)] + \
            [m.span() for m in HEADING_LINE.finditer(text)]

    def free(a, b):
        return all(b <= x or a >= y for x, y in taken)

    edits = []
    md_links = list(MD_LINK.finditer(text))
    for link in links:
        anchor = link["anchor"] or link["target"]
        replacement, kind = linker.render(link, anchor)
        span = next((m.span() for m in md_links if m.group(1) == anchor and free(*m.span())), None)
        if span is None and replacement is not None:
            pattern = re.compile(r"(?<![\w\[])" + re.escape(anchor) + r"(?![\w\]])")
            span = next((m.span() for m in pattern.finditer(text) if free(*m.span())), None)
        if span is None:
            stats["not_placed"] += 1
            continue
        taken.append(span)
        if replacement is None:  # a markdown link to nowhere becomes its text
            replacement = anchor
        edits.append((span, replacement))
        stats[f"inline_{kind}"] += 1
    for (a, b), replacement in sorted(edits, reverse=True):
        text = text[:a] + replacement + text[b:]
    return text


VISION = re.compile(r"^AI-generated description$", re.I)


def section_block(section, body):
    parts = section["path"].split(SEP)
    heading = f"{'#' * min(len(parts), 6)} {parts[-1]}"
    if section["status"] == "ok":
        first = next((line for line in body.splitlines() if line.strip()), "")
        if VISION.match(parts[-1].strip()):  # a model's reading of a figure, not text of the source
            body = ("> [!warning] AI-generated description: not from the source. A model described a figure; "
                    "check the figure before citing anything below.\n\n" + body.rstrip())
            return f"{heading}\n\n{body}"
        return body.rstrip() if HEADING.match(first) else f"{heading}\n\n{body.rstrip()}"
    if section["status"] == "no_passages":
        return heading
    return (f"{heading}\n\n> [!warning] Section not available ({section['status']})\n"
            f"> This section is indexed but its text could not be read back. See the original.")


def links_callout(links, linker):
    lines, seen = [], set()
    for link in links:
        target = linker.internal(link)
        label = link["target"] + (f" › {link['fragment']}" if link["fragment"] else "")
        label = label.replace("|", "-").replace("]", ")").replace("[", "(")
        if target:
            item = f"[[{target}|{label}]]"
        elif link.get("target_url"):
            item = f"[{label}]({link['target_url']})"
        else:
            item = f"{link['target']} (not in the corpus)"
        if item not in seen:
            seen.add(item)
            lines.append(f"> - {item}")
    if not lines:
        return ""
    return f"> [!links]- Outgoing links ({len(lines)})\n" + "\n".join(lines)


def copy_assets(doc, export_dir, root, scope_dir, note):
    """Copy one document's saved assets into the vault; returns {name: vault link path} of what was copied.
    Rendered figures go to <scope>/_assets/NNNNNN/ (numbered, not note-named: a note's name can be invalid on
    Windows), and their link path is relative to the scope folder."""
    number = int(doc.get("number", 0))
    source = Path(export_dir) / "assets" / f"{number:06d}"
    target = root / ATTACHMENTS / note
    copied = {}

    def copy(src, rel, base, prefix):
        dst = base / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        copied[rel] = f"{prefix}/{rel}"

    for item in doc.get("attachments") or []:
        name = Path(item.get("local_path") or "").name
        if item.get("download_status") == "saved" and name and (source / name).is_file():
            copy(source / name, name, target, f"{scope_dir}/{ATTACHMENTS}/{note}")
    rendered = source / "rendered"
    if (doc.get("rendered_assets") or {}).get("status") == "saved" and rendered.is_dir():
        for name in RENDERED_FILES:
            if (rendered / name).is_file():
                copy(rendered / name, f"rendered/{name}", target, f"{scope_dir}/{ATTACHMENTS}/{note}")
        for folder in RENDERED_DIRS:
            for f in sorted((rendered / folder).glob("*")) if (rendered / folder).is_dir() else ():
                if f.is_file():
                    copy(f, f"rendered/{folder}/{f.name}", root / ASSETS / f"{number:06d}", f"{ASSETS}/{number:06d}")
    for f in sorted((source / "media").glob("*")) if (source / "media").is_dir() else ():
        if f.is_file():  # wiki thumbnails (export --media-width)
            copy(f, f"media/{f.name}", target, f"{scope_dir}/{ATTACHMENTS}/{note}")
    return copied


REMOTE_WIDTH = 640


def load_media(doc, export_dir):
    path = Path(export_dir) / "assets" / f"{int(doc.get('number', 0)):06d}" / "media.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"media": [], "tables": []}


def _label(text):
    return re.sub(r"\s+", " ", text).replace("|", "-").replace("[", "(").replace("]", ")").strip()


def image_block(item, copied, stats, form):
    """One wiki image: the saved thumbnail or the wiki's own thumbnail, its caption and its file page."""
    caption = _label(item.get("caption", ""))
    local = copied.get(item.get("local", ""))
    if local:
        name = form(local)
        embed = f"![[{name}|{caption}]]" if caption else f"![[{name}]]"
        stats["media_local"] += 1
    else:
        embed = f"![{caption or item['file']}]({item['file_url']}&width={REMOTE_WIDTH})"
        stats["media_remote"] += 1
    note = " · ".join(x for x in (f"*{caption}*" if caption else "",
                                  f"[{_label(item['file'])} ↗]({item['page_url']})") if x)
    return f"{embed}\n{note}"


def media_by_section(found, paths, copied, stats, form):
    """({section path: [blocks]}, infobox callout) for one note; a path the note lacks (a skipped section)
    goes to its nearest ancestor that it has, else to the first section."""
    def home(path):
        while path not in paths and SEP in path:
            path = path.rsplit(SEP, 1)[0]
        return path if path in paths else (paths[0] if paths else path)

    out, infobox = defaultdict(list), []
    for item in found.get("media", []):
        if item["kind"] == "infobox":
            infobox.append(image_block(item, copied, stats, form))
        else:
            out[home(item["section"])].append(image_block(item, copied, stats, form))
    for table in found.get("tables", []):
        stats["tables"] += 1
        if table["kind"] == "infobox":
            infobox.append(table["markdown"])
        else:
            out[home(table["section"])].append(table["markdown"])
    label = next((t["caption"] for t in found.get("tables", []) if t["kind"] == "infobox"), "Infobox")
    callout = ""
    if infobox:
        callout = f"> [!abstract]- {_label(label)}\n" + "\n>\n".join(
            "\n".join("> " + line if line else ">" for line in block.splitlines()) for block in infobox)
    return out, callout


def asset_block(copied, form):
    """Embeds and links for a document's own files, placed under the source callout."""
    lines = []
    if "preview.png" in copied:
        lines.append(f"![[{form(copied['preview.png'])}]]")
    files = [(rel, path) for rel, path in copied.items()
             if rel in ("original.vsdx", "rendered/document.pdf") or rel.startswith("attachment-")]  # not media/
    if files:
        lines.append("Files: " + " · ".join(f"[[{form(path)}|{Path(rel).name}]]" for rel, path in files))
    return "\n\n".join(lines)


def embed_images(text, copied, stats):
    """Turn ![alt](document_figures/x.png) of a rendered extraction into an embed of the copied file.
    The embed names the file by its path in the scope (_assets/NNNNNN/...): that path is unique, so it resolves."""
    def swap(m):
        rel = "rendered/" + m.group(2).removeprefix("./")
        if rel not in copied:
            stats["images_missing"] += 1
            return m.group(0)
        stats["images_embedded"] += 1
        alt = m.group(1).replace("|", "-").replace("]", ")").replace("[", "(")
        return f"![[{copied[rel]}|{alt}]]" if alt else f"![[{copied[rel]}]]"
    return MD_IMAGE.sub(swap, text)


def front_matter(doc, sections, exported, revision=None, same_as=()):
    sha = next((s.get("doc_sha256") for s in sections if s.get("doc_sha256")), None)
    data = {
        "title": display_title(doc),
        "aliases": [display_title(doc)],
        "source": doc.get("original_uri"),
        "indexed_uri": doc["uri"],
        "source_type": doc["source_type"],
        "status": doc["status"],
        "sections": doc["sections"],
        "doc_sha256": sha,
        "exported": exported,
        "tags": ["docmem", f"docmem/status/{doc['status']}", f"docmem/source/{doc['source_type']}"],
    }
    if revision:  # superseded or draft: see revision_status
        data["revision_status"] = revision
        data["tags"].append(f"docmem/revision/{revision}")
    if same_as:
        data["same_as"] = [f"[[{n}]]" for n in same_as]
    return "---\n" + yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=1000) + "---"


def vault_files(vault_dir):
    """Vault-relative posix paths of the files in a vault (none for a folder that does not exist yet)."""
    vault = Path(vault_dir)
    if not vault.is_dir():
        return []
    return sorted(p.relative_to(vault).as_posix() for p in vault.rglob("*")
                  if p.is_file() and ".obsidian" not in p.parts)


def index_page_names(scope_dir):
    """The vault-relative paths of the index pages a scope may write (see vault_index)."""
    names = [f"{scope_dir}/_index/{scope_dir} {t}.md" for t in
             ("identifiers", "concepts", "ontology", "learned terms", "phrases", "topics")]
    return names + [f"{scope_dir}/_index/{scope_dir} indexes.md"]


def related_line(neighbours, linker, by_id):
    """One `Related:` line: similarity links to sections of other documents (see docmem.vault_related)."""
    items = []
    for sid, score in neighbours:
        s = by_id.get(sid)
        target = linker.note_form(s["uri"]) if s else None
        if not target:
            continue
        sub = heading_subpath(s["path"], linker.paths.get(s["uri"], []))
        label = (s["path"].split(SEP)[0] + (" › " + s["path"].split(SEP)[-1] if SEP in s["path"] else ""))
        label = label.replace("|", "-").replace("]", ")").replace("[", "(")
        items.append(f"[[{target}{'#' + sub if sub else ''}|{label}]] ({score:.2f})")
    return ("Related: " + " · ".join(items)) if items else ""


def write_vault(export_dir, vault_dir, *, phrases=(), indexes=True, max_refs=200, related=None, raw_rows=False):
    """``related``: {section id: [(section id, similarity)]} from docmem.vault_related; each section with
    neighbours gets a `Related:` line after its text."""
    scope, docs, sections, links, coverage = load_export(export_dir)
    by_id = {s["section_id"]: s for ss in sections.values() for s in ss}
    scope_dir = safe_name(scope)
    root = Path(vault_dir) / scope_dir
    if root.exists() and any(root.iterdir()):
        raise SystemExit(f"docmem vault: {root} is not empty")
    made = [p for p in (Path(vault_dir), *Path(vault_dir).parents) if not p.exists()]
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    # the notes of other scopes already in the vault keep their names: a [[name]] link means one note
    others = {p.rsplit("/", 1)[-1][:-3] for p in vault_files(vault_dir) if p.endswith(".md")
              and not p.startswith(f"{scope_dir}/")}
    names = note_names(docs, others)
    twins = same_documents(docs)
    copies = {doc["uri"]: copy_assets(doc, export_dir, root, scope_dir, names[doc["uri"]]) for doc in docs}
    # every file the vault will hold names the links: the ones on disk, and the notes and pages still to write
    planned = [f"{scope_dir}/{n}.md" for n in names.values()] + [
        f"{scope_dir}/{scope_dir} index.md", f"{scope_dir}/{scope_dir} coverage.md"] + index_page_names(scope_dir)
    targets = Targets(vault_files(vault_dir) + planned)
    linker = Linker(scope_dir, names, sections, targets)
    form = targets.form
    by_section, by_doc = defaultdict(list), defaultdict(list)
    for link in links:
        (by_section[link["source_section_id"]] if link["source_section_id"] else by_doc[link["source_uri"]]).append(link)
        if link["source_section_id"]:
            by_doc[link["source_uri"]].append(link)
    stats = Counter()
    for doc in docs:
        ss = sections.get(doc["uri"], [])
        source = doc.get("original_uri")
        header = (f"> [!info] Source\n> [Open original ↗]({source}) · status `{doc['status']}`"
                  if source else f"> [!info] Source\n> No public original location · status `{doc['status']}`")
        status = revision_status(doc, ss)
        same = [names[u] for u in twins.get(doc["uri"], [])]
        blocks = [front_matter(doc, ss, coverage["generated_at"], status, same), header]
        if status:
            blocks.append(f"> [!caution] {status.capitalize()} revision\n> The folder or the document's own status "
                          f"line marks this as a {status} revision: a value here may not be the current one.")
        if same:
            blocks.append("> [!info] Same document\n> " + " · ".join(f"[[{n}]]" for n in same)
                          + " (the same document in another format)")
        copied = copies[doc["uri"]]
        stats["attachments"] += len(copied)
        if asset_block(copied, form):
            blocks.append(asset_block(copied, form))
        media, infobox = media_by_section(load_media(doc, export_dir), [s["path"] for s in ss], copied, stats, form)
        if infobox:
            blocks.append(infobox)
        for s in ss:
            body = s.get("text", "")
            if s["status"] == "ok" and body:
                body = worksheet_tables(body, raw_rows)
                body = place_links(body, by_section.get(s["section_id"], []), linker, stats)
                body = embed_images(body, copied, stats)
            blocks.append(section_block(s, body))
            line = related_line((related or {}).get(s["section_id"], []), linker, by_id)
            if line:
                blocks.append(line)
                stats["related_lines"] += 1
                stats["related_links"] += line.count("[[")
            blocks += media.get(s["path"], [])
        callout = links_callout(by_doc.get(doc["uri"], []), linker)
        if callout:
            blocks.append(callout)
        (root / f"{names[doc['uri']]}.md").write_text("\n\n".join(blocks) + "\n", encoding="utf-8")
        stats["notes"] += 1
    index_counts = {}
    if indexes:
        terms_path = Path(export_dir) / "terms.json"
        terms = json.loads(terms_path.read_text(encoding="utf-8")) if terms_path.exists() else {}
        index_counts = vault_index.write_indexes(root, scope_dir, names, sections, links, linker, heading_subpath,
                                                 terms, list(phrases), max_refs, targets)
        stats.update({f"index_{k.lower().replace(' ', '_')}": v for k, v in index_counts.items()})
    index = [f"# {scope}", "", f"Exported {coverage['generated_at']} · {len(docs)} documents · "
             f"[[{form(f'{scope_dir}/{scope_dir} coverage.md')}|coverage report]]"
             + (f" · [[{form(f'{scope_dir}/_index/{scope_dir} indexes.md')}|indexes]]" if index_counts else ""), ""]
    for kind in sorted({d["source_type"] for d in docs}):
        index += [f"## {kind}", "", "| Document | Status | Sections | Original |", "|---|---|---|---|"]
        for d in docs:
            if d["source_type"] == kind:
                original = f"[↗]({d['original_uri']})" if d.get("original_uri") else ""
                index.append(f"| [[{linker.note_form(d['uri'])}\\|{display_title(d).replace('|', '-')}]] | "
                             f"{d['status']} | {d['sections']} | {original} |")
        index.append("")
    (root / f"{scope_dir} index.md").write_text("\n".join(index), encoding="utf-8")
    (root / f"{scope_dir} coverage.md").write_text((Path(export_dir) / "coverage.md").read_text(encoding="utf-8"),
                                                    encoding="utf-8")
    # the notes hold the sources' text: the folders this wrote are the owner's only (the index stores no text)
    for d in [*reversed(made), root, *(p for p in root.rglob("*") if p.is_dir())]:
        if d.is_dir():
            d.chmod(0o700)
    return {"vault": str(root), **dict(sorted(stats.items()))}


# ---------------------------------------------------------------- check

WIKILINK = re.compile(r"(!?)\[\[([^\]|]+?)(?:\|[^\]]*)?\]\]")


def note_headings(text):
    stack, out = [], set()
    in_code = False
    for line in text.splitlines():
        if line.startswith("```"):
            in_code = not in_code
        m = None if in_code else HEADING.match(line)
        if m:
            level = len(m.group(1))
            stack = [h for h in stack if h[0] < level] + [(level, m.group(2))]
            names = [h[1] for h in stack]
            for i in range(len(names)):  # every suffix of the heading path is a valid subpath
                out.add("#".join(names[i:]))
    return out


def check_vault(vault_dir):
    """Every [[link]] and ![[embed]] must name exactly one file, by its shortest name (the name Obsidian shows
    and that resolves from any folder of the vault), and every #heading must exist in its note."""
    vault = Path(vault_dir)
    files = vault_files(vault)
    suffixes, forms = suffix_index(files), shortest_forms(files)
    notes = {link_name(f): f for f in files if f.endswith(".md")}
    headings, problems, counts = {}, [], Counter()
    for rel in files:
        if not rel.endswith(".md"):
            continue
        key, text = link_name(rel), (vault / rel).read_text(encoding="utf-8")
        if text.startswith("---\n"):
            try:
                end = text.index("\n---\n", 4)
                if not isinstance(yaml.safe_load(text[4:end]), dict):
                    raise ValueError("not a mapping")
                counts["front_matter_ok"] += 1
            except (ValueError, yaml.YAMLError) as exc:
                problems.append({"note": key, "problem": "front matter", "detail": str(exc)[:200]})
        for m in WIKILINK.finditer(text):
            embed, raw = m.group(1) == "!", m.group(2).replace("\\", "")
            target, _, sub = raw.partition("#")
            counts["embeds" if embed else "links"] += 1
            resolved = rel  # [[#Heading]] is a heading of the same note
            if target:
                hits = suffixes.get(target.casefold(), [])
                if not hits:
                    problems.append({"note": key, "problem": "missing target", "detail": raw})
                    continue
                if len(hits) > 1:
                    problems.append({"note": key, "problem": "ambiguous target", "detail": raw})
                    continue
                resolved = hits[0]
                # a path from the vault root is accepted too (the numbered _assets paths are written that way)
                if target != forms[resolved] and target.casefold() != link_name(resolved).casefold():
                    problems.append({"note": key, "problem": "not the shortest name",
                                     "detail": f"{raw} (write {forms[resolved]})"})
            if sub and resolved.endswith(".md"):
                if resolved not in headings:
                    headings[resolved] = note_headings((vault / resolved).read_text(encoding="utf-8"))
                if sub not in headings[resolved]:
                    problems.append({"note": key, "problem": "missing heading", "detail": raw})
    counts["notes"] = len(notes)
    return {"ok": not problems, **dict(sorted(counts.items())), "problems": problems}


def main(argv=None):
    parser = argparse.ArgumentParser(prog="docmem vault", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="check the vault in the only argument")
    parser.add_argument("paths", nargs="+", type=Path, metavar="PATH")
    parser.add_argument("--terms", type=Path, help="phrases to index: one per line, `Term = other; other`")
    parser.add_argument("--no-index", action="store_true", help="write no index pages")
    parser.add_argument("--max-refs", type=int, default=200, help="sections listed per index entry (default 200)")
    parser.add_argument("--db", type=Path, help="the database the export came from (needed for --related)")
    parser.add_argument("--related", type=int, default=0, metavar="K",
                        help="under each section, links to its K nearest sections of other documents (default 0)")
    parser.add_argument("--min-sim", type=float, default=0.6, help="least cosine similarity of a related link")
    parser.add_argument("--raw-rows", action="store_true",
                        help="keep each worksheet's JSON lines under its table (default: the table only)")
    args = parser.parse_args(argv)
    if args.check:
        if len(args.paths) != 1:
            parser.error("--check takes one vault directory")
        result = check_vault(args.paths[0])
        print(json.dumps(result, ensure_ascii=False, indent=1))
        if not result["ok"]:
            raise SystemExit(1)
        return
    if len(args.paths) != 2:
        parser.error("give EXPORT_DIR and VAULT_DIR")
    try:
        phrases = vault_index.read_terms_file(args.terms) if args.terms else []
        related = None
        if args.related:
            if not args.db:
                parser.error("--related needs --db")
            from . import vault_related
            store.configure(args.db)
            related = vault_related.related_for_export(store.kb_(), load_export(args.paths[0])[2],
                                                       k=args.related, min_sim=args.min_sim)
        result = write_vault(*args.paths, phrases=phrases, indexes=not args.no_index, max_refs=args.max_refs,
                             related=related, raw_rows=args.raw_rows)
    except (OSError, ValueError, KeyError) as exc:
        parser.error(f"{type(exc).__name__}: {exc}")
    except SystemExit as exc:
        if not isinstance(exc.code, str):
            raise
        parser.error(exc.code.removeprefix("docmem vault: "))
    check = check_vault(Path(result["vault"]))  # the scope folder: the vault a user opens
    result["check"] = {k: v for k, v in check.items() if k != "problems"} | {"problems": len(check["problems"])}
    print(json.dumps(result, ensure_ascii=False))
    if not check["ok"]:
        for p in check["problems"][:20]:
            print(f"vault check: {p['note']}: {p['problem']}: {p['detail']}", file=sys.stderr)
        raise SystemExit(1)
