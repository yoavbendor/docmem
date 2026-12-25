"""The store side: configuration, the DataPoint types, and the graph and vector store (docmem.kb).

One database directory holds everything (``--db``): the graph and vector tables under ``store/``
(Lance, written by nanolance), the keyword index under ``system/``, and ``docmem.json``, which pins the
embedding model the index was built with (questions must be embedded with the same one). No API key is
ever written there.

What is stored, per document: a DocFile node (URI, SHA-256, size, title), a DocSection node per
heading (heading path, byte offset and length, line) and a row of the ``passages`` table per passage, with
edges passage -> section -> file. A passage's row holds its place (byte offset and length, lines, SHA-256 of
the bytes), the embedding of "heading path + passage text" and a Lance blob link to its source. Its text is
nowhere in the store.

Offsets count bytes from the start of the document's text. For a text file that is the file, and the link names
exactly the passage. A PDF, Word, Visio or Excel file or a wiki page is converted as a whole first, so its link
names the whole source, and offset and length apply to the text that comes out (``extractor`` says how).
"""
import json
import re
import sys
from functools import lru_cache
from pathlib import Path
from urllib.parse import unquote, urlparse

PASSAGES = "passages"
SECTIONS = "DocSection_path"
UNITS = "units"
IMAGES = "images"
# a picture in a document behind the local bridge (docmem.bridge_pictures)
BRIDGE_PICTURE = re.compile(r"(?:http|docmem-docx)://(?:127\.0\.0\.1|localhost|\[::1\])(?::\d+)?/[^#]*#page=\d", re.I)
ENTITIES = "DocEntity_name"
SECTION_CENTROIDS = "DocSection_centroid"
FILE_CENTROIDS = "DocFile_centroid"
STORE_FORMAT = "kb2"  # passages and units in tables of their own, with blob links; no older index can be read
DEFAULT_ID_PREFIXES = (
    "ITM", "CAB", "CAM", "AS", "IT", "SY", "BH",
    "REQ", "ICD", "ECU", "PCB", "PN", "BOM",
)


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def embed_dims(spec: str, dims: int | None) -> int:
    """The vector size of ``spec``: "fastembed:<model>" (local, no key) or "openai:<model>" (the
    OpenAI-compatible server at --api-base, which needs --embed-dims)."""
    kind, _, model = spec.partition(":")
    if kind == "fastembed":
        if dims is None:
            from fastembed import TextEmbedding

            dims = next(m["dim"] for m in TextEmbedding.list_supported_models() if m["model"] == model)
        return dims
    if kind == "openai":
        if dims is None:
            raise SystemExit("docmem: an openai: embedding model needs --embed-dims (e.g. 1536)")
        return dims
    raise SystemExit(f"docmem: unknown embedding model {spec!r}: use fastembed:<model> or openai:<model>")


_kb = None
_cfg: dict | None = None


def configure(db: Path, embed: str | None = None, embed_dims_: int | None = None, api_base: str | None = None,
              api_key: str | None = None, create: bool = False) -> dict:
    """Open the index at ``db`` (creating it with ``create``) with its pinned embedding model."""
    global _kb, _cfg
    from . import kb

    db = db.resolve()
    cfg_path = db / "docmem.json"
    if cfg_path.exists():
        cfg = json.loads(cfg_path.read_text())
        if cfg.get("store") != STORE_FORMAT:
            raise SystemExit(f"docmem: {db} was built by an older docmem, whose store this one does not read: "
                             f"index its documents again into a new --db")
        if embed and (embed != cfg["embed"] or (embed_dims_ and embed_dims_ != cfg["dims"])):
            raise SystemExit(f"docmem: {db} was built with {cfg['embed']} ({cfg['dims']} dims); "
                             f"a different model needs a new --db")
    elif create:
        embed = embed or "fastembed:BAAI/bge-small-en-v1.5"
        cfg = {
            "protocol": 1,
            "store": STORE_FORMAT,
            "embed": embed,
            "dims": embed_dims(embed, embed_dims_),
            "id_prefixes": list(DEFAULT_ID_PREFIXES),
            "embed_entities": True,
        }
        db.mkdir(parents=True, exist_ok=True)
        cfg_path.write_text(json.dumps(cfg, indent=2) + "\n")
    else:
        raise SystemExit(f"docmem: no index at {db} (run docmem index first)")
    import os

    models(), unit_model()  # the store reads each type's rows by its declaration
    _cfg = cfg
    resolved_base = api_base or os.environ.get("DOCMEM_API_BASE")
    resolved_key = api_key or os.environ.get("DOCMEM_API_KEY")
    _kb = kb.KB(db, kb.Embedder(cfg["embed"], cfg["dims"], resolved_base, resolved_key))
    from . import trace_log

    trace_log.emit(
        "store.configure",
        min_level=1,
        db=str(db),
        embed=cfg.get("embed"),
        dims=cfg.get("dims"),
        create=create,
        api_base_set=bool(resolved_base),
        tables=sorted(_kb._db.table_names(limit=None)),
    )
    return cfg


def config() -> dict:
    """The loaded ``docmem.json`` configuration (or empty dict before ``configure``)."""
    return dict(_cfg or {})


def id_prefixes() -> list[str]:
    """Controlled-part ID prefixes from ``docmem.json`` (or ``DEFAULT_ID_PREFIXES``)."""
    if _cfg is not None and "id_prefixes" in _cfg:
        return list(_cfg["id_prefixes"])
    return list(DEFAULT_ID_PREFIXES)


def embed_entities_enabled() -> bool:
    """Whether ``DocEntity.name`` vectors are written during enrichment (default True)."""
    if _cfg is not None and "embed_entities" in _cfg:
        return bool(_cfg["embed_entities"])
    return True


def is_open() -> bool:
    return _kb is not None


def kb_():
    """The store ``configure`` opened."""
    if _kb is None:
        raise RuntimeError("docmem.store.configure has not run")
    return _kb


_models = None


def models():
    """The DataPoint types (DocFile, DocSection, DocPassage, DocEntity, DocSummary, DocTopic, DocGap,
    DocTarget, DocImage)."""
    global _models
    if _models is None:
        from pydantic import Field

        from .kb import DataPoint

        class DocTopic(DataPoint):
            name: str  # LLM-derived; one node per normalized name, shared by documents
            key: str
            metadata: dict = {"index_fields": ["name"], "identity_fields": ["key"]}

        class DocTarget(DataPoint):
            """What a link points at: a wiki title, a URL, a file, an ID (REQ-123) or a category. One
            node per target, shared by every passage that links to it; a document that IS the target
            has an "is_target" edge to it. No LLM involved."""
            name: str
            key: str
            kind: str
            metadata: dict = {"index_fields": [], "identity_fields": ["key"]}

        class DocFile(DataPoint):
            name: str  # the source URI (file:// or a pinned web revision)
            key: str
            title: str
            sha256: str
            size: int
            mtime: float
            url: str = ""  # the page to show a person (web sources)
            file_name: str = ""  # the file's own name where the source has one (a SharePoint file, a local file)
            enriched_by: str = ""
            topics: list[DocTopic] = []
            metadata: dict = {"index_fields": ["title"], "identity_fields": ["key"]}

        class DocSection(DataPoint):
            name: str
            key: str
            path: str  # "Title › Chapter › Section"
            level: int
            offset: int
            length: int
            line: int
            doc: DocFile
            metadata: dict = {"index_fields": ["path"], "identity_fields": ["key"]}

        class DocEntity(DataPoint):
            """An entity as one document describes it (LLM-derived). ``improve`` links the same
            entity across documents; nothing merges them at ingest. Embedded into ``DocEntity_name``
            when ``embed_entities`` is enabled."""
            name: str
            key: str
            kind: str
            description: str
            doc_uri: str
            metadata: dict = {"index_fields": ["name"], "identity_fields": ["key"]}

        class DocPassage(DataPoint):
            name: str
            key: str
            path: str
            offset: int
            length: int
            line: int
            end_line: int
            sha256: str
            section_offset: int  # the enclosing section's byte range, for --context section
            section_length: int
            # how to get the bytes back: offsets are into the file itself (extractor "") or into the
            # text the extractor makes from the source whose hash is doc_sha256 (a wiki revision)
            extractor: str = ""
            doc_sha256: str = ""
            # embedded, then dropped: no column holds it (exclude)
            embed_text: str = Field(default="", exclude=True)
            section: DocSection
            mentions: list[DocEntity] = []
            metadata: dict = {"table": PASSAGES, "index_fields": ["embed_text"], "identity_fields": ["key"]}

            def link(self):
                return source_link(self.name, self.offset, self.length, self.extractor)

        class DocSummary(DataPoint):
            name: str
            key: str
            text: str  # LLM-written, stored and embedded (searchable)
            part: int
            section: DocSection
            metadata: dict = {"index_fields": ["text"], "identity_fields": ["key"]}

        class DocGap(DataPoint):
            """Work the one read could not do (enrichment over budget or failed): closed on a later
            read of the source, all of a document's gaps at once."""
            name: str
            key: str
            kind: str
            reason: str
            path: str  # the section's heading path
            part: int
            section: DocSection
            metadata: dict = {"index_fields": [], "identity_fields": ["key"]}

        class DocImage(DataPoint):
            """A picture a document shows, once per place (docmem.images)."""
            name: str  # the document's URI
            key: str
            path: str  # enclosing heading path
            line: int = 0  # in the document; 0 when not known
            caption: str = ""
            alt: str = ""
            file: str = ""  # the picture's file name
            source: str  # its address; after a "#", the part of a document (docmem.office, docmem.pdf)
            hash: str = ""  # "sha256:..." or "sha1:..." of the file ``source`` names, "" when not known
            size: int = 0
            mime: str = ""
            width: int = 0
            height: int = 0
            author: str = ""
            licence: str = ""
            licence_url: str = ""
            embed_text: str = Field(default="", exclude=True)
            at: tuple[int, int] | None = Field(default=None, exclude=True)  # its (offset, length) in a document
            metadata: dict = {"table": IMAGES, "index_fields": ["embed_text"], "identity_fields": ["key"]}

            def link(self):
                if BRIDGE_PICTURE.match(self.source):  # as for text: the bridge has only the current file
                    return None
                address = self.source.partition("#")[0]  # the picture's own bytes where they lie as they are, else all
                return (_file_address(address) if address.startswith("file://") else address), *(self.at or (None, None))

        _models = (DocFile, DocSection, DocPassage, DocEntity, DocSummary, DocTopic, DocGap, DocTarget, DocImage)
    return _models


_unit_model = None


def unit_model():
    """The DocUnit DataPoint type (atomic sentence, table row, list item, code, or vision span)."""
    global _unit_model
    if _unit_model is None:
        from pydantic import Field

        from .kb import DataPoint

        class DocUnit(DataPoint):
            name: str  # source URI
            key: str
            kind: str  # sentence | table_row | list_item | code | xml_element | vision
            origin: str = "source_extraction"  # source_extraction | generated_vision
            path: str  # enclosing heading path
            offset: int
            length: int
            sha256: str
            passage_id: str
            section_id: str = ""
            file_id: str = ""
            extractor: str = ""
            doc_sha256: str = ""
            embed_text: str = Field(default="", exclude=True)
            metadata: dict = {"table": UNITS, "index_fields": ["embed_text"], "identity_fields": ["key"]}

            def link(self):
                return source_link(self.name, self.offset, self.length, self.extractor)

        _unit_model = DocUnit
    return _unit_model


@lru_cache(maxsize=4096)
def target(kind: str, name: str):
    """The DocTarget node for a link target (a wiki title, a URL, a file:// URI, an ID, a category)."""
    DocTarget = models()[7]
    return DocTarget(name=name, key=key("target", kind, name), kind=kind)


def self_target(doc: dict):
    """The DocTarget a document itself answers to: its wiki title, its Confluence space and title, else its
    URI."""
    if str(doc.get("extractor", "")).startswith("wikiplain/"):
        return target("wiki", doc["title"])
    if str(doc.get("extractor", "")).startswith("confluence/"):
        return target("confluence", f"{doc['space']}:{doc['title']}")
    return target("file", doc["uri"])


def key(*parts) -> str:
    """Identity value: a hash of the parts, so keys are fixed-length whatever the URI or text."""
    import hashlib

    return hashlib.sha256("\0".join(map(str, parts)).encode()).hexdigest()


def uri_path(uri: str) -> Path:
    u = urlparse(uri)
    if u.scheme != "file":
        raise ValueError(f"not a file:// URI: {uri}")
    return Path(unquote(u.path))


def _file_address(uri: str) -> str:
    """A file:// URI as nanolance takes it: the path as it stands, not %-encoded."""
    return f"file://{unquote(urlparse(uri).path)}"


def source_link(uri: str, offset: int, length: int, extractor: str) -> tuple[str, int | None, int | None] | None:
    """(address, position, size) of the source bytes a span is made from: the span itself in a text file, else the
    whole source (no position and size, which Lance stores as 0 and 0). A page of a MediaWiki or of Confluence is one
    pinned version; the link has no login, so one behind a login opens only for a reader that has its own. None for the
    local bridge, which has only the current file."""
    from . import confluence, mediawiki, sources

    if uri.startswith("file://"):
        path = _file_address(uri)
        if sources.converted(extractor):
            return path, None, None
        return (path, offset, length) if length else None
    if page := confluence.URI.match(uri):
        return confluence.source_url(page["base"], page["id"], int(page["version"])), None, None
    if mediawiki.INDEX_URI.match(uri) and not sources.on_this_machine(uri):
        return sources.wikipedia_raw_url(uri), None, None
    return None


def relink(kb) -> dict[str, int]:
    """Store the links that ``source_link`` names for passages and units indexed when it named none."""
    unit_model(), models()
    return {name: kb.relink(name, lambda r: source_link(r["name"], r["offset"], r["length"], r["extractor"] or ""))
            for name in ("DocPassage", "DocUnit")}


def relink_main(argv=None) -> None:
    import argparse

    ap = argparse.ArgumentParser(prog="docmem relink", description="Store a link to the source for passages that have none: "
                                 "pages of Confluence and of MediaWikis indexed by an older docmem. Nothing is read from the "
                                 "web or embedded again.")
    ap.add_argument("--db", type=Path, required=True)
    a = ap.parse_args(argv)
    configure(a.db)
    done = relink(kb_())
    print(f"docmem relink: {done['DocPassage']} passages and {done['DocUnit']} units got a link")


def read_span(uri: str, offset: int, length: int, sha256: str | None = None):
    """(text, status): the bytes [offset, offset+length) of the file, and "ok", "changed" (the bytes'
    hash differs from the indexed one) or "missing"."""
    import hashlib

    try:
        with open(uri_path(uri), "rb") as f:
            f.seek(offset)
            data = f.read(length)
    except FileNotFoundError:
        return "", "missing"
    except (IsADirectoryError, NotADirectoryError):  # the path now leads elsewhere
        return "", "missing"
    status = "ok" if sha256 is None or hashlib.sha256(data).hexdigest() == sha256 else "changed"
    return data.decode("utf-8", "replace"), status


async def engines():
    """(graph, vector): the one store, in both roles."""
    return kb_(), kb_()


def node_props(node: dict) -> dict:
    """A node's fields as one dict (get_nodes returns them flat; filtered queries nest "properties")."""
    if "properties" not in node:
        return dict(node)
    props = node.get("properties") or {}
    if isinstance(props, str):
        props = json.loads(props)
    return {**props, "id": node.get("id"), "name": node.get("name"), "type": node.get("type")}


async def nodes_of(graph, type_name: str | tuple[str, ...], uris: list[str]) -> list[dict]:
    """Every node of ``type_name`` (or of any of several types) whose name (URI) is in ``uris``."""
    types = [type_name] if isinstance(type_name, str) else list(type_name)
    nodes, _ = await graph.get_filtered_graph_data([{"type": types, "name": uris}], include_edges=False)
    out = []
    for n in nodes:
        if isinstance(n, (tuple, list)):
            nid, props = n[0], n[1]
            out.append(node_props({"id": nid, **props}) if isinstance(props, dict) else {"id": nid})
        else:
            out.append(node_props(n))
    return out
