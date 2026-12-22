"""docmem's knowledge store: graph nodes, graph edges and vector collections, as Lance tables that
nanolance writes in one directory. It replaces cognee and its Ladybug graph for docmem.

The store keeps the parts of cognee's model docmem relies on, and nothing else:

- ``DataPoint``: a node type. Its id derives from the fields listed in ``metadata["identity_fields"]``;
  a field holding another DataPoint (or a list of them) is an edge named after the field; each field in
  ``metadata["index_fields"]`` is embedded into the collection ``<Type>_<field>``; a field declared
  ``Field(exclude=True)`` is embedded but never stored.
- The graph and vector reads docmem makes, with cognee's result shapes: nodes as flat dicts or
  ``(id, properties)`` pairs, edges as ``(source, target, relationship, properties)``, search hits with
  ``id``, ``score`` (cosine distance) and ``payload``.
- ``edges()`` in place of Cypher: the one- and two-hop patterns docmem matches.

Single user, local directory. Writes hold a file lock in the directory, so two docmem processes on one
``--db`` take turns; reads take no lock.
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
from typing import Any

import numpy as np
import pyarrow as pa
from filelock import FileLock
from pydantic import BaseModel, ConfigDict

NODES, EDGES = "graph_nodes", "graph_edges"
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
    id: str = ""
    metadata: dict = {}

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


def _edge_key(src: str, rel: str, dst: str) -> str:
    return f"{src}|{rel}|{dst}"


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

    async def get_nodes(self, ids: list[str]) -> list[dict]:
        ids = [str(i) for i in dict.fromkeys(ids)]
        out = []
        for chunk in _chunks(ids):
            out += [_flat(r) for r in self._rows(self._nodes, f"id IN ({_quote(chunk)})")]
        return out

    async def get_filtered_graph_data(self, filters: list[dict], include_edges: bool = False):
        """Nodes matching every ``{field: [values]}`` of ``filters`` (fields: id, type, name), as
        ``(id, properties)`` pairs. Edges are never returned (docmem asks for none)."""
        if include_edges:
            raise ValueError("docmem's store does not return edges from get_filtered_graph_data")
        clauses = []
        for f in filters:
            for field, values in f.items():
                if field not in ("id", "type", "name"):
                    raise ValueError(f"cannot filter nodes on {field!r}")
                if not values:
                    return [], []
                clauses.append((field, [str(v) for v in values]))
        # the longest value list is sent in chunks; the others go in whole
        clauses.sort(key=lambda c: len(c[1]))
        *fixed, (field, values) = clauses
        base = " AND ".join(f"{f} IN ({_quote(v)})" for f, v in fixed)
        nodes = []
        for chunk in _chunks(values):
            where = " AND ".join(filter(None, [base, f"{field} IN ({_quote(chunk)})"]))
            nodes += [
                (r["id"], {k: v for k, v in _flat(r).items() if k != "id"})
                for r in self._rows(self._nodes, where)
            ]
        return nodes, []

    async def get_graph_data(self):
        nodes = [
            (r["id"], {k: v for k, v in _flat(r).items() if k != "id"})
            for r in self._rows(self._nodes)
        ]
        return nodes, [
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
                typed = {
                    r["id"]
                    for chunk in _chunks(ids)
                    for r in self._rows(
                        self._nodes, f"type = {_quote([typ])} AND id IN ({_quote(chunk)})", ["id"]
                    )
                }
                rows = [r for r in rows if r[side] in typed]
        return [(r["src"], r["dst"], r["rel"], json.loads(r["props"] or "{}")) for r in rows]

    def count_nodes(self, type_name: str) -> int:
        return self._nodes.count_rows(f"type = {_quote([type_name])}")

    # ---------------------------------------------------------------- graph writes

    def _upsert(self, table, key: str, rows: list[dict], schema: pa.Schema) -> None:
        if not rows:
            return
        latest = {r[key]: r for r in rows}  # the last write of a key wins
        (
            table.merge_insert(key)
            .when_matched_update_all()
            .when_not_matched_insert_all()
            .execute(pa.Table.from_pylist(list(latest.values()), schema=schema))
        )

    async def add_edges(self, edges: list[tuple]) -> None:
        rows = [
            {
                "ekey": _edge_key(str(s), r, str(d)),
                "src": str(s),
                "rel": r,
                "dst": str(d),
                "props": json.dumps(p or {}, default=str),
            }
            for s, d, r, p in edges
        ]
        with self.writing():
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

    async def delete_nodes(self, ids: list[str]) -> None:
        """Delete the nodes and every edge that touches them."""
        ids = [str(i) for i in dict.fromkeys(ids)]
        with self.writing():
            for chunk in _chunks(ids):
                q = _quote(chunk)
                self._nodes.delete(f"id IN ({q})")
                self._edges.delete(f"src IN ({q}) OR dst IN ({q})")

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
        embed_nodes: dict[str, DataPoint] = {}
        edges: list[tuple] = []
        for p in points:
            _walk(p, embed_nodes, edges)
        all_nodes = dict(embed_nodes)
        if graph_only_points:
            graph_nodes: dict[str, DataPoint] = {}
            for p in graph_only_points:
                _walk(p, graph_nodes, edges)
            all_nodes.update(graph_nodes)
        edge_rows = [
            {
                "ekey": _edge_key(str(s), r, str(d)),
                "src": str(s),
                "rel": r,
                "dst": str(d),
                "props": json.dumps(p_ or {}, default=str),
            }
            for s, d, r, p_ in (*edges, *(custom_edges or ()))
        ]
        with self.writing():
            self._upsert(
                self._nodes, "id", [_node_row(n) for n in all_nodes.values()], _NODE_SCHEMA
            )
            self._upsert(self._edges, "ekey", edge_rows, _EDGE_SCHEMA)
            if not graph_only and embed_nodes:
                self._index(list(embed_nodes.values()))

    def _index(self, points: list[DataPoint]) -> None:
        by_collection: dict[str, list[tuple[str, str]]] = {}
        for p in points:
            for field in p.metadata.get("index_fields") or []:
                by_collection.setdefault(f"{p.type}_{field}", []).append(
                    (p.id, str(getattr(p, field) or ""))
                )
        if not by_collection:
            return
        flat_texts: list[str] = []
        slices: list[tuple[str, list[tuple[str, str]], int, int]] = []
        for collection, items in by_collection.items():
            start = len(flat_texts)
            flat_texts.extend(t for _, t in items)
            slices.append((collection, items, start, len(flat_texts)))
        vectors = embed_batch(flat_texts, self.embedder)
        for collection, items, start, end in slices:
            rows = [
                {"id": i, "vector": v.tolist()}
                for (i, _), v in zip(items, vectors[start:end])
            ]
            self._upsert(self._vectors(collection, create=True), "id", rows, self._vector_schema())

    # ---------------------------------------------------------------- vectors

    def _vectors(self, collection: str, create: bool = False):
        if collection in self._db.table_names(limit=None):
            return self._db.open_table(collection)
        if not create:
            return None
        return self._db.create_table(collection, schema=self._vector_schema())

    def upsert_vectors(self, collection: str, items: list[tuple[str, Any]]) -> None:
        """Upsert pre-computed (id, vector) pairs into ``collection`` under the write lock."""
        if not items:
            return
        rows = [{"id": str(i), "vector": np.asarray(v, dtype=np.float32).tolist()} for i, v in items]
        with self.writing():
            self._upsert(self._vectors(collection, create=True), "id", rows, self._vector_schema())

    async def has_collection(self, collection: str) -> bool:
        return self._vectors(collection) is not None

    async def delete_data_points(self, collection: str, ids: list[str]) -> None:
        table = self._vectors(collection)
        if table is None:
            return
        with self.writing():
            for chunk in _chunks([str(i) for i in ids]):
                table.delete(f"id IN ({_quote(chunk)})")

    async def retrieve(
        self, collection: str, ids: list[str], include_vector: bool = False
    ) -> list[Hit]:
        table = self._vectors(collection)
        if table is None:
            return []
        out = []
        for chunk in _chunks([str(i) for i in ids]):
            for r in self._rows(table, f"id IN ({_quote(chunk)})"):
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
        **_ignored,
    ) -> list[Hit]:
        """Nearest rows by cosine distance (``score``), closest first."""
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

        t0 = time.perf_counter() if trace_log.enabled(2) else 0.0
        rows = (
            table.search(np.asarray(query_vector, dtype=np.float32))
            .distance_type("cosine")
            .select(["id"])
            .limit(limit)
            .to_list()
        )
        if trace_log.enabled(2):
            trace_log.emit(
                "kb.search",
                min_level=2,
                collection=collection,
                limit=limit,
                hits=len(rows),
                duration_ms=round((time.perf_counter() - t0) * 1000, 1),
            )
        return [Hit(r["id"], float(r["_distance"])) for r in rows]

    async def embed_text(
        self, texts: list[str], *, batch_size: int | None = None
    ) -> list[list[float]]:
        return [v.tolist() for v in embed_batch(texts, self.embedder, batch_size=batch_size)]

    # ---------------------------------------------------------------- whole store

    def counts(self) -> dict:
        out = {"nodes": self._nodes.count_rows(), "edges": self._edges.count_rows()}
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
                if name in skip:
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
    from . import catalog

    asyncio.run(catalog.flush(kb))
    if not a.no_ontology:
        from . import ontology

        asyncio.run(ontology.classify_all_loaded(kb))
    out = kb.compact(
        cleanup=True,
        older_than=older_than,
        delete_unverified=a.delete_unverified,
    )
    if not a.no_keywords:
        from .keywords import KeywordIndex

        kw_dir = a.db / "system"
        if kw_dir.exists():
            kw = KeywordIndex(a.db, create=False)
            kw.tidy()
    print(json.dumps(out, indent=2))
