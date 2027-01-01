"""Images (`docmem images`): find the pictures of the indexed documents by what is said about them.

    docmem images --db DB "how the lander is steered"             # the nearest pictures: caption, place, address
    docmem images --db DB "how the lander is steered" --save DIR  # and the picture files, each checked by its hash
    docmem images --db DB --bridge                                # add those of SharePoint documents already indexed
    docmem images --db DB --look                                  # look at the pictures too, for the next searches

A scanner reports the images a document shows (records of type "image"): `docmem scan` those of Markdown files
and, with ``--reader docx``, ``--reader pdf`` and ``--reader visio``, of Word, PDF and Visio files, `docmem scan-wiki
--images` those of Wikipedia. The indexer keeps each in the ``images`` table
(``store.IMAGES``): caption, heading path, size, author and licence, a vector of the path and caption, and a Lance
blob.v2 link to the picture file. The picture itself is never stored.

A search sees those words. After ``--look`` it also sees what the pictures show (docmem.looks): a local model turns each
picture in a local file into a vector. The first time this downloads the model, about 1.5 GB. Run it again after
indexing: only new and changed pictures are looked at.
"""

from __future__ import annotations

import argparse
import asyncio
from collections import Counter
import hashlib
import itertools
import json
import mimetypes
import os
from pathlib import Path
import re
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlencode, urlsplit

import mwparserfromhell
import numpy as np

from . import bridge_pictures, looks, readers, sources, store
from .extract.wikiplain import HEADING
from .extract.wikivalues import render_values
from .kb import Hit
from .links import _mask_code, _target

API = "https://en.wikipedia.org/w/api.php"


# ---------------------------------------------------------------- Markdown

_MD_IMAGE = re.compile(r"!\[([^\[\]]*)\]\(\s*(<[^<>\n]*>|[^\s()]*(?:\([^\s()]*\)[^\s()]*)*)(?:\s+(?:\"([^\"]*)\"|'([^']*)'))?\s*\)")
_HTML_IMAGE = re.compile(r"<img\s[^<>]*>", re.I)
_ATTRIBUTE = re.compile(r"\b(src|alt|title)\s*=\s*(?:\"([^\"]*)\"|'([^']*)')", re.I)


def markdown_images(data: bytes, base_uri: str) -> list[dict]:
    """The images a Markdown file shows, each with its "offset": local files that exist, hashed, and web addresses,
    which are not fetched and so have no hash. The caption is the title, the alt text stays what it is."""
    if b"![" not in data and b"<img" not in data.lower():
        return []
    text = data.decode("utf-8", "replace")
    masked, found = _mask_code(text), []
    for m in _MD_IMAGE.finditer(masked):
        found.append((m.start(), m.group(2), m.group(1), m.group(3) or m.group(4) or ""))
    for m in _HTML_IMAGE.finditer(masked):
        has = {k.lower(): a or b for k, a, b in _ATTRIBUTE.findall(m.group(0))}
        found.append((m.start(), has.get("src", ""), has.get("alt", ""), has.get("title", "")))
    out, files, at, offset = [], {}, 0, 0
    for start, address, alt, title in sorted(found):
        kind, target, _ = _target(address, base_uri) or ("", "", "")
        name = unquote(urlsplit(target).path.rsplit("/", 1)[-1])
        if not IMAGE_FILE.search(name) or not target.startswith(("file://", "http://", "https://")):
            continue
        if target not in files:
            files[target] = _local(target) if kind == "file" else {}
        if files[target] is None:
            continue  # no such file
        offset += len(text[at:start].encode("utf-8"))
        at = start
        out.append({"offset": offset, "source": target, "file": name, "caption": _line(title), "alt": _line(alt),
                    "mime": mimetypes.guess_type(name)[0] or "", **files[target]})
    return out


def _line(text: str) -> str:
    return " ".join(text.split())


def _local(uri: str) -> dict | None:
    try:
        with store.uri_path(uri).open("rb") as f:
            return {"hash": "sha256:" + hashlib.file_digest(f, "sha256").hexdigest(), "size": f.tell()}
    except (OSError, ValueError):
        return None


# ---------------------------------------------------------------- Wikipedia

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


def wiki_images(raw: bytes, title: str) -> list[dict]:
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


def image_details(files: list[str], fetch, api: str = API) -> dict[str, dict]:
    """file name -> address, SHA-1, size, kind, author and licence, 50 files a request. Files that the wiki does not
    have are left out."""
    out = {}
    files = list(dict.fromkeys(files))
    for start in range(0, len(files), 50):
        query = {"action": "query", "titles": "|".join("File:" + f for f in files[start:start + 50]),
                 "prop": "imageinfo", "iiprop": "url|size|mime|sha1|extmetadata",
                 "iiextmetadatafilter": "Artist|LicenseShortName|LicenseUrl", "format": "json", "formatversion": 2}
        try:
            reply = json.loads(fetch(f"{api}?{urlencode(query)}") or b"{}")["query"]
        except (ValueError, KeyError) as e:  # an error page, or the API's own {"error": ...}
            raise OSError(f"{urlsplit(api).hostname} gave no image details") from e
        renamed = {n["to"]: n["from"] for n in reply.get("normalized", [])}
        for page in reply["pages"]:
            if page.get("imageinfo"):
                info = page["imageinfo"][0]
                about = {k: _plain(re.sub(r"<[^>]*>", " ", str(v["value"])))
                         for k, v in (info.get("extmetadata") or {}).items()}
                name = renamed.get(page["title"], page["title"]).removeprefix("File:")
                out[name] = {"source": re.sub(r"\?utm_.*", "", info["url"]), "hash": "sha1:" + info["sha1"],
                             "size": info["size"], "mime": info["mime"], "width": info["width"], "height": info["height"], "author": about.get("Artist", ""),
                             "licence": about.get("LicenseShortName", ""), "licence_url": about.get("LicenseUrl", "")}
    return out


class WikiImages:
    """The image records of English Wikipedia pages. What Wikipedia says about each file is asked once and kept in
    ``cache``, a JSON file."""

    def __init__(self, cache: Path | None = None, fetch=sources.fetch):
        self.cache, self.fetch = cache, fetch
        self.known = json.loads(cache.read_text(encoding="utf-8")) if cache and cache.exists() else {}

    def ask(self, files) -> None:
        """Ask about the files not known yet, 50 a request, and keep each answer (None: no such file)."""
        new = [f for f in dict.fromkeys(files) if f not in self.known]
        for some in (new[i:i + 50] for i in range(0, len(new), 50)):
            self.known |= {**dict.fromkeys(some), **image_details(some, self.fetch)}
            if self.cache:
                tmp = self.cache.with_suffix(".tmp")
                tmp.write_text(json.dumps(self.known, ensure_ascii=False), encoding="utf-8")
                tmp.replace(self.cache)

    def records(self, raw: bytes, title: str) -> list[dict]:
        """Raises OSError when Wikipedia cannot be asked."""
        found = wiki_images(raw, title)
        self.ask(x["file"] for x in found)
        return [{**x, "path": x["path"].split(" › "), **self.known[x["file"]]} for x in found if self.known[x["file"]]]


# ---------------------------------------------------------------- the index


DESCRIBED = "AI description: "  # what follows in an alt text was written by a model, not by the document's author


def nodes(doc: dict, found: list[dict], stored: dict[str, dict] | None = None) -> list:
    """The DocImage nodes of a document's image records. A model's description is kept in the alt text, marked; a record
    without one keeps the description that ``stored`` has of the same picture of the same file."""
    DocImage, out, seen = store.models()[8], [], {}
    for r in found:
        path = " › ".join(r["path"])
        n = seen[path, r["source"]] = seen.get((path, r["source"]), -1) + 1
        about = {k: r[k] for k in DocImage.model_fields.keys() & r.keys() if k not in ("path", "name", "key")}
        said = r.get("caption") or r.get("alt") or r.get("nearby") or describe(r)
        x = DocImage(**about, name=doc["uri"], key=store.key("image", doc["uri"], path, r["source"], n), path=path)
        shows, old = r.get("description") or "", (stored or {}).get(x.id) or {}
        if not shows and x.hash and old.get("hash") == x.hash:
            shows = (old.get("alt") or "").partition(DESCRIBED)[2]
        if shows:
            x.alt = f"{x.alt} {DESCRIBED}{shows}".strip()
            said = "\n".join(dict.fromkeys(s for s in (said, shows) if s))
        x.embed_text = f"{path}\n\n{said}"
        out.append(x)
    return out


def describe(image: dict) -> str:
    return image.get("caption") or image.get("alt") or image["file"].rsplit(".", 1)[0]


def plan(doc: dict, found: list[dict], stored: dict[str, dict], force: bool = False) -> tuple[list, list, list[str]]:
    """(images to embed, images to write with the vector they have, ids to delete), given what the index holds of the
    document's images. Compared row by row, so whatever an interrupted run left is put right."""
    embed, keep, now = [], [], nodes(doc, found, stored)
    for x in now:
        old = stored.get(x.id)
        same = {k: getattr(x, k) == old.get(k) for k in type(x).model_fields if k in old} if old else {}
        # (without a caption the text around the picture may be what it is found by, and that is not stored)
        if force or not old or not (same["caption"] and same["alt"] and (x.caption or x.alt or same["hash"])):
            embed.append(x)
        elif not all(same.values()):
            keep.append(x)
    return embed, keep, sorted(stored.keys() - {x.id for x in now})


async def find(kb, text: str, n: int = 5, words_only: bool = False) -> list[dict]:
    """The ``n`` nearest pictures, each once, with "also": the other places among the hits that show it. By what is said
    about them and, where they were looked at (docmem.looks) and not ``words_only``, by what they show."""
    seen = None if words_only else looks.nearness(kb, text)
    hits = await kb.search(store.IMAGES, query_text=text, limit=8 * n, nodes=True) if seen is None else \
        await _by_words_and_looks(kb, text, 8 * n, *seen)
    out: dict[str, dict] = {}
    for h in hits:
        x = h.payload
        if x["source"] in out:
            out[x["source"]]["also"].append(x["path"])
        else:
            out[x["source"]] = {**x, "distance": round(h.score, 4), "also": []}
    return list(out.values())[:n]


async def _by_words_and_looks(kb, text: str, limit: int, seen: list[str], likeness: np.ndarray) -> list[Hit]:
    """The images nearest by both similarities together."""
    ids, by_words = kb.nearness(store.IMAGES, kb.embedder.embed([text])[0])
    by_looks = np.full(len(ids), np.nan)
    at = {id: i for i, id in enumerate(ids)}
    for id, value in zip(seen, likeness):
        if id in at:
            by_looks[at[id]] = value
    best = np.argsort(-_together(by_words, by_looks), kind="stable")[:limit]
    found = {x["id"]: x for x in await kb.get_nodes([ids[i] for i in best], ["DocImage"])}
    return [Hit(ids[i], 1 - float(by_words[i]), found[ids[i]]) for i in best if ids[i] in found]


def _together(by_words: np.ndarray, by_looks: np.ndarray) -> np.ndarray:
    """One score per image: the sum of both similarities, each counted in standard deviations from its mean, because the
    two models' numbers cannot be compared as they are. An image nobody looked at (nan) has its words only, stretched to
    the spread of the sums: otherwise it could not win against those that count twice."""
    def standard(values):
        return (values - values.mean()) / (values.std() or 1)

    looked = ~np.isnan(by_looks)
    if not looked.any():
        return by_words
    words = standard(by_words)
    both = words[looked] + standard(by_looks[looked])
    score = words * (both.std() or 1)
    score[looked] = both
    return score


def _whole(kb, image: dict) -> tuple[bytes, str]:
    """(the file the address names, status): for a picture in a document, the document. See ``read``."""
    address = image["source"].partition("#")[0]
    if store.BRIDGE_PICTURE.match(image["source"]):
        return bridge_pictures.read_file(address, image["hash"])
    if address.startswith("file://"):
        try:
            data = store.uri_path(address).read_bytes()
        except OSError:
            data = None
    else:
        data = sources.web_bytes(image["source"], lambda: kb.linked_bytes("DocImage", image["id"], by="id"), tries=2)
    if data is None:
        return b"", "missing"
    kind, _, want = image["hash"].partition(":")
    if want and hashlib.new(kind, data).hexdigest() != want:
        return b"", "changed"
    return data, "ok" if want else "unverified"


def _within(image: dict, data: bytes) -> bytes | None:
    """The picture in the file ``_whole`` gave."""
    address, _, part = image["source"].partition("#")
    if store.BRIDGE_PICTURE.match(image["source"]):
        return bridge_pictures.cut(data, part)
    if not part or not address.startswith("file://"):
        return data
    return readers.for_path(store.uri_path(address), readers.all_readers()).picture(data, part)


def unreachable(e: BaseException) -> bool:
    """Whether a server did not answer at all."""
    return isinstance(e, (URLError, TimeoutError, ConnectionError)) and not isinstance(e, HTTPError)


def read(kb, image: dict) -> tuple[bytes, str]:
    """(the picture file, status): "ok", "changed" (another picture is there now), "missing", or "unverified" for a
    web address whose hash the scan did not know."""
    data, status = _whole(kb, image)
    data = _within(image, data) if data else data
    return (data, status) if data is not None else (b"", "missing")


def read_all(kb, found: list[dict]):
    """``read`` for many pictures, as (image, file, status): a document with many of them is read and checked once. A
    picture that cannot be cut from its document has the error as its status."""
    document = lambda x: (x["source"].partition("#")[0], x["hash"])  # noqa: E731
    down = ""  # why the bridge cannot be reached; it is not asked again, since each try waits
    for _, some in itertools.groupby(sorted(found, key=document), document):
        whole = None
        for x in some:
            if whole is None and store.BRIDGE_PICTURE.match(x["source"]):
                try:
                    whole = (b"", down) if down else _whole(kb, x)
                except (Exception, sources.SourceUnavailable) as e:
                    whole = b"", f"{type(e).__name__}: {e}"
                    down = whole[1] if unreachable(e) else ""
            whole = whole or _whole(kb, x)
            data, status = whole
            try:
                data = _within(x, data) if data else data
            except Exception as e:  # one broken picture must not hide the others
                data, status = b"", f"{type(e).__name__}: {e}"
            yield (x, data, status) if data is not None else (x, b"", "missing")


# ---------------------------------------------------------------- the command


def _save(directory: Path, number: int, image: dict, data: bytes) -> Path:
    name = re.sub(r"[^\w.() -]+", "_", image["file"]).lstrip(".")[-120:]
    path = directory / f"{number:02d}-{name}"
    directory.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def _looked(done: dict) -> str:
    return f"Looked at {done['looked_at']} pictures; {done['unchanged']} places already known." + "".join(
        f" {count} {what}." for count, what in (
            (len(done["not_readable"]), "could not be read"), (done["on_the_web"], "places show a picture on the web, which is not looked at"),
            (done["forgotten"], "places gone")) if count)


def render(found: list[dict]) -> str:
    lines = []
    for i, x in enumerate(found, 1):
        about = ", ".join(filter(None, [
            x["mime"], f"{x['width']}×{x['height']}" if x["width"] else "", f"{x['size'] / 1000:.0f} kB" if x["size"] else "",
            x["author"][:60], x["licence"]]))
        lines += [f"{i}. {describe(x)}", f"   {x['path']}" + (f" (and {len(x['also'])} more places)" if x["also"] else ""),
                  f"   {x['source']}" + (f" ({about})" if about else "")]
        if "status" in x:
            lines.append(f"   [status: {x['status']}]" + (f" {x['saved']}" if x.get("saved") else ""))
    return "\n".join(lines) or "No images in this index. `docmem scan` reports those of Markdown, Word, PDF and Visio files, `docmem scan-wiki " \
        "--images` those of Wikipedia; index again to add them."


def main(argv=None) -> None:
    from .surf import add_db_argument

    ap = argparse.ArgumentParser(prog="docmem images", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_db_argument(ap)
    ap.add_argument("text", nargs="*", help="what the picture shows, in your own words")
    ap.add_argument("-n", type=int, default=5, help="how many pictures (default 5)")
    ap.add_argument("--save", type=Path, metavar="DIR", help="also save the picture files there (web images are downloaded)")
    ap.add_argument("--look", action="store_true", help="look at the new and changed pictures in local files, so that searches "
                    "find them by what they show (the first time downloads a model of about 1.5 GB)")
    ap.add_argument("--bridge", action="store_true", help="add the pictures of the SharePoint Word, PDF and Visio files and "
                    "published drawings already indexed; the text is not indexed again")
    ap.add_argument("--words-only", action="store_true", help="search by what is said about the pictures, even if they were looked at")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if not (a.text or a.look or a.bridge):
        ap.error("say what the picture shows, or --look or --bridge")
    store.configure(a.db)
    kb = store.kb_()
    if os.environ.get("DOCMEM_CACHE_DIR") or (a.db / "source-cache").is_dir():
        sources.enable_disk_cache(a.db)  # the PDFs of SharePoint's Word files are there
    if a.bridge:
        done = asyncio.run(bridge_pictures.collect(kb, lambda line: print(line, file=sys.stderr, flush=True)))
        for x in done["failed"]:
            print(f"docmem images: no pictures of {x['title']} ({x['why']})", file=sys.stderr)
        if not (a.text or a.look):
            print(json.dumps(done, ensure_ascii=False, indent=2) if a.json else
                  f"{done['pictures']} pictures in {done['documents']} documents; {done['already_known']} documents already "
                  f"known, {len(done['failed'])} failed.")
            return
    if a.look:
        done = asyncio.run(looks.look(kb, kb._nodes_where(types=["DocImage"]), lambda some: read_all(kb, some),
                                      lambda line: print(line, file=sys.stderr, flush=True)))
        why = Counter(x["why"] for x in done["not_readable"])
        for x in done["not_readable"]:
            if count := why.pop(x["why"], 0):
                print(f"docmem images: not looked at: {x['source']}{f' and {count - 1} more' if count > 1 else ''} ({x['why']})",
                      file=sys.stderr)
        if not a.text:
            print(json.dumps(done, ensure_ascii=False, indent=2) if a.json else _looked(done))
            return
    found = asyncio.run(find(kb, " ".join(a.text), a.n, a.words_only))
    refused = {}  # server -> why; it is not asked again, since each try may wait a minute
    for i, x in enumerate(found, 1) if a.save else ():
        host = urlsplit(x["source"]).netloc
        try:
            if host in refused:
                raise refused[host]
            data, x["status"] = read(kb, x)
        except (OSError, sources.SourceUnavailable) as e:  # a busy or unreachable server, or a file it will not give
            x["status"] = f"unavailable: {e}"
            if host and getattr(e, "code", None) in (None, 429, 503):
                refused[host] = e
            continue
        if data:
            x["saved"] = str(_save(a.save, i, x, data))
    print(json.dumps(found, ensure_ascii=False, indent=2) if a.json else render(found))


if __name__ == "__main__":
    main()
