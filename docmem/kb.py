"""docmem's knowledge store: graph nodes, graph edges and vector collections, as Lance tables that
nanolance writes in one directory. It replaces cognee and its Ladybug graph for docmem.

The store keeps the parts of cognee's model docmem relies on, and nothing else:

- ``DataPoint``: a node type. Its id derives from the fields listed in ``metadata["identity_fields"]``;
  a field holding another DataPoint (or a list of them) is an edge named after the field; each field in
  ``metadata["index_fields"]`` is embedded into the collection ``<Type>_<field>``; a field declared
  ``Field(exclude=True)`` is embedded but never stored.
- A type that names a table in ``metadata["table"]`` (passages, units) has all its rows there instead of in the
  graph and vector tables: a column per field, the vector of its one index field, and ``content``, a Lance blob.v2
  link to what ``link()`` names in the source (address, position, size). The link is stored, never the content.
- The graph and vector reads docmem makes, with cognee's result shapes: nodes as flat dicts or
  ``(id, properties)`` pairs, edges as ``(source, target, relationship, properties)``, search hits with
  ``id``, ``score`` (cosine distance) and ``payload``.
- ``edges()`` in place of Cypher: the one- and two-hop patterns docmem matches.

Single user, local directory. Writes hold a file lock in the directory, so two docmem processes on one
``--db`` take turns; reads take no lock.

A write is several table commits, and a process can stop between any two. So texts are embedded before
anything is written, and the node rows go last: a DocFile's row holds the file's hash, and a hash that is
stored means "everything of this document is stored" (``index`` blanks it before it changes a document).
Rows of one table are replaced in one commit, so a search that runs meanwhile sees the old rows or the new ones.
Deletions keep to the end what a rerun finds the rest by. An interrupted write is simply done again.
"""

import argparse
import datetime
import inspect
import json
import os
import uuid
from collections.abc import Callable, Iterable, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, ClassVar

import numpy as np
import pyarrow as pa
from filelock import FileLock
from pydantic import BaseModel, ConfigDict

NODES, EDGES = "graph_nodes", "graph_edges"
MAP_TABLES = "map_"  # the names of the system map's tables start so (mapstore): no nodes, edges or vectors of them
_IN_CHUNK = 500  # ids per IN (...) filter
_EMBED_BATCH = 256
_NODE_SCHEMA = pa.schema(
    [("id", pa.string()), ("type", pa.string()), ("name", pa.string()), ("props", pa.string())]
)
_EDGE_SCHEMA = pa.schema(
    [
        ("ekey", pa.string()),
        ("src", pa.string()),
        ("rel", pa.string()),
        ("dst", pa.string()),
        ("props", pa.string()),
    ]
)

# columns that lookups filter on, kept in scalar indexes: without one every lookup reads the whole table
_INDEXED = {NODES: ("id", "name"), EDGES: ("src", "dst")}
_INDEX_FROM = 5000  # a smaller table is read whole about as fast
_REINDEX_ROWS = 5000  # bring the indexes up to date after this many new rows (or a tenth of the table)

_VECTORS_IN_MEMORY = 256_000_000  # bytes: a larger collection is searched on disk, by nanolance

_LOCAL_BATCH = 32  # texts the local model runs at a time


def _default_embed_batch_size() -> int:
    raw = os.environ.get("DOCMEM_EMBED_BATCH_SIZE")
    if not raw:
        return _EMBED_BATCH
    value = int(raw)
    if value <= 0:
        raise ValueError(f"DOCMEM_EMBED_BATCH_SIZE must be positive, got {value}")
    return value


class DataPoint(BaseModel):
    """A graph node type; see the module docstring for what its fields and ``metadata`` mean."""

    model_config = ConfigDict(arbitrary_types_allowed=True)
    tables: ClassVar[dict[str, "TypeTable"]] = {}  # type name -> its table, for the types that have one
    id: str = ""
    metadata: dict = {}

    @classmethod
    def __pydantic_init_subclass__(cls, **kwargs: Any) -> None:
        super().__pydantic_init_subclass__(**kwargs)
        if name := (cls.model_fields["metadata"].default or {}).get("table"):
            DataPoint.tables[cls.__name__] = TypeTable(cls, name)

    def link(self) -> tuple[str, int | None, int | None] | None:
        """(uri, position, size) of the bytes this node stands for, without position and size for a whole file.
        None when no plain address leads to them. Stored for a type with its own table."""
        return None

    def model_post_init(self, _context: Any) -> None:
        if not self.id:
            fields = self.metadata.get("identity_fields") or []
            if fields:
                identity = "\0".join(str(getattr(self, f)) for f in fields)
                self.id = str(uuid.uuid5(uuid.NAMESPACE_OID, f"{type(self).__name__}\0{identity}"))
            else:
                self.id = str(uuid.uuid4())

    @property
    def type(self) -> str:
        return type(self).__name__


_ARROW = {str: pa.string(), int: pa.int64(), float: pa.float64(), bool: pa.bool_()}


class TypeTable:
    """The table of one DataPoint type: ``id``, a column per plain field, ``vector`` and ``content``."""

    def __init__(self, model: type[DataPoint], name: str):
        self.type, self.name = model.__name__, name
        self.fields = pa.schema([("id", pa.string()), *(
            (n, _ARROW[f.annotation]) for n, f in model.model_fields.items()
            if n != "id" and not f.exclude and f.annotation in _ARROW)])

    def data(self, points: list[DataPoint], vectors: list[np.ndarray | None], dims: int) -> pa.Table:
        """Rows ready to append. A point without a vector gets a null one, which no search returns."""
        from nanolance import lance

        zero = np.zeros(dims, dtype=np.float32)
        matrix = np.stack([zero if v is None else v for v in vectors]).astype(np.float32, copy=False)
        if matrix.shape[1] != dims:
            raise ValueError(f"{self.name}: vectors have {matrix.shape[1]} dims, the index has {dims}")
        nulls = pa.array([v is None for v in vectors])
        column = pa.FixedSizeListArray.from_arrays(pa.array(matrix.reshape(-1)), dims, mask=nulls)
        links = [None if at is None else lance.Blob.from_uri(*at) for at in (p.link() for p in points)]
        return pa.Table.from_arrays(
            [*(pa.array([getattr(p, f.name) for p in points], f.type) for f in self.fields), column,
             lance.blob_array(links)],
            schema=pa.schema([*self.fields, pa.field("vector", column.type), lance.blob_field("content")]))


@dataclass(frozen=True)
class EdgeIdentity:
    source_id: str
    target_id: str
    relationship_name: str


@dataclass
class Hit:
    """A vector search or retrieve result, shaped like cognee's ScoredResult."""

    id: str
    score: float
    payload: dict | None = None


class Embedder:
    """``fastembed:<model>`` runs locally; ``openai:<model>`` calls the OpenAI-compatible server at
    ``api_base``. As cognee did: an empty text gets a zero vector, and a text longer than the local model
    takes at once is embedded as two halves overlapping by a third (split again while still too long),
    their vectors averaged, instead of being cut off by the tokenizer."""

    def __init__(
        self,
        spec: str,
        dims: int,
        api_base: str | None = None,
        api_key: str | None = None,
        batch_size: int | None = None,
    ):
        self.spec, self.dims = spec, dims
        self.batch_size = _default_embed_batch_size() if batch_size is None else int(batch_size)
        if self.batch_size <= 0:
            raise ValueError(f"batch_size must be positive, got {self.batch_size}")
        self._kind, _, self.model = spec.partition(":")
        if self._kind not in ("fastembed", "openai"):
            raise SystemExit(
                f"docmem: unknown embedding model {spec!r}: use fastembed:<model> or openai:<model>"
            )
        self._api_base = api_base
        self._api_key = api_key
        self._fast = None
        self._client = None

    def _ensure_backend(self) -> None:
        if self._fast is not None or self._client is not None:
            return
        if self._kind == "fastembed":
            from fastembed import TextEmbedding
            from huggingface_hub import constants

            cache = os.environ.get("FASTEMBED_CACHE_PATH") or constants.HF_HUB_CACHE
            self._fast = TextEmbedding(model_name=self.model, cache_dir=cache)
        elif self._kind == "openai":
            if not self._api_base:
                raise SystemExit(
                    "docmem: an openai: embedding model needs --api-base (or DOCMEM_API_BASE)"
                )
            from .llm import openai_client

            self._client = openai_client(self._api_base, self._api_key, role="embedding")

    def embed(self, texts: Sequence[str], *, batch_size: int | None = None) -> list[np.ndarray]:
        items = list(texts)
        size = (
            getattr(self, "batch_size", _EMBED_BATCH)
            if batch_size is None
            else int(batch_size)
        )
        if size <= 0:
            raise ValueError(f"batch_size must be positive, got {size}")
        out: list[np.ndarray | None] = [None] * len(items)
        todo = [i for i, t in enumerate(items) if t and t.strip()]
        for i in set(range(len(items))) - set(todo):
            out[i] = np.zeros(self.dims, dtype=np.float32)
        for start in range(0, len(todo), size):
            idx = todo[start : start + size]
            for i, v in zip(idx, self._embed_batch([items[i] for i in idx])):
                out[i] = v
        for v in out:
            if v.shape != (self.dims,):
                raise SystemExit(
                    f"docmem: {self.spec} returned {v.shape[0]} dims, the index has {self.dims}"
                )
        return out

    def _embed_batch(self, batch: list[str]) -> list[np.ndarray]:
        self._ensure_backend()
        if self._fast is None:
            rows = self._client.embeddings.create(model=self.model, input=batch).data
            return [
                np.asarray(r.embedding, dtype=np.float32)
                for r in sorted(rows, key=lambda r: r.index)
            ]
        long = self._overflows(batch)
        out = [None] * len(batch)
        # the model pads each batch to its longest text: texts of like length in small batches give the
        # same vectors in under half the time
        short = sorted((i for i in range(len(batch)) if not long[i]), key=lambda i: len(batch[i]))
        if short:
            vecs = self._fast.embed([batch[i] for i in short], batch_size=min(len(short), _LOCAL_BATCH))
            for i, v in zip(short, vecs):
                out[i] = np.asarray(v, dtype=np.float32)
        for i in range(len(batch)):
            if long[i]:
                out[i] = self._embed_in_parts(batch[i])
        return out

    def _overflows(self, texts: list[str]) -> list[bool]:
        """Whether the model's tokenizer would cut each text (its own verdict, not an estimate)."""
        return [bool(e.overflowing) for e in self._fast.model.tokenizer.encode_batch(texts)]

    def _embed_in_parts(self, text: str) -> np.ndarray:
        third = len(text) // 3
        if third == 0:
            raise SystemExit(
                "docmem: a text too short to split is still too long for the embedding model"
            )
        parts = [text[: third * 2], text[third:]]
        vecs = [
            self._embed_in_parts(p)
            if long
            else np.asarray(next(iter(self._fast.embed([p]))), dtype=np.float32)
            for p, long in zip(parts, self._overflows(parts))
        ]
        return (vecs[0] + vecs[1]) / 2


def embed_batch(
    texts: Sequence[str],
    embedder: Any | Callable[[list[str]], Sequence[Sequence[float] | np.ndarray]],
    *,
    batch_size: int | None = None,
    dims: int | None = None,
) -> list[np.ndarray]:
    """Embed ``texts`` in batches using either a docmem ``Embedder`` (local ``fastembed:*`` or
    external ``openai:*`` such as ``openai:gemma-embeddings``) or any callable
    ``(batch: list[str]) -> Sequence[vector]``."""
    items = list(texts)
    if not items:
        return []
    if hasattr(embedder, "embed") and callable(embedder.embed):
        sig = inspect.signature(embedder.embed)
        if batch_size is not None and "batch_size" in sig.parameters:
            vecs = embedder.embed(items, batch_size=batch_size)
        else:
            vecs = embedder.embed(items)
        return [np.asarray(v, dtype=np.float32) for v in vecs]
    if not callable(embedder):
        raise TypeError("embedder must be an Embedder instance or a callable(list[str])")

    size = _default_embed_batch_size() if batch_size is None else int(batch_size)
    if size <= 0:
        raise ValueError(f"batch_size must be positive, got {size}")
    out: list[np.ndarray | None] = [None] * len(items)
    todo = [i for i, t in enumerate(items) if t and t.strip()]
    inferred_dims = dims
    for start in range(0, len(todo), size):
        idx = todo[start : start + size]
        batch_vecs = [np.asarray(v, dtype=np.float32) for v in embedder([items[i] for i in idx])]
        if len(batch_vecs) != len(idx):
            raise ValueError(
                f"embedder returned {len(batch_vecs)} vectors for a batch of {len(idx)} texts"
            )
        for i, v in zip(idx, batch_vecs):
            if inferred_dims is None:
                inferred_dims = int(v.shape[0])
            elif v.shape != (inferred_dims,):
                raise ValueError(
                    f"embedder returned {v.shape[0]} dims, expected {inferred_dims}"
                )
            out[i] = v
    if any(v is None for v in out):
        if inferred_dims is None:
            raise ValueError("cannot produce zero vectors for all-empty texts without dims")
        for i, v in enumerate(out):
            if v is None:
                out[i] = np.zeros(inferred_dims, dtype=np.float32)
    return out  # type: ignore[return-value]


def _quote(values: Iterable[str]) -> str:
    return ", ".join("'" + str(v).replace("'", "''") + "'" for v in values)


def _chunks(values: list) -> Iterable[list]:
    for start in range(0, len(values), _IN_CHUNK):
        yield values[start : start + _IN_CHUNK]


def _nested(dp: DataPoint) -> dict[str, list[DataPoint]]:
    """The DataPoint-valued fields of ``dp``: field name -> the DataPoints in it."""
    out = {}
    for name in type(dp).model_fields:
        value = getattr(dp, name)
        items = value if isinstance(value, list) else [value]
        found = [v for v in items if isinstance(v, DataPoint)]
        if found:
            out[name] = found
    return out


def _of_length_1(vectors: np.ndarray) -> np.ndarray:
    lengths = np.linalg.norm(vectors, axis=-1, keepdims=True)
    return vectors / np.where(lengths > 0, lengths, 1)


def _walk(dp: DataPoint, nodes: dict, edges: list) -> None:
    if dp.id in nodes:
        return
    nodes[dp.id] = dp
    for rel, children in _nested(dp).items():
        for child in children:
            edges.append((dp.id, child.id, rel, {}))
            _walk(child, nodes, edges)


def _node_row(dp: DataPoint) -> dict:
    nested = set(_nested(dp))
    props = dp.model_dump(exclude=nested | {"id", "metadata"})
    return {
        "id": dp.id,
        "type": dp.type,
        "name": str(getattr(dp, "name", "") or ""),
        "props": json.dumps(props, default=str),
    }


def _flat(row: dict) -> dict:
    return {
        **json.loads(row["props"] or "{}"),
        "id": row["id"],
        "name": row["name"],
        "type": row["type"],
    }


def _pairs(nodes: list[dict]) -> list[tuple[str, dict]]:
    return [(n.pop("id"), n) for n in nodes]


def _edge_key(src: str, rel: str, dst: str) -> str:
    return f"{src}|{rel}|{dst}"


def _edge_row(src, dst, rel: str, props: dict | None) -> dict:
    return {
        "ekey": _edge_key(str(src), rel, str(dst)),
        "src": str(src),
        "rel": rel,
        "dst": str(dst),
        "props": json.dumps(props or {}, default=str),
    }


@dataclass
class Batch:
    """Rows ready to commit (``KB.prepare`` makes it, ``KB.commit`` writes it)."""

    nodes: list[dict]
    edges: list[dict]
    vectors: dict[str, tuple[list[str], list[np.ndarray]]]  # collection -> (ids, vectors)
    rows: dict[str, list[DataPoint]]  # type with its own table -> its points


class KB:
    """One ``--db`` directory: the graph tables, the vector collections and the embedder."""

    def __init__(self, root: Path, embedder: Embedder):
        import nanolance.lancedb as ldb

        self.root = Path(root)
        (self.root / "store").mkdir(parents=True, exist_ok=True)
        self.embedder = embedder
        self._db = ldb.connect(str(self.root / "store"))
        self._lock = FileLock(str(self.root / "store" / ".write.lock"))
        self._nodes = self._table(NODES, _NODE_SCHEMA)
        self._edges = self._table(EDGES, _EDGE_SCHEMA)
        self._unindexed = 0  # rows written since the scalar indexes were last brought up to date
        self._in_memory: dict[str, tuple[int, list[str], np.ndarray]] = {}  # collection -> version, ids, unit vectors

    # ---------------------------------------------------------------- tables

    def _table(self, name: str, schema: pa.Schema):
        if name in self._db.table_names(limit=None):
            return self._db.open_table(name)
        return self._db.create_table(name, schema=schema)

    def _vector_schema(self) -> pa.Schema:
        return pa.schema(
            [("id", pa.string()), ("vector", pa.list_(pa.float32(), self.embedder.dims))]
        )

    def _rows(
        self, table, where: str | None = None, columns: list[str] | None = None
    ) -> list[dict]:
        q = table.query()
        if where:
            q = q.where(where)
        q = q.limit(None)
        if columns:
            q = q.select(columns)
        return q.to_arrow().to_pylist()

    @contextmanager
    def writing(self):
        """Hold the directory's write lock (re-entrant within a process)."""
        with self._lock:
            yield

    # ---------------------------------------------------------------- graph reads

    def _typed(self) -> Iterable[tuple[TypeTable, Any]]:
        """The types with a table of their own that has rows, each with that table opened."""
        names = self._db.table_names(limit=None)
        for own in DataPoint.tables.values():
            if own.name in names:
                yield own, self._db.open_table(own.name)

    def _nodes_where(self, where: str | None = None, types: Iterable[str] | None = None) -> list[dict]:
        """The nodes of ``types`` (all of them by default) that match ``where``, as flat dicts, whichever table
        they are in."""
        types = None if types is None else set(types)
        out = []
        if types is None or types - DataPoint.tables.keys():
            clause = [f"type IN ({_quote(sorted(types))})"] if types is not None else []
            out += [_flat(r) for r in self._rows(self._nodes, " AND ".join([*clause, *([where] if where else [])]))]
        for own, table in self._typed():
            if types is None or own.type in types:
                out += [{**r, "type": own.type} for r in self._rows(table, where, own.fields.names)]
        return out

    async def get_nodes(self, ids: list[str], types: Iterable[str] | None = None) -> list[dict]:
        """The nodes with these ids. Naming their ``types``, when the caller knows them, saves looking in every
        table."""
        ids = [str(i) for i in dict.fromkeys(ids)]
        if types is not None:
            return [n for chunk in _chunks(ids) for n in self._nodes_where(f"id IN ({_quote(chunk)})", types)]
        out = []
        for chunk in _chunks(ids):
            found = [_flat(r) for r in self._rows(self._nodes, f"id IN ({_quote(chunk)})")]
            if left := set(chunk) - {n["id"] for n in found}:
                found += self._nodes_where(f"id IN ({_quote(sorted(left))})", DataPoint.tables)
            out += found
        return out

    async def get_filtered_graph_data(self, filters: list[dict], include_edges: bool = False):
        """Nodes matching every ``{field: [values]}`` of ``filters`` (fields: id, type, name), as
        ``(id, properties)`` pairs. Edges are never returned (docmem asks for none)."""
        if include_edges:
            raise ValueError("docmem's store does not return edges from get_filtered_graph_data")
        clauses, types = [], None
        for f in filters:
            for field, values in f.items():
                if field not in ("id", "type", "name"):
                    raise ValueError(f"cannot filter nodes on {field!r}")
                if not values:
                    return [], []
                if field == "type":
                    types = set(values) if types is None else types & set(values)
                else:
                    clauses.append((field, [str(v) for v in values]))
        if not clauses:
            return _pairs(self._nodes_where(None, types)), []
        # the longest value list is sent in chunks; the others go in whole
        clauses.sort(key=lambda c: len(c[1]))
        *fixed, (field, values) = clauses
        base = [f"{f} IN ({_quote(v)})" for f, v in fixed]
        return [n for chunk in _chunks(values) for n in _pairs(self._nodes_where(
            " AND ".join([*base, f"{field} IN ({_quote(chunk)})"]), types))], []

    async def get_graph_data(self):
        return _pairs(self._nodes_where()), [
            (r["src"], r["dst"], r["rel"], json.loads(r["props"] or "{}"))
            for r in self._rows(self._edges)
        ]

    def edges(
        self,
        rels: Iterable[str] | None = None,
        rel_prefix: str | None = None,
        src: Iterable[str] | None = None,
        dst: Iterable[str] | None = None,
        src_type: str | None = None,
        dst_type: str | None = None,
    ) -> list[tuple]:
        """Edges ``(source, target, relationship, properties)`` that match every given condition: the
        relationship is one of ``rels`` (or starts with ``rel_prefix`` — either one matching is enough
        when both are given), the source id is in ``src``, the target id in ``dst``, and the endpoint
        node types are ``src_type`` / ``dst_type``."""
        rels = None if rels is None else [str(r) for r in rels]
        # a prefix is matched here, not in the filter: the rows are read either way
        base = f"rel IN ({_quote(rels)})" if rels is not None and rel_prefix is None else ""

        def scan(extra: str = "") -> list[dict]:
            where = " AND ".join(filter(None, [base, extra]))
            return self._rows(self._edges, where or None)

        if src is not None:
            ids = [str(i) for i in dict.fromkeys(src)]
            rows = [r for chunk in _chunks(ids) for r in scan(f"src IN ({_quote(chunk)})")]
            if dst is not None:
                wanted = {str(i) for i in dst}
                rows = [r for r in rows if r["dst"] in wanted]
        elif dst is not None:
            ids = [str(i) for i in dict.fromkeys(dst)]
            rows = [r for chunk in _chunks(ids) for r in scan(f"dst IN ({_quote(chunk)})")]
        else:
            rows = scan()
        if rel_prefix is not None:
            rows = [
                r
                for r in rows
                if r["rel"].startswith(rel_prefix) or (rels is not None and r["rel"] in rels)
            ]
        for side, typ in (("src", src_type), ("dst", dst_type)):
            if typ is not None and rows:
                ids = sorted({r[side] for r in rows})
                table, base = self._nodes, f"type = {_quote([typ])} AND "
                if own := DataPoint.tables.get(typ):
                    table, base = self._vectors(own.name), ""
                typed = {
                    r["id"]
                    for chunk in (_chunks(ids) if table is not None else ())
                    for r in self._rows(table, f"{base}id IN ({_quote(chunk)})", ["id"])
                }
                rows = [r for r in rows if r[side] in typed]
        return [(r["src"], r["dst"], r["rel"], json.loads(r["props"] or "{}")) for r in rows]

    def count_nodes(self, type_name: str) -> int:
        if own := DataPoint.tables.get(type_name):
            table = self._vectors(own.name)
            return 0 if table is None else table.count_rows()
        return self._nodes.count_rows(f"type = {_quote([type_name])}")

    def names(self, type_name: str) -> set[str]:
        """The names in use among the nodes of a type that has its own table."""
        table = self._vectors(DataPoint.tables[type_name].name)
        if table is None:
            return set()
        return set(table.query().limit(None).select(["name"]).to_arrow().column("name").unique().to_pylist())

    def extractors(self) -> dict[str, set[str]]:
        """extractor -> the documents that have passages made by it."""
        table = self._vectors(DataPoint.tables["DocPassage"].name)
        if table is None:
            return {}
        rows = table.query().limit(None).select(["name", "extractor"]).to_arrow()
        out: dict[str, set[str]] = {}
        for r in rows.group_by(["extractor", "name"]).aggregate([]).to_pylist():
            out.setdefault(r["extractor"] or "", set()).add(r["name"])
        return out

    def linked_bytes(self, type_name: str, value: str, by: str = "name") -> bytes | None:
        """What the content link of the node with this name (or ``by="id"``) leads to, read by nanolance: by name for
        a document whose nodes link to all of it. None when there is no such node or it has no link."""
        import nanolance.lance as lance

        own = DataPoint.tables[type_name]
        if own.name not in self._db.table_names(limit=None):
            return None
        dataset = lance.dataset(self._path(own.name))
        row = dataset.to_table(columns=["id"], filter=f"{by} = {_quote([value])}", limit=1, with_row_id=True)
        if not row.num_rows:
            return None
        blob = dataset.take_blobs("content", ids=row.column("_rowid").to_pylist())[0]
        return None if blob is None else blob.readall()

    # ---------------------------------------------------------------- graph writes

    @staticmethod
    def _merge(table, key: str, data: pa.Table) -> None:
        (
            table.merge_insert(key)
            .when_matched_update_all()
            .when_not_matched_insert_all()
            .execute(data)
        )

    def _upsert(self, table, key: str, rows: list[dict], schema: pa.Schema) -> None:
        if not rows:
            return
        latest = {r[key]: r for r in rows}  # the last write of a key wins
        self._merge(table, key, pa.Table.from_pylist(list(latest.values()), schema=schema))
        self._unindexed += len(latest)

    def index_lookups(self, force: bool = True) -> None:
        """Create the scalar indexes of ``_INDEXED``, or bring them up to date with the rows written since.
        Rows no index covers yet are still found (they are read), so this only decides how fast a lookup is.
        Without ``force`` it waits until enough rows are new."""
        if not force and self._unindexed < max(_REINDEX_ROWS, self._edges.count_rows() // 10):
            return
        with self.writing():
            for table, columns in ((self._nodes, _INDEXED[NODES]), (self._edges, _INDEXED[EDGES]),
                                   *((table, _INDEXED[NODES]) for _, table in self._typed())):
                if table.count_rows() < _INDEX_FROM:
                    continue
                dataset = table._dataset()
                have = {i["name"] for i in dataset.list_indices()}
                if have and self._unindexed:
                    dataset.optimize.optimize_indices()
                for column in columns:
                    if f"{column}_idx" not in have:
                        table.create_scalar_index(column, replace=True)
        self._unindexed = 0

    async def add_edges(self, edges: list[tuple]) -> None:
        with self.writing():
            rows = [_edge_row(s, d, r, p) for s, d, r, p in edges]
            self._upsert(self._edges, "ekey", rows, _EDGE_SCHEMA)

    async def delete_edge_triples(self, triples: list) -> None:
        keys = [
            _edge_key(str(t.source_id), t.relationship_name, str(t.target_id))
            if isinstance(t, EdgeIdentity)
            else _edge_key(str(t[0]), t[2], str(t[1]))
            for t in triples
        ]
        with self.writing():
            for chunk in _chunks(keys):
                self._edges.delete(f"ekey IN ({_quote(chunk)})")

    async def delete_nodes(self, ids: list[str], edges_last: bool = False) -> None:
        """Delete the nodes and every edge that touches them: the edges first, because a rerun finds the nodes
        by their type and name; ``edges_last`` is for nodes that are found through their edges."""
        ids = [str(i) for i in dict.fromkeys(ids)]
        with self.writing():
            for chunk in _chunks(ids):
                q = _quote(chunk)
                deletions = [
                    (self._edges, f"src IN ({q}) OR dst IN ({q})"),
                    *((table, f"id IN ({q})") for _, table in self._typed()),
                    (self._nodes, f"id IN ({q})"),
                ]
                for table, where in reversed(deletions) if edges_last else deletions:
                    table.delete(where)

    async def delete_points(self, ids: Iterable[str]) -> None:
        """Delete the nodes with their edges, and their vectors in every collection (the vectors first: without
        its node nothing would find a vector again; a type's own table holds node and vector in one row)."""
        ids = [str(i) for i in dict.fromkeys(ids)]
        if not ids:
            return
        with self.writing():
            for name in self._db.table_names(limit=None):
                if name not in (NODES, EDGES, *(own.name for own in DataPoint.tables.values())) \
                        and not name.startswith(MAP_TABLES):
                    await self.delete_data_points(name, ids)
            await self.delete_nodes(ids)

    async def add_data_points(
        self,
        points: list[DataPoint],
        graph_only: bool = False,
        custom_edges: list[tuple] | None = None,
        graph_only_points: list[DataPoint] | None = None,
        **_ignored,
    ) -> None:
        """Store ``points`` (and optional ``graph_only_points``) and every DataPoint they reach in
        a single node upsert and a single edge upsert (nested + ``custom_edges`` combined), and
        embed all index fields of ``points`` together in one batched pass unless ``graph_only``."""
        self.commit(self.prepare(points, graph_only_points, custom_edges, graph_only=graph_only))

    def prepare(
        self,
        points: list[DataPoint],
        graph_only_points: list[DataPoint] | None = None,
        custom_edges: list[tuple] | None = None,
        graph_only: bool = False,
    ) -> Batch:
        """The rows of ``points`` and every DataPoint they reach, embedded, with nothing written yet. A point
        listed in ``graph_only_points`` is not embedded, even when one of ``points`` reaches it."""
        reached: dict[str, DataPoint] = {}
        edges: list[tuple] = []
        for p in points:
            _walk(p, reached, edges)
        stored = dict(reached)
        if graph_only_points:
            others: dict[str, DataPoint] = {}
            for p in graph_only_points:
                _walk(p, others, edges)
            stored.update(others)
        unembedded = {p.id for p in graph_only_points or ()} - {p.id for p in points}
        embed = [] if graph_only else [p for p in reached.values() if p.id not in unembedded]
        rows: dict[str, list[DataPoint]] = {}
        for n in stored.values():
            if n.type in DataPoint.tables:
                rows.setdefault(n.type, []).append(n)
        return Batch(
            nodes=[_node_row(n) for n in stored.values() if n.type not in DataPoint.tables],
            edges=[_edge_row(s, d, r, p) for s, d, r, p in (*edges, *(custom_edges or ()))],
            vectors=self._embed_fields(embed),
            rows=rows,
        )

    def commit(self, batch: Batch, before_nodes: Callable[[], None] | None = None) -> None:
        """Write a prepared batch: vectors, edges, then the nodes that mark it as stored (see the module
        docstring). ``before_nodes`` writes whatever else must be there before that mark."""
        with self.writing():
            own = {DataPoint.tables[name].name for name in batch.rows}
            for collection, (ids, vectors) in batch.vectors.items():
                if collection not in own:
                    self._write_vectors(collection, ids, vectors)
            self._upsert(self._edges, "ekey", batch.edges, _EDGE_SCHEMA)
            if before_nodes:
                before_nodes()
            for name, points in batch.rows.items():
                table = DataPoint.tables[name]
                self._replace(table, points, dict(zip(*batch.vectors.get(table.name, ((), ())))))
            self._upsert(self._nodes, "id", batch.nodes, _NODE_SCHEMA)
            self.index_lookups(force=False)

    def _path(self, table: str) -> str:
        return str(self.root / "store" / f"{table}.lance")

    def _replace(self, own: TypeTable, points: list[DataPoint], vectors: dict[str, np.ndarray]) -> None:
        """Write the points' rows, in place of those they have, in one commit. A point that was not embedded now keeps
        the vector it has."""
        import nanolance.lance as lance

        table = self._vectors(own.name)
        if table is not None:
            for chunk in _chunks([p.id for p in points if p.id not in vectors]):
                for r in self._rows(table, f"id IN ({_quote(chunk)}) AND vector IS NOT NULL", ["id", "vector"]):
                    vectors[r["id"]] = np.asarray(r["vector"], dtype=np.float32)
        self._commit(own, table, own.data(points, [vectors.get(p.id) for p in points], self.embedder.dims))

    def _commit(self, own: TypeTable, table, data: pa.Table) -> None:
        """Write these rows, in place of those with the same ids."""
        import nanolance.lance as lance

        old = [] if table is None else [
            where for chunk in _chunks(data.column("id").to_pylist()) if table.count_rows(where := f"id IN ({_quote(chunk)})")]
        merge = lance.dataset(self._path(own.name)).merge_insert("id") if old else None
        if hasattr(merge, "allow_external_blob_outside_bases"):
            merge.allow_external_blob_outside_bases().when_matched_update_all().when_not_matched_insert_all().execute(data)
        else:  # all new; or a nanolance from before 25 December 2026, with commits between which the old rows are missing
            for where in old:
                table.delete(where)
            lance.write_dataset(data, self._path(own.name), mode="create" if table is None else "append",
                                data_storage_version="2.2", allow_external_blob_outside_bases=True)
        self._unindexed += len(data)

    def relink(self, type_name: str, link: Callable[[dict], tuple | None], at_once: int = 5000) -> int:
        """Give the rows without a content link the one ``link`` names for them, and return how many got one. The rest
        of the row, its vector included, stays as it is."""
        import nanolance.lance as lance

        own = DataPoint.tables[type_name]
        with self.writing():
            table = self._vectors(own.name)
            if table is None:
                return 0
            rows = lance.dataset(self._path(own.name)).to_table(
                columns=["id", "name", "offset", "length", "extractor", "content"], blob_handling="all_descriptions").to_pylist()
            links = {r["id"]: at for r in rows if not (r["content"] or {}).get("blob_uri") and (at := link(r))}
            ids = list(links)
            for some in (ids[i:i + at_once] for i in range(0, len(ids), at_once)):
                table = self._vectors(own.name)
                found = pa.concat_tables([
                    table.query().where(f"id IN ({_quote(chunk)})").limit(None).select([*own.fields.names, "vector"]).to_arrow()
                    for chunk in _chunks(some)])
                blobs = [lance.Blob.from_uri(*links[i]) for i in found.column("id").to_pylist()]
                self._commit(own, table, pa.Table.from_arrays(
                    [*(found.column(n) for n in found.column_names), lance.blob_array(blobs)],
                    schema=pa.schema([*found.schema, lance.blob_field("content")])))
            return len(ids)

    def _embed_fields(self, points: list[DataPoint]) -> dict[str, tuple[list[str], list[np.ndarray]]]:
        """The index fields of ``points``, embedded in one pass: collection -> (ids, vectors)."""
        texts: dict[str, tuple[list[str], list[str]]] = {}
        for p in points:
            for field in p.metadata.get("index_fields") or []:
                collection = p.metadata.get("table") or f"{p.type}_{field}"
                ids, values = texts.setdefault(collection, ([], []))
                ids.append(p.id)
                values.append(str(getattr(p, field) or ""))
        vectors = iter(embed_batch([t for _, values in texts.values() for t in values], self.embedder))
        return {name: (ids, [next(vectors) for _ in ids]) for name, (ids, _) in texts.items()}

    # ---------------------------------------------------------------- vectors

    def _vectors(self, collection: str, create: bool = False):
        if collection in self._db.table_names(limit=None):
            return self._db.open_table(collection)
        if not create:
            return None
        return self._db.create_table(collection, schema=self._vector_schema())

    def _write_vectors(self, collection: str, ids: list[str], vectors: list[np.ndarray]) -> None:
        dims = self.embedder.dims
        matrix = np.stack(vectors).astype(np.float32, copy=False)
        if matrix.shape[1] != dims:
            raise ValueError(f"{collection}: vectors have {matrix.shape[1]} dims, the index has {dims}")
        column = pa.FixedSizeListArray.from_arrays(pa.array(matrix.reshape(-1)), dims)
        data = pa.Table.from_arrays([pa.array(ids, pa.string()), column], schema=self._vector_schema())
        self._merge(self._vectors(collection, create=True), "id", data)

    def upsert_vectors(self, collection: str, items: list[tuple[str, Any]]) -> None:
        """Upsert pre-computed (id, vector) pairs into ``collection`` under the write lock."""
        latest = {str(i): np.asarray(v, dtype=np.float32) for i, v in items}
        if latest:
            with self.writing():
                self._write_vectors(collection, list(latest), list(latest.values()))

    def all_vectors(self, collection: str) -> dict[str, np.ndarray]:
        """Every stored vector of ``collection`` by id ({} when there is no such collection)."""
        table = self._vectors(collection)
        if table is None or not table.count_rows():
            return {}
        return dict(zip(*self._read_vectors(table)))

    @staticmethod
    def _read_vectors(table) -> tuple[list[str], np.ndarray]:
        """(ids, matrix) of the rows that have a vector."""
        rows = table.query().limit(None).select(["id", "vector"]).to_arrow()
        if rows.column("vector").null_count:
            rows = rows.filter(rows.column("vector").is_valid())
        vectors = rows.combine_chunks().column("vector").combine_chunks()
        matrix = vectors.flatten().to_numpy().astype(np.float32, copy=False)
        return rows.column("id").to_pylist(), matrix.reshape(len(rows), vectors.type.list_size)

    def _read_unit_vectors(self, table) -> tuple[list[str], np.ndarray]:
        ids, matrix = self._read_vectors(table)
        return ids, _of_length_1(matrix)

    def _unit_vectors(self, collection: str, table) -> tuple[list[str], np.ndarray] | None:
        """(ids, vectors of length 1) of a collection, kept in memory until the table changes: a session asks many
        questions of one store. None when it is too large for that."""
        if table.count_rows() * table.schema.field("vector").type.list_size * 4 > _VECTORS_IN_MEMORY:
            self._in_memory.pop(collection, None)
            return None
        version = table.version
        held = self._in_memory.get(collection)
        if held is None or held[0] != version:
            held = self._in_memory[collection] = (version, *self._read_unit_vectors(table))
        return held[1:]

    def nearness(self, collection: str, query) -> tuple[list[str], np.ndarray]:
        """(ids, cosine similarity to ``query``) of every row that has a vector."""
        table = self._vectors(collection)
        if table is None or not table.count_rows():
            return [], np.zeros(0, dtype=np.float32)
        ids, matrix = self._unit_vectors(collection, table) or self._read_unit_vectors(table)
        return ids, np.einsum("ij,j->i", matrix, _of_length_1(np.asarray(query, np.float32)), optimize=False)

    async def has_collection(self, collection: str) -> bool:
        return self._vectors(collection) is not None

    async def delete_data_points(self, collection: str, ids: list[str]) -> None:
        table = self._vectors(collection)
        if table is None:
            return
        with self.writing():
            for chunk in _chunks([str(i) for i in ids]) if table.count_rows() else ():
                table.delete(f"id IN ({_quote(chunk)})")

    async def retrieve(
        self, collection: str, ids: list[str], include_vector: bool = False
    ) -> list[Hit]:
        table = self._vectors(collection)
        if table is None:
            return []
        out = []
        for chunk in _chunks([str(i) for i in ids]):
            for r in self._rows(table, f"id IN ({_quote(chunk)})", ["id", *(["vector"] if include_vector else [])]):
                out.append(
                    Hit(
                        r["id"],
                        0.0,
                        {"id": r["id"], **({"vector": r["vector"]} if include_vector else {})},
                    )
                )
        return out

    async def search(
        self,
        collection: str,
        query_text: str | None = None,
        query_vector=None,
        limit: int | None = 15,
        nodes: bool = False,
        **_ignored,
    ) -> list[Hit]:
        """Nearest rows by cosine distance (``score``), closest first. With ``nodes``, for a type with its own
        table, each hit's payload is its node (as ``get_nodes`` returns it), read in the same query."""
        table = self._vectors(collection)
        if table is None:
            return []
        if query_vector is None:
            if not query_text:
                raise ValueError("search needs query_text or query_vector")
            query_vector = embed_batch([query_text], self.embedder)[0]
        if limit is None:
            limit = table.count_rows()
        if limit <= 0:
            return []
        import time
        from . import trace_log

        own = next((t for t in DataPoint.tables.values() if t.name == collection), None) if nodes else None
        if nodes and own is None:
            raise ValueError(f"{collection} is not the table of a node type")
        t0 = time.perf_counter() if trace_log.enabled(2) else 0.0
        query = np.asarray(query_vector, dtype=np.float32)
        if held := self._unit_vectors(collection, table):
            ids, matrix = held
            # einsum and not "@": the threads "@" starts compete with the embedding model's, which slows both
            distance = 1 - np.einsum("ij,j->i", matrix, query / (np.linalg.norm(query) or 1), optimize=False)
            near = np.argpartition(distance, limit)[:limit] if limit < len(ids) else np.arange(len(ids))
            near = near[np.lexsort((near, distance[near]))]
            hits = [Hit(ids[i], float(distance[i])) for i in near]
            if own:
                found = {n["id"]: n for n in await self.get_nodes([h.id for h in hits], [own.type])}
                for h in hits:
                    h.payload = found.get(h.id)
                hits = [h for h in hits if h.payload]  # one deleted meanwhile
        else:
            rows = (
                table.search(query)
                .distance_type("cosine")
                .select(own.fields.names if own else ["id"])
                .limit(limit)
                .to_list()
            )
            hits = [Hit(r["id"], float(r.pop("_distance")), {**r, "type": own.type} if own else None) for r in rows]
        if trace_log.enabled(2):
            trace_log.emit(
                "kb.search",
                min_level=2,
                collection=collection,
                limit=limit,
                hits=len(hits),
                duration_ms=round((time.perf_counter() - t0) * 1000, 1),
            )
        return hits

    async def embed_text(
        self, texts: list[str], *, batch_size: int | None = None
    ) -> list[list[float]]:
        return [v.tolist() for v in embed_batch(texts, self.embedder, batch_size=batch_size)]

    # ---------------------------------------------------------------- whole store

    def counts(self) -> dict:
        """Rows per table; "nodes" counts those of the types with their own table too."""
        out = {"nodes": self._nodes.count_rows() + sum(table.count_rows() for _, table in self._typed()),
               "edges": self._edges.count_rows()}
        for name in self._db.table_names(limit=None):
            if name not in (NODES, EDGES):
                out[name] = self._db.open_table(name).count_rows()
        return out

    def compact(
        self,
        *,
        cleanup: bool = True,
        older_than: datetime.timedelta = datetime.timedelta(0),
        delete_unverified: bool = False,
        materialize_deletions_threshold: float = 0.0,
        exclude: Iterable[str] = (),
    ) -> dict[str, dict]:
        """Compact fragments, materialize deleted rows, and prune old versions across every table
        in the store under the write lock. Calls ``compact_files`` and ``cleanup_old_versions``
        directly (avoiding ``Table.optimize``'s falsy ``timedelta(0)`` fallback)."""
        skip = set(exclude)
        summary: dict[str, dict] = {}
        with self.writing():
            for name in sorted(self._db.table_names(limit=None)):
                if name in skip or name.startswith(MAP_TABLES):  # mapstore.compact: under the map's own lock
                    continue
                t = self._db.open_table(name)
                m = t.compact_files(
                    materialize_deletions=True,
                    materialize_deletions_threshold=materialize_deletions_threshold,
                )
                entry = {
                    "fragments_removed": int(getattr(m, "fragments_removed", 0)),
                    "fragments_added": int(getattr(m, "fragments_added", 0)),
                    "old_versions_removed": 0,
                    "bytes_removed": 0,
                }
                if cleanup:
                    s = t.cleanup_old_versions(
                        older_than, delete_unverified=delete_unverified
                    )
                    entry["old_versions_removed"] = int(getattr(s, "old_versions", 0))
                    entry["bytes_removed"] = int(getattr(s, "bytes_removed", 0))
                summary[name] = entry
        return summary

    def explain_compact(
        self,
        *,
        older_than: datetime.timedelta = datetime.timedelta(0),
        delete_unverified: bool = False,
        exclude: Iterable[str] = (),
    ) -> dict[str, dict]:
        """Dry-run report of old versions and bytes reclaimable per table (reads only)."""
        import nanolance.lance as lance

        skip = set(exclude)
        summary: dict[str, dict] = {}
        store_dir = self.root / "store"
        for name in sorted(self._db.table_names(limit=None)):
            if name in skip:
                continue
            ds = lance.dataset(str(store_dir / f"{name}.lance"))
            exp = ds.explain_cleanup_old_versions(
                older_than=older_than, delete_unverified=delete_unverified
            )
            s = exp.stats
            summary[name] = {
                "versions": len(ds.versions()),
                "fragments": len(ds.get_fragments()),
                "old_versions_reclaimable": int(getattr(s, "old_versions", 0)),
                "bytes_reclaimable": int(getattr(s, "bytes_removed", 0)),
            }
        return summary


def compact_main(argv=None) -> None:
    """CLI entry point for ``docmem compact``."""
    from . import store

    ap = argparse.ArgumentParser(
        prog="docmem compact",
        description="Compact Lance fragments, materialize deletions, and prune old table versions.",
    )
    ap.add_argument("--db", type=Path, required=True)
    ap.add_argument(
        "--dry-run",
        action="store_true",
        help="report reclaimable old versions and bytes without modifying the store",
    )
    ap.add_argument(
        "--older-than-days",
        type=float,
        default=0.0,
        help="prune versions older than N days (default: 0 = keep only the latest version)",
    )
    ap.add_argument(
        "--delete-unverified",
        action="store_true",
        help="also remove unreferenced files newer than 7 days (use only when no other writer runs)",
    )
    ap.add_argument(
        "--no-keywords",
        action="store_true",
        help="skip tidying the keyword index tables",
    )
    ap.add_argument(
        "--no-ontology",
        action="store_true",
        help="skip refreshing SKOS ontology classifications",
    )
    a = ap.parse_args(argv)
    if a.older_than_days < 0:
        raise SystemExit("docmem compact: --older-than-days must be >= 0")
    older_than = datetime.timedelta(days=a.older_than_days)
    store.configure(a.db)
    kb = store.kb_()
    if a.dry_run:
        out = kb.explain_compact(older_than=older_than, delete_unverified=a.delete_unverified)
        print(json.dumps(out, indent=2))
        return
    import asyncio
    from . import catalog, mapstore

    asyncio.run(catalog.flush(kb))
    if not a.no_ontology:
        from . import ontology

        asyncio.run(ontology.classify_all_loaded(kb))
    out = kb.compact(
        cleanup=True,
        older_than=older_than,
        delete_unverified=a.delete_unverified,
    )
    mapstore.compact(a.db, older_than.total_seconds())
    if not a.no_keywords:
        from .keywords import KeywordIndex

        kw_dir = a.db / "system"
        if kw_dir.exists():
            kw = KeywordIndex(a.db, create=False)
            kw.compact()
            kw.tidy()
    print(json.dumps(out, indent=2))
