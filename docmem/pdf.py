"""PDF files for ``docmem.readers``: the text as markdown, and the pictures (docmem.images), read with PyMuPDF.

A picture is an image the file holds, or the figure a caption ("Figure 3. ...") belongs to. Most technical figures are
drawn with lines and text, or are part of a scanned page, so a figure is an area of its page unless one stored image
makes it up. Its address is the file's with ``#page=3&image=17`` (the image's number in the file) or
``#page=3&rect=72,90,300,410`` (points, from the page's top left corner).
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path
import re

from .captions import CAPTION_WORD, is_caption, is_table_caption, words

MAX_PIXELS = 3000  # the longer side of a figure cut from its page
DPI = 200
SMALL = 32  # pixels: icons, rules and bullets are smaller
WHOLE_PAGE = 0.85  # an image over more of the page than this is a scan or a background
OFTEN = 3  # an image on more pages than this, without a caption, is a logo
_CONTENTS_LINE = re.compile(r"(?:\.\s?){4,}\s*[\divx-]*\s*$")  # "Figure 3. Valves ....... 12"


def markdown(raw: bytes, path: Path) -> str:
    """Page text from PyMuPDF. A short line set in a clearly larger font than the page's body text is a
    heading (larger font = higher level); each page without a heading on top starts with ``## Page N``."""
    doc = _open(raw)
    return _text([_blocks(page) for page in doc])[0]


def pictures(raw: bytes, path: Path) -> tuple[str, list[dict]]:
    """(the text ``markdown`` gives, the picture records), each with its "offset" in the text, its "part", and where the
    file holds it as an image file of its own (a JPEG), its "at": (offset, length) in ``raw``."""
    doc = _open(raw)
    pages = [_blocks(page) for page in doc]
    text, places = _text(pages)
    out = []
    for page, blocks in zip(doc, pages):
        for x in _of_page(*_upright(page, blocks)):
            out.append({**x, "offset": places.get((page.number, x.pop("block")), places.get((page.number, None), 0))})
    uses = Counter(x["xref"] for x in out if x["xref"])
    kept = []
    for x in out:
        xref = x.pop("xref")
        if xref and uses[xref] > OFTEN and not x["caption"]:
            continue
        if xref:
            x |= _stored(doc, xref, raw)
        kept.append({**x, "file": f"{path.stem} p{x['page']}.{x.pop('ext', 'png')}"})
        kept[-1].pop("page")
    return text, kept


def picture(raw: bytes, part: str) -> bytes | None:
    """The picture file of a record's "part": the stored image, or the area of the page as a PNG."""
    import pymupdf

    about = dict(x.split("=", 1) for x in part.split("&"))
    doc = _open(raw)
    if "image" in about:
        return (doc.extract_image(int(about["image"])) or {}).get("image")
    page, area = _upright(doc[int(about["page"]) - 1])[0], pymupdf.Rect(*map(float, about["rect"].split(",")))
    return page.get_pixmap(clip=area, dpi=int(min(DPI, MAX_PIXELS * 72 / max(area.width, area.height, 1)))).tobytes("png")


def _open(raw: bytes):
    import pymupdf

    return pymupdf.open(stream=raw, filetype="pdf")


# ---------------------------------------------------------------- text


def _blocks(page) -> list[tuple[int, tuple, list[tuple[float, str, tuple]]]]:
    """(number, box, [(font size, text, box) of a line]) of the page's text blocks."""
    import pymupdf

    # An image within a paragraph makes it two blocks. Reading the blocks with their images would copy every image out,
    # seconds for a scanned page; so read the lines without, and which block a line is in from the words.
    lines = _lines(page.get_text("dict", flags=pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES))
    if lines and page.get_image_info():
        words_ = page.get_text("words", flags=pymupdf.TEXTFLAGS_DICT)
        at = list(dict.fromkeys((w[5], w[6]) for w in words_ if w[4].strip()))
        if len(at) == len(lines):
            lines = [(block, *line[1:]) for (block, _), line in zip(at, lines)]
        else:
            lines = _lines(page.get_text("dict"))
    out = {}
    for block, *line in lines:
        out.setdefault(block, []).append(tuple(line))
    return [(n, (min(x[2][0] for x in b), min(x[2][1] for x in b), max(x[2][2] for x in b), max(x[2][3] for x in b)), b)
            for n, b in enumerate(out.values())]


def _lines(found: dict) -> list[tuple]:
    return [(n, round(max(s.get("size", 0) for s in ln["spans"]), 1), text, ln["bbox"])
            for n, block in enumerate(found["blocks"]) for ln in block.get("lines", [])
            if (text := "".join(s.get("text", "") for s in ln["spans"]).strip())]


def _text(pages: list) -> tuple[str, dict]:
    """(markdown, {(page, block number) or (page, None) for its start: offset in bytes})."""
    sizes = [size for blocks in pages for _, _, lines in blocks for size, text, _ in lines for _ in text]
    if not sizes:
        return "", {}
    body = sorted(sizes)[len(sizes) // 2]
    head_sizes = sorted({size for blocks in pages for _, _, lines in blocks for size, text, _ in lines
                         if size >= body * 1.25 and len(text.split()) <= 14}, reverse=True)
    level = {s: min(i + 1, 5) for i, s in enumerate(head_sizes)}
    out, places, at = [], {}, 0

    def put(text: str, *place):
        nonlocal at
        places.setdefault(place, at)
        places.setdefault((place[0], None), at)
        out.append(text)
        at += len(text.encode("utf-8", "replace")) + 2

    for n, blocks in enumerate(pages):
        if not blocks or blocks[0][2][0][0] not in level:
            put(f"## Page {n + 1}", n, None)
        for number, _, lines in blocks:
            para = []
            for size, text, _ in lines:
                if size in level:
                    if para:
                        put(" ".join(para), n, number)
                        para = []
                    put("#" * level[size] + " " + text, n, number)
                else:
                    para.append(text)
            if para:
                put(" ".join(para), n, number)
    return "\n\n".join(out) + "\n", places


# ---------------------------------------------------------------- pictures


def _upright(page, blocks: list = ()) -> tuple:
    """The page and its blocks with one set of coordinates, those a reader sees, also where the file turns the page."""
    if not page.rotation:
        return page, blocks
    page.remove_rotation()
    return page, _blocks(page) if blocks else blocks


def _of_page(page, blocks: list) -> list[dict]:
    import pymupdf

    Rect, whole = pymupdf.Rect, page.rect
    captions, tables = _captions(blocks), [Rect(b[1]) for b in blocks if is_table_caption(b[2][0][1])]
    images = [(Rect(i["bbox"]) & whole, i["width"], i["height"]) for i in page.get_image_info()]
    scanned = any(_share(r, whole) > WHOLE_PAGE for r, _, _ in images)
    images = [r for r, w, h in images if min(w, h) >= SMALL and not r.is_empty and _share(r, whole) <= WHOLE_PAGE]
    if not images and not captions:
        return []
    xrefs = {}
    if images:  # finding the images' numbers takes decoding them, so not for a page that is only a scan
        # a transparent image is cut from the page, where it is what a reader sees, not taken without its mask
        masked = {i[0] for i in page.get_images() if i[1]}
        for i in page.get_image_info(xrefs=True):
            xrefs[tuple(Rect(i["bbox"]) & whole)] = 0 if i["xref"] in masked else i["xref"]
    drawings = [r for r in map(Rect, page.cluster_drawings()) if min(r.width, r.height) > 20
                and _share(r, whole) <= WHOLE_PAGE + 0.1] if captions else []
    prose = [Rect(b[1]) for b in blocks if sum(len(t.split()) for _, t, _ in b[2]) >= 15 or b[2][0][1][:1] == "•"]
    out, taken = [], []
    for number, box, text in captions:
        area = _figure(box, [c[1] for c in captions if c[1] != box] + tables, images, drawings, prose, blocks, whole, scanned)
        if area is None:
            continue
        inside = [r for r in images if (r & area).get_area() > 0.5 * r.get_area()]
        alone = len(inside) == 1 and not any(r.intersects(area) for r in drawings if not inside[0].contains(r)) \
            and inside[0].get_area() > 0.5 * area.get_area()
        taken += inside
        out.append(_record(page, inside[0] if alone else area, xrefs if alone else {}, number, text))
    for r, pieces in _joined([r for r in images if r not in taken]):
        near = sorted((max(b[1][1] - r.y1, r.y0 - b[1][3], 0), b[0]) for b in blocks
                      if b[1][0] < r.x1 and b[1][2] > r.x0)[:2]
        above = [b[0] for b in blocks if b[1][1] <= r.y0 and b[1][0] < r.x1 and b[1][2] > r.x0]
        x = _record(page, r, xrefs if pieces == 1 else {}, above[-1] if above else None, "")
        x["nearby"] = words(" ".join(t for n in sorted(n for _, n in near) for _, t, _ in blocks[n][2]))
        out.append(x)
    return out


def _share(r, whole) -> float:
    return (r & whole).get_area() / max(whole.get_area(), 1)


def _within_sentence(before: list, text: str) -> bool:
    """Whether a line starting with "Figure 3." goes on a paragraph ("... as shown in / figure 3. The tools ...")."""
    return bool(before) and (text[0].islower() or sum(len(t.split()) for _, t, _ in before) >= 15
                             and before[-1][1][-1] not in ".:!?)")


def _captions(blocks: list) -> list[tuple]:
    """(block number, box, text) of every caption. One may start on any line of a block."""
    import pymupdf

    out = []
    for number, _, lines in blocks:
        starts = [i for i, (_, text, _) in enumerate(lines) if CAPTION_WORD.match(text)
                  and is_caption(" ".join(t for _, t, _ in lines[i:i + 3])) and not _within_sentence(lines[:i], text)]
        for i, end in zip(starts, [*starts[1:], len(lines)]):
            text = words(" ".join(t for _, t, _ in lines[i:end]))
            if not _CONTENTS_LINE.search(text) and not _CONTENTS_LINE.search(lines[i][1]):
                box = pymupdf.Rect(lines[i][2])
                for _, _, more in lines[i + 1:end]:
                    box |= pymupdf.Rect(more)
                out.append((number, box, text))
    return out


def _figure(box, others: list, images: list, drawings: list, prose: list, blocks: list, whole, scanned: bool):
    """The area of the page that the caption in ``box`` belongs to: above it, else below it; None when nothing is
    there. It ends at running text and at the next caption."""
    import pymupdf

    graphics = images + drawings
    # running text ends a figure, unless a drawing encloses it: then it is one of the drawing's labels
    ends = others + [p for p in prose if not p.intersects(box) and not any(g.contains(p) for g in graphics)]
    for above in (True, False):
        left, right = whole.x0, whole.x1
        meets = [r for r in ends if r.x0 < box.x1 and r.x1 > box.x0]
        if above:
            band = pymupdf.Rect(left, max([r.y1 for r in meets if r.y1 <= box.y0 + 2], default=whole.y0), right, box.y0)
        else:
            band = pymupdf.Rect(left, box.y1, right, min([r.y0 for r in meets if r.y0 >= box.y1 - 2], default=whole.y1))
        for r in others:  # figures side by side, each with its own caption
            if r.y1 > band.y0 and r.y0 < band.y1 + 40:
                if r.x0 >= box.x1:
                    band.x1 = min(band.x1, (box.x1 + r.x0) / 2)
                elif r.x1 <= box.x0:
                    band.x0 = max(band.x0, (box.x0 + r.x1) / 2)
        if band.is_empty or band.height < 30:
            continue
        rest = [r & band for r in graphics if not (r & band).is_empty and min((r & band).width, (r & band).height) > 15
                and (r & band).width > 0.2 * r.width]  # less is the edge of the neighbour's
        rest.sort(key=lambda r: box.y0 - r.y1 if above else r.y0 - box.y1)
        first = next((r for r in rest if r.x0 < box.x1 and r.x1 > box.x0), None)
        if first is not None and (box.y0 - first.y1 if above else first.y0 - box.y1) <= 80:
            area, rest = pymupdf.Rect(first), [r for r in rest if r is not first]
            while more := [r for r in rest if r.y0 < area.y1 + 30 and r.y1 > area.y0 - 30]:
                for r in more:
                    area |= r
                rest = [r for r in rest if r not in more]
            for number, b, lines in blocks:  # labels beside the drawing
                b = pymupdf.Rect(b)
                if band.contains(b) and b not in prose and b.intersects(area + (-12, -12, 12, 12)):
                    area |= b
            if min(area.width, area.height) >= 30:
                return area
        elif scanned and above and band.height >= 60:  # the page is one image: nothing says where the figure ends
            return band
    return None


def _joined(images: list) -> list[tuple]:
    """[(area, number of images)]: images that touch are pieces of one."""
    if len(images) > 200:  # a page cut into strips
        area = images[0] + (0, 0, 0, 0)
        for r in images:
            area |= r
        return [(area, len(images))]
    out = []
    for r in images:
        r, n = r + (0, 0, 0, 0), 1
        while hit := next((x for x in out if x[0].intersects(r + (-1, -1, 1, 1))), None):
            out.remove(hit)
            r, n = r | hit[0], n + hit[1]
        out.append((r, n))
    return out


def _record(page, area, xrefs: dict, block: int | None, caption: str) -> dict:
    xref = xrefs.get(tuple(area), 0)
    where = f"image={xref}" if xref else "rect=" + ",".join(f"{v:.0f}" for v in area)
    scale = min(DPI / 72, MAX_PIXELS / max(area.width, area.height, 1))
    return {"part": f"page={page.number + 1}&{where}", "page": page.number + 1, "xref": xref, "block": block,
            "caption": caption, "mime": "image/png", "width": round(area.width * scale), "height": round(area.height * scale)}


def _stored(doc, xref: int, raw: bytes) -> dict:
    """What the file says about an image it holds. Only a JPEG is an image file inside the PDF; others are pixels, which
    ``picture`` turns into a PNG."""
    found = {n: doc.xref_get_key(xref, n)[1] for n in ("Width", "Height", "Filter")}
    out = {k: int(found[n]) for k, n in (("width", "Width"), ("height", "Height")) if found[n].isdigit()}
    if found["Filter"].strip("[] ") in ("/DCTDecode", "/JPXDecode"):
        data = doc.xref_stream_raw(xref)
        jpeg = "DCT" in found["Filter"]
        out |= {"mime": "image/jpeg" if jpeg else "image/jp2", "ext": "jpg" if jpeg else "jp2", "size": len(data)}
        if (at := raw.find(data)) >= 0:  # not in an encrypted file
            out["at"] = (at, len(data))
    return out


def sample() -> tuple[str, bytes]:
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
    page.draw_circle((150, 200), 60)
    page.insert_text((72, 290), "Figure 1. The seal, seen from the shaft.", fontsize=10)
    return "datasheet.pdf", doc.tobytes(deflate=False, garbage=0, no_new_id=True)
