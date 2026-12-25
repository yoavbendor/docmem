"""The pictures of documents behind the local bridge: SharePoint's Word, PDF and Visio files, and published drawings.

A picture is named by the file it is in and its place there, as for files on disk (docmem.pdf, docmem.office), and never
stored. The file is

- for a Word document the PDF docmem made of that version, in the source cache (docmem.docx_pdf);
- for a PDF or a Visio file on SharePoint what the bridge gives for its address;
- for a published drawing (a ``File:`` page) the original behind that page.

The bridge gives the current file. So a picture is recorded only from the revision the index holds, with the SHA-256 of
the file it was found in; a later file has another one, and its pictures read "changed" instead of being mixed up.
"""

from __future__ import annotations

import hashlib
import io
from pathlib import Path
import re
import sys
from urllib.parse import unquote, urlencode, urljoin, urlsplit, urlunsplit
import zipfile

from . import mediawiki, office, pdf, sources

_WIKI = re.compile(r"http://(?:127\.0\.0\.1|localhost|\[::1\])(?::\d+)?/", re.I)
VISIO = (".vsdx", ".vsdm")
_OPAQUE = re.compile(r"/:[bu]:/", re.I)  # a sharing link to a PDF or another file, which does not tell its name
_TRIES = 2


def records(uri: str, title: str, sections: list[list[str]], file_name: str = "") -> list[dict] | None:
    """The image records of one indexed document, given the heading paths of its text; None when it is of a kind that has
    none. Raises OSError, ValueError or SourceUnavailable when the file cannot be had in the version of ``uri``."""
    if uri.startswith("docmem-docx://"):
        data, status = _word(uri)
        if status != "ok":
            raise ValueError(f"the PDF of this version is {status}")
        return _of(data, uri, _name(title.removesuffix(" (PDF extraction)"), file_name), sections)
    match = mediawiki.INDEX_URI.match(uri)
    if not match or not _WIKI.match(uri):
        return None
    index, revid = match["index"], int(match["revid"])
    name = _name(title, file_name)
    if title.startswith("SharePoint/"):
        if not name.lower().endswith((".pdf", *VISIO)):
            if Path(name).suffix and not _OPAQUE.search(unquote(title)):
                return None
            name = (sources._bridge_version(index, revid) or {}).get("name") or ""
        if not name.lower().endswith((".pdf", *VISIO)):
            return None
        find, version = _shared, lambda: sources._bridge_version(index, revid)
    elif title.startswith("File:") and name.lower().endswith(VISIO):
        find, version = _published, lambda: None
    else:
        return None
    site = mediawiki.Site(index[: -len("index.php")] + "api.php")

    def now():
        pages = site.latest([title])
        return [page["revid"] for page in pages], version()

    before = now()
    if before[0] != [revid]:
        raise ValueError("the bridge has another revision now")
    address = find(site, title)
    data = sources.fetch(address, tries=_TRIES)
    if data is None:
        raise ValueError("the bridge does not have the file")
    if now() != before:
        raise ValueError("the file changed while it was read")
    return _of(data, address, name, sections)


def _name(title: str, file_name: str) -> str:
    from .documents import filename_from_source

    return Path(file_name or filename_from_source(title.removeprefix("File:"))).name


def _shared(site, title: str) -> str:
    source = sources._sharepoint_source(title)
    if source is None:
        raise ValueError("not a SharePoint address")
    return urlunsplit(("http", urlsplit(site.api).netloc, "/sharepoint", urlencode({"url": source}), ""))


def _published(site, title: str) -> str:
    reply = site.call({"action": "query", "prop": "imageinfo", "titles": title, "iiprop": "url|size|mime"})
    url = next((p["imageinfo"][0].get("url") for p in reply.get("query", {}).get("pages", []) if p.get("imageinfo")), None)
    address = urljoin(site.api, url or "").partition("#")[0]
    if not url or not _WIKI.match(address):
        raise ValueError("the bridge gives no address of its own for the original")
    return address


def _word(uri: str) -> tuple[bytes, str]:
    from . import docx_pdf  # which imports the scanner, and that the images

    archive, status = docx_pdf.get_archive(uri)
    if status != "ok":
        return b"", status
    try:
        with zipfile.ZipFile(io.BytesIO(archive)) as z:
            return z.read("document.pdf"), "ok"
    except (KeyError, zipfile.BadZipFile):
        return b"", "missing"


def _of(data: bytes, address: str, name: str, sections: list[list[str]]) -> list[dict]:
    reader = _reader(data)
    if reader is None:
        raise ValueError("the bridge gave neither a PDF nor a Visio file")
    _, found = reader[0](data, Path(name))
    digest = "sha256:" + hashlib.sha256(data).hexdigest()
    out = []
    for x in found:
        part = x["part"]
        number = int(re.match(r"page=(\d+)", part)[1])
        page = (x.get("path") or [x.get("page_name") or ""])[-1]
        out.append({**{k: v for k, v in x.items() if k not in ("part", "offset", "at", "page_name")},
                    "path": _place(number, page, sections) or [name, page or f"Page {number}"],
                    "source": f"{address}#{part}", "hash": digest})
    return out


def _place(number: int, name: str, sections: list[list[str]]) -> list[str] | None:
    """The first heading of the text that is this page's: "Page 3", or its own name."""
    for path in sections:
        last = " ".join(path[-1].split()) if path else ""
        if re.match(rf"page\s*{number}(?!\w)", last, re.I) or name and last.casefold() == name.casefold():
            return path
    return None


def _reader(data: bytes):
    """(its pictures, one of them) for the kind of file this is."""
    if data[:5] == b"%PDF-":
        return pdf.pictures, pdf.picture
    if data[:2] == b"PK":
        return office.vsdx_pictures, office.vsdx_picture
    return None


def add(stream: list[dict], file_name: str = "") -> None:
    """Put the pictures of the scanned document into its records. Its text matters more: when they cannot be had it says
    why, and the index keeps those it has."""
    doc = stream[0]
    try:
        found = records(doc["uri"], doc["title"], [r["path"] for r in stream if r["type"] == "section"],
                        file_name or doc.get("file_name", ""))
    except (Exception, sources.SourceUnavailable) as e:
        print(f"docmem: no pictures of {doc.get('title') or doc.get('uri')}: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
        return
    if found is not None:
        doc["images"] = len(found)
        stream[-1:-1] = [{"type": "image", "uri": doc["uri"], **x} for x in found]


def read_file(address: str, want: str) -> tuple[bytes, str]:
    """(the file a picture is in, status), checked by its hash."""
    if address.startswith("docmem-docx://"):
        data, status = _word(address)
        if status != "ok":
            return b"", status
    else:
        data = sources.fetch(address, tries=_TRIES)
        if data is None:
            return b"", "missing"
    return (data, "ok") if "sha256:" + hashlib.sha256(data).hexdigest() == want else (b"", "changed")


def cut(data: bytes, part: str) -> bytes | None:
    return _reader(data)[1](data, part)


async def collect(kb, log=print) -> dict:
    """Record the pictures of the documents already indexed, without indexing their text again. A document that has
    pictures in the index is left as it is: its URI names one revision."""
    from . import images, index, store

    files = [store.node_props({"id": i, **props}) for i, props in
             (await kb.get_filtered_graph_data([{"type": ["DocFile"]}], include_edges=False))[0]]
    have = {x["name"] for x in kb._nodes_where(types=["DocImage"])}
    done = {"documents": 0, "pictures": 0, "already_known": 0, "failed": []}
    for row in sorted(files, key=lambda x: x["name"]):
        uri = row["name"]
        if not uri.startswith("docmem-docx://") and not _WIKI.match(uri):
            continue
        if uri in have:
            done["already_known"] += 1
            continue
        sections = sorted(await store.nodes_of(kb, "DocSection", [uri]), key=lambda s: s.get("offset") or 0)
        try:
            found = records(uri, row["title"], [s["path"].split(" › ") for s in sections], row.get("file_name") or "")
        except (Exception, sources.SourceUnavailable) as e:
            done["failed"].append({"uri": uri, "title": row["title"], "why": f"{type(e).__name__}: {e}"})
            if images.unreachable(e):
                log("docmem images: the bridge does not answer; the other documents are left for the next run")
                break
            continue
        if found is None:
            continue
        done["documents"] += 1
        done["pictures"] += len(found)
        if found:
            embed, keep, gone = images.plan({"uri": uri}, found, {})
            await index.write(embed, keep, gone, index.Stats(), [])
        log(f"docmem images: {len(found)} pictures in {row['title']}")
    return done
