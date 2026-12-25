"""What the pictures of an index look like (`docmem images --look`), so that a search also finds a picture its caption
does not describe.

SigLIP 2 (Google, Apache 2.0) gives a picture and a sentence vectors that can be compared. It runs locally through
fastembed. ``look`` downloads it, about 1.5 GB, and nothing else does. The ``looks_siglip2`` table holds one vector per
row of the ``images`` table and the hash of the file it was made from, never the picture.

Only pictures in local files and behind the local bridge are looked at: one on the web would have to be downloaded first.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator
from functools import lru_cache
import io
import os
import sys

import numpy as np
import pyarrow as pa

from . import store

MODEL, DIMS = "google/siglip2-base-patch16-224", 768
TABLE = "looks_siglip2"  # another model needs another table: its vectors cannot be compared with these
_SCHEMA = pa.schema([("id", pa.string()), ("hash", pa.string()), ("vector", pa.list_(pa.float32(), DIMS))])
_AT_ONCE = 64  # pictures looked at between two writes: what an interrupted run loses
_BATCH = 8  # pictures the model runs at a time
_SIDE = 640  # pixels: the model sees 224, so a larger picture only takes memory


@lru_cache(maxsize=2)
def _model(kind: str, download: bool = False):
    """The model's half for a "picture" or a "text". Raises ValueError when it is not on this machine."""
    import fastembed
    from huggingface_hub import constants
    from loguru import logger

    half = fastembed.ImageEmbedding if kind == "picture" else fastembed.TextEmbedding
    cache = os.environ.get("FASTEMBED_CACHE_PATH") or constants.HF_HUB_CACHE
    logger.disable("fastembed")  # it reports a model that is not there as an error; the callers say what it means
    try:
        return half(MODEL, cache_dir=cache, local_files_only=True)
    except ValueError:
        if not download:
            raise
    finally:
        logger.enable("fastembed")
    return half(MODEL, cache_dir=cache)


def of_text(text: str) -> np.ndarray:
    return np.asarray(next(iter(_model("text").embed([text]))), dtype=np.float32)


def of_pictures(pictures: list) -> list[np.ndarray]:
    return [np.asarray(v, dtype=np.float32) for v in _model("picture").embed(pictures, batch_size=_BATCH)]


def opened(data: bytes, mime: str = ""):
    """The picture file as a small RGB image, on white where it is transparent. Raises an exception of its reader."""
    from PIL import Image, ImageOps

    if mime == "image/svg+xml":
        import pymupdf

        with pymupdf.open(stream=data, filetype="svg") as drawing:
            page = drawing[0]
            zoom = _SIDE / max(1, *page.rect.br)
            data = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom)).tobytes("png")
    with Image.open(io.BytesIO(data)) as image:
        image.draft("RGB", (_SIDE, _SIDE))  # a large JPEG is decoded small
        image = ImageOps.exif_transpose(image)
        if image.has_transparency_data:
            image = image.convert("RGBA")
            image = Image.alpha_composite(Image.new("RGBA", image.size, "white"), image)
        image = image.convert("RGB")
        image.thumbnail((_SIDE, _SIDE))
        return image


async def look(kb, rows: Iterable[dict], read: Callable[[list[dict]], Iterator[tuple[dict, bytes, str]]],
         log: Callable[[str], None] = lambda _: None) -> dict:
    """Bring the table up to date with ``rows``, the index's images: look at those that are new or whose file changed,
    forget those that are gone. ``read`` gives (image, its file, status) for the local images it is given."""
    rows = list(rows)
    local = [x for x in rows if x["source"].startswith("file://") or store.BRIDGE_PICTURE.match(x["source"])]
    table = kb._vectors(TABLE)
    have = {r["id"]: r["hash"] for r in kb._rows(table, columns=["id", "hash"])} if table is not None else {}
    done = {"looked_at": 0, "unchanged": 0, "on_the_web": len(rows) - len(local), "not_readable": [], "forgotten": 0}

    todo: dict[tuple[str, str], list[dict]] = defaultdict(list)  # a picture shown in several places is looked at once
    for x in local:
        if have.get(x["id"]) == x["hash"]:
            done["unchanged"] += 1
        else:
            todo[x["source"], x["hash"]].append(x)
    if todo:
        for kind in ("picture", "text"):  # both now: a search only uses what is there
            _model(kind, download=True)
        if table is None:
            with kb.writing():
                table = kb._table(TABLE, _SCHEMA)

    held: list[tuple[list[dict], object]] = []

    def write() -> None:
        vectors = of_pictures([picture for _, picture in held])
        new = [{"id": x["id"], "hash": x["hash"], "vector": v} for (places, _), v in zip(held, vectors) for x in places]
        with kb.writing():
            kb._merge(table, "id", pa.Table.from_pylist(new, schema=_SCHEMA))
        done["looked_at"] += len(held)
        held.clear()
        log(f"docmem images: looked at {done['looked_at']} of {len(todo)} pictures")

    for x, data, status in read([places[0] for places in todo.values()]):
        try:
            picture = opened(data, x["mime"]) if data else None
        except Exception as e:  # any file may lie behind an address, and its reader may fail in any way
            picture, status = None, f"{type(e).__name__}: {e}"
        if picture is None:
            done["not_readable"].append({"source": x["source"], "why": status})
            continue
        held.append((todo[x["source"], x["hash"]], picture))
        if len(held) == _AT_ONCE:
            write()
    if held:
        write()

    if gone := have.keys() - {x["id"] for x in local}:
        await kb.delete_data_points(TABLE, sorted(gone))
        done["forgotten"] = len(gone)
    return done


def nearness(kb, text: str) -> tuple[list[str], np.ndarray] | None:
    """(ids of images, how well each looks like ``text``), or None when nothing was looked at or the model is not on
    this machine."""
    if kb._vectors(TABLE) is None:
        return None
    try:
        query = of_text(text)
    except ValueError:
        print("docmem images: this index knows what its pictures look like, but the model for that is not on this machine: "
              "searching by words only. `docmem images --look` downloads it.", file=sys.stderr)
        return None
    return kb.nearness(TABLE, query)
