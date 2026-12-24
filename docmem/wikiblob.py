"""Trial: passages of a wiki revision as links into its raw page (Lance blob.v2 external references).

A passage is a range of the *cleaned* text (docmem.extract), but a link can only name bytes the wiki serves, the
raw wikitext. The extractors clean each section on its own, so the raw range of a passage's section is enough to
make its text again:

    raw page [position, position + size)  --hash-->  extractor  --[clean_offset, clean_length)-->  the passage

``sections`` finds the raw ranges, ``locate`` puts a passage into them, ``passage_text`` makes the text again.
``images`` lists the images a page shows; their link is the whole file. ``write`` stores rows of either kind with an
embedding, the link and a hash: no page text and no picture is in the table. ``read`` fetches
what links name, through nanolance (http and https need one built with libcurl).
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import hashlib
import json
import os
import re
from urllib.parse import unquote, urlencode

import mwparserfromhell
import pyarrow as pa

from .extract import RENDERERS
from .extract.wikiplain import HEADING
from .extract.wikivalues import render_values
from .sources import user_agent


@dataclass(frozen=True)
class Section:
    """One section's own text (without its subsections): bytes of the raw page, and of the cleaned page."""

    position: int
    size: int
    clean_position: int
    clean: bytes


@lru_cache(maxsize=256)  # a section holds several passages
def clean_section(raw: bytes, extractor: str) -> bytes:
    """The cleaned text of one raw section, its heading included."""
    title = "T"
    markdown = RENDERERS[extractor](title, raw.decode("utf-8"))[0].encode("utf-8")
    return markdown[len(f"# {title}\n\n"):].rstrip(b"\n")


def sections(raw: bytes, title: str, extractor: str) -> list[Section]:
    """The sections that make up the cleaned page, in order. Those the extractor leaves out (references, empty
    ones) are not listed. A page whose sections cleaned alone do not add up to the cleaned page (markup across a
    section border) is one single section: the whole page."""
    text = raw.decode("utf-8")
    page = RENDERERS[extractor](title, text)[0].encode("utf-8")
    cuts, at, seen = [0], 0, 0
    for m in HEADING.finditer(text):
        at += len(text[seen:m.start()].encode("utf-8"))
        seen = m.start()
        cuts.append(at)
    cuts.append(len(raw))
    out, cursor = [], len(f"# {title}\n\n".encode("utf-8"))
    for start, end in zip(cuts, cuts[1:]):
        clean = clean_section(raw[start:end], extractor) if end > start else b""
        if clean and page.startswith(clean, cursor) and page[cursor + len(clean):][:2] in (b"\n\n", b"\n"):
            out.append(Section(start, end - start, cursor, clean))
            cursor += len(clean) + 2
    if cursor < len(page):
        clean = clean_section(raw, extractor)
        return [Section(0, len(raw), page.index(clean), clean)]
    return out


def locate(found: list[Section], offset: int, length: int) -> tuple[Section, int]:
    """(section, offset in its cleaned text) of a passage given as a range of the cleaned page."""
    for s in reversed(found):
        if s.clean_position <= offset:
            if offset + length <= s.clean_position + len(s.clean):
                return s, offset - s.clean_position
            break
    raise ValueError(f"no section holds the passage at {offset}+{length}")


def passage_text(raw: bytes | None, row: dict) -> tuple[str, str]:
    """(text, status) of a passage from what ``read`` gave for its link: "ok", or without text "missing" (the page is
    gone) or "changed" (not the bytes indexed, or the extractor cleans them differently now)."""
    if raw is None:
        return "", "missing"
    if hashlib.sha256(raw).hexdigest() != row["raw_sha256"]:
        return "", "changed"
    text = clean_section(raw, row["extractor"])[row["clean_offset"]:row["clean_offset"] + row["clean_length"]]
    if hashlib.sha256(text).hexdigest() != row["clean_sha256"]:
        return "", "changed"
    return text.decode("utf-8"), "ok"


# ---------------------------------------------------------------- tables


def raw_uri(revid: int) -> str:
    return f"https://en.wikipedia.org/w/index.php?oldid={revid}&action=raw"


def passage_rows(raw: bytes, revid: int, title: str, extractor: str, passages: list[dict]) -> list[dict]:
    """The table rows of a page's passages (scan records with "path", "offset", "length", "sha256"), less their
    "vector"."""
    found, rows = sections(raw, title, extractor), []
    for p in passages:
        section, at = locate(found, p["offset"], p["length"])
        data = raw[section.position:section.position + section.size]
        rows.append({"id": p["id"], "page": p["uri"], "title": title, "path": " › ".join(p["path"]),
                     "uri": raw_uri(revid), "position": section.position, "length": section.size,
                     "raw_sha256": hashlib.sha256(data).hexdigest(), "extractor": extractor,
                     "clean_offset": at, "clean_length": p["length"], "clean_sha256": p["sha256"]})
    return rows


def write(path: str, rows: list[dict]):
    """A Lance dataset of ``rows``. Their "uri" (with "position" and "length", or neither for a whole file) become
    the blob.v2 external column "content"."""
    from nanolance import lance

    names = [n for n in rows[0] if n not in ("uri", "position", "length", "vector")]
    table = pa.table({n: [r[n] for r in rows] for n in names})
    vectors = pa.array([r["vector"] for r in rows], pa.list_(pa.float32(), len(rows[0]["vector"])))
    links = [lance.Blob.from_uri(r["uri"], r.get("position"), r.get("length")) for r in rows]
    table = table.append_column("vector", vectors).append_column(lance.blob_field("content"), lance.blob_array(links))
    return lance.write_dataset(table, path, mode="overwrite", data_storage_version="2.2",
                               allow_external_blob_outside_bases=True)


def rows_of(dataset, **query) -> list[dict]:
    """Rows with their "_rowid" and their link as the table holds it ("content"), nothing fetched."""
    return dataset.to_table(blob_handling="all_descriptions", with_row_id=True, **query).to_pylist()


def read(dataset, ids: list[int]) -> list[bytes | None]:
    """What the links of these rows ("_rowid") name, read by nanolance: a page is downloaded once however many of
    its passages are asked for. None where the source is gone; any other failure is raised."""
    os.environ.setdefault("NANOS3READER_HTTP_USER_AGENT", user_agent())
    out = []
    for i in ids:  # one at a time: a link to a whole file is asked for its size here, and may be gone
        try:
            out.append(dataset.take_blobs("content", ids=[i])[0].readall())
        except ValueError as e:
            if not re.search(r": HTTP (404|410)\b", str(e)):
                raise
            out.append(None)
    return out


def image_status(data: bytes | None, row: dict) -> str:
    """"ok", "changed" (another picture was uploaded under the name) or "missing"."""
    if data is None:
        return "missing"
    return "ok" if hashlib.sha1(data).hexdigest() == row["sha1"] else "changed"


# ---------------------------------------------------------------- images

IMAGE_FILE = re.compile(r"\.(?:jpe?g|png|svg|gif|tiff?|webp)$", re.I)
_LINKED = re.compile(r"^\s*:?\s*(?:file|image)\s*:\s*", re.I)
_OPTION = re.compile(r"^(?:thumb(?:nail)?|frame(?:d|less)?|border|left|right|center|none|baseline|middle|sub|super|top|"
                     r"text-top|bottom|text-bottom|upright(?:\s*=.*)?|(?:\d+)?(?:x\d+)?\s*px|"
                     r"(?:link|class|lang|page|thumbtime|start|end)\s*=.*)$", re.I)
_CAPTION = re.compile(r"caption|^alt", re.I)


def _file_name(name: str) -> str:
    name = " ".join(unquote(_LINKED.sub("", name)).replace("_", " ").split())
    return name[:1].upper() + name[1:]


def _plain(wikitext: str) -> str:
    """A caption or a heading as one line of text, without references, its value templates rendered."""
    code = mwparserfromhell.parse(re.sub(r"\{\{\s*(?:nbsp|space)\s*\}\}", " ", wikitext, flags=re.I))
    render_values(code)
    for tag in code.filter_tags(recursive=True, matches=lambda t: str(t.tag).strip().lower() == "ref"):
        try:
            code.remove(tag)
        except ValueError:  # inside a tag already removed
            pass
    return " ".join(code.strip_code().split())


def _from_options(name: str, options: list[str]) -> dict:
    """An image and its caption from the parts of a [[File:...]] link or a gallery line."""
    alt = next((o.split("=", 1)[1] for o in options if re.match(r"\s*alt\s*=", o)), "")
    text = [o for o in options if not _OPTION.match(o.strip()) and not re.match(r"\s*alt\s*=", o)]
    return {"file": _file_name(name), "caption": _plain(text[-1]) if text else "", "alt": _plain(alt)}


def images(raw: bytes, title: str) -> list[dict]:
    """Each use of an image in the page's own wikitext, section by section: file, caption, alt and heading path.
    Links, galleries and the image fields of infoboxes; images that a template brings along are not in the wikitext."""
    text = raw.decode("utf-8")
    marks = list(HEADING.finditer(text))
    out, stack = [], []
    for i in range(-1, len(marks)):
        if i >= 0:
            level = len(marks[i].group(1))
            stack = [x for x in stack if x[0] < level] + [(level, _plain(marks[i].group(2)))]
        path = " › ".join([title, *(name for _, name in stack)])
        start = marks[i].end() if i >= 0 else 0
        code = mwparserfromhell.parse(text[start:marks[i + 1].start() if i + 1 < len(marks) else len(text)])
        found = []
        for link in code.filter_wikilinks(recursive=True):
            if re.match(r"\s*(?:file|image)\s*:", str(link.title), re.I):
                found.append(_from_options(str(link.title), split_options(str(link.text or ""))))
        for tag in code.filter_tags(recursive=True, matches=lambda t: str(t.tag).strip().lower() == "gallery"):
            for line in str(tag.contents or "").splitlines():
                name, *options = split_options(line)
                if IMAGE_FILE.search(name.strip()):
                    found.append(_from_options(name, options))
        for template in code.filter_templates(recursive=True):
            fields = [(str(p.name).strip(), str(p.value).strip()) for p in template.params]
            for at, (_, value) in enumerate(fields):
                if IMAGE_FILE.search(value) and "\n" not in value and "[" not in value and "/" not in value:
                    # its caption is the next caption field, before the next image
                    caption = ""
                    for name, other in fields[at + 1:]:
                        if IMAGE_FILE.search(other):
                            break
                        if _CAPTION.search(name) and other:
                            caption = _plain(other)
                            if "caption" in name.lower():
                                break
                    found.append({"file": _file_name(value), "caption": caption, "alt": ""})
        out += [{**x, "path": path} for x in found if IMAGE_FILE.search(x["file"])]
    return out


def split_options(text: str) -> list[str]:
    """``text`` cut at each | that is not inside a [[link]] or a {{template}}."""
    parts, depth, at = [], 0, 0
    for m in re.finditer(r"\[\[|\]\]|\{\{|\}\}|\|", text):
        if m.group() == "|":
            if depth == 0:
                parts.append(text[at:m.start()])
                at = m.end()
        else:
            depth = max(0, depth + (1 if m.group() in ("[[", "{{") else -1))
    return [*parts, text[at:]]


def image_details(files: list[str], fetch, api: str = "https://en.wikipedia.org/w/api.php") -> dict[str, dict]:
    """file name -> address, SHA-1, size, kind, author and licence, 50 files a request. Files that the wiki does not
    have are left out."""
    out = {}
    files = list(dict.fromkeys(files))
    for start in range(0, len(files), 50):
        query = {"action": "query", "titles": "|".join("File:" + f for f in files[start:start + 50]),
                 "prop": "imageinfo", "iiprop": "url|size|mime|sha1|extmetadata",
                 "iiextmetadatafilter": "Artist|LicenseShortName|LicenseUrl", "format": "json", "formatversion": 2}
        reply = json.loads(fetch(f"{api}?{urlencode(query)}"))["query"]
        renamed = {n["to"]: n["from"] for n in reply.get("normalized", [])}
        for page in reply["pages"]:
            if page.get("imageinfo"):
                info = page["imageinfo"][0]
                about = {k: _plain(re.sub(r"<[^>]*>", " ", str(v["value"])))
                         for k, v in (info.get("extmetadata") or {}).items()}
                name = renamed.get(page["title"], page["title"]).removeprefix("File:")
                out[name] = {"uri": info["url"], "sha1": info["sha1"], "size": info["size"], "mime": info["mime"],
                             "width": info["width"], "height": info["height"], "author": about.get("Artist", ""),
                             "licence": about.get("LicenseShortName", ""), "licence_url": about.get("LicenseUrl", "")}
    return out
