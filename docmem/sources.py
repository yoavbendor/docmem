"""Reading a passage back from its source: a file:// URI (docmem.store), a Wikipedia revision or a Confluence
page version (docmem.confluence: its storage format is fetched, checked against the document's SHA-256 and
extracted again, like a revision's wikitext), or a revision of another MediaWiki (docmem.mediawiki: its
wikitext comes from the site's api.php, then the same as a Wikipedia revision).

A Wikipedia document's URI is https://en.wikipedia.org/w/index.php?oldid=N. Its passages are byte ranges of
the markdown that docmem.scan_wiki cuts from the revision's wikitext (extractor "wikiplain/1" or "wikiplain/2",
see docmem.extract); the wikitext is fetched with action=raw, checked against the document's SHA-256, extracted
again with the document's extractor, and the range is sliced out.
Fetched texts can be kept in a private, size-bounded persistent source cache when a reliable upstream
version is available; indexed passage data itself remains separate from this cache.

read_span returns (text, status) like docmem.store.read_span: "ok", "changed" (the source no longer matches the
indexed bytes) or "missing" (the revision is gone).

The page title is an argument, not looked up: the markdown starts with "# Title", and the title is part of the
document record the scan wrote (a lookup by revision would return the title as it is now, after any move).
"""

import hashlib
import os
import re
import ssl
import time
import urllib.error
import urllib.request
from functools import lru_cache
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit, urlunsplit

from . import store
from .extract import RENDERERS

USER_AGENT = "docmem/0.2 (document index)"  # DOCMEM_USER_AGENT replaces it: Wikimedia asks for a contact in it
WIKI_OLDID = re.compile(r"^https://en\.wikipedia\.org/w/index\.php\?oldid=(\d+)$")
TRIES = 5
STRUCTURED_LOCAL = ("excel-rows/1", "arxml-elements/1", "csv-rows/1", "csv-rows/2")

# SharePoint aliases may name the same item with different sharing codes.
# Keep verified wikitext only in this process; render each title separately.
_verified_mediawiki_raw: dict[tuple[str, str, str], str] = {}
_disk_cache = None
_refresh_next_query = False
_force_disk_refresh = False


def enable_disk_cache(db):
    """Use the database's private source cache, bounded by MAX_MRU_SIZE bytes."""
    from pathlib import Path
    from .source_cache import DEFAULT_MAX_MRU_SIZE, SourceCache

    global _disk_cache
    size = int(os.environ.get('MAX_MRU_SIZE', str(DEFAULT_MAX_MRU_SIZE)))
    root = Path(os.environ.get('DOCMEM_CACHE_DIR', str(Path(db).resolve() / 'source-cache'))).expanduser()
    _disk_cache = SourceCache(root, size)
    clear_read_cache()


def begin_query():
    """Revalidate sources at the beginning of each question."""
    global _refresh_next_query, _force_disk_refresh
    clear_read_cache()
    _force_disk_refresh = _refresh_next_query
    _refresh_next_query = False


def force_next_query():
    """Bypass persistent content for the next question without deleting other entries."""
    global _refresh_next_query
    clear_read_cache()
    _refresh_next_query = True


def _bridge_version(index: str, revid: int):
    parsed = urlsplit(index)
    if parsed.scheme != 'http' or parsed.hostname not in ('127.0.0.1', 'localhost', '::1'):
        return None
    url = urlunsplit((parsed.scheme, parsed.netloc, '/docmem/source-version', f'oldid={revid}', ''))
    try:
        raw = fetch(url)
    except urllib.error.HTTPError as exc:
        if exc.code == 422:
            return None
        raise
    if raw is None:
        raise SourceUnavailable('bridge does not provide source-version validation')
    import json
    data = json.loads(raw)
    if not all(data.get(k) for k in ('drive_id', 'item_id', 'version')):
        raise SourceUnavailable('bridge returned incomplete source version metadata')
    return data


def _sharepoint_source(title: str) -> str | None:
    if not title.startswith('SharePoint/'):
        return None
    parsed = urlsplit('https://' + unquote(title[len('SharePoint/'):]))
    if not parsed.hostname or not parsed.hostname.lower().endswith('.sharepoint.com'):
        return None
    return urlunsplit(('https', parsed.netloc.lower(), parsed.path, parsed.query, ''))


def _sharepoint_identity(title: str) -> str | None:
    source = _sharepoint_source(title)
    if source is None:
        return None
    parsed = urlsplit(source)
    # The sharing access code varies between links; preserve all other query
    # parameters because they may identify the file (for example sourcedoc).
    query = urlencode([(k, v) for k, v in parse_qsl(parsed.query, keep_blank_values=True) if k.lower() != 'e'])
    return urlunsplit(('https', parsed.netloc.lower(), parsed.path, query, ''))


class SourceUnavailable(SystemExit):
    """A remote source could not be read; other sources may still be usable."""


def tls_context() -> ssl.SSLContext | None:
    """TLS settings for fetches: DOCMEM_CA_BUNDLE (a PEM file) is trusted when set, as for the LLM calls."""
    ca_bundle = os.environ.get("DOCMEM_CA_BUNDLE")
    if not ca_bundle:
        return None
    if not os.path.isfile(ca_bundle):
        raise SystemExit(f"docmem: DOCMEM_CA_BUNDLE={ca_bundle} is not a file")
    return ssl.create_default_context(cafile=ca_bundle)


def user_agent() -> str:
    return os.environ.get("DOCMEM_USER_AGENT") or USER_AGENT


MAX_RETRY_AFTER = 60  # seconds: a longer Retry-After is waited for this long, then tried again


def fetch(url: str, headers: dict | None = None, data: bytes | None = None, opener=None,
          tries: int | None = None) -> bytes | None:
    """The body of url (a POST of ``data`` when given), or None on 404. 429 and 503 wait Retry-After (at most
    MAX_RETRY_AFTER s; or 1, 2, 4, 8 s), up to ``tries`` (default TRIES) attempts; loopback bridge 502s and
    connection errors are retried the same way. ``opener`` (an urllib OpenerDirector, for a session's cookies)
    replaces the default one."""
    context = tls_context()
    attempts = tries or TRIES
    for attempt in range(attempts):
        req = urllib.request.Request(url, data=data, headers={"User-Agent": user_agent(), **(headers or {})})
        try:
            with (opener.open(req, timeout=120) if opener else
                  urllib.request.urlopen(req, timeout=120, context=context)) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            bridge_502 = e.code == 502 and urlsplit(url).hostname in ('127.0.0.1', 'localhost', '::1')
            if (e.code not in (429, 503) and not bridge_502) or attempt == attempts - 1:
                raise
            retry_after = e.headers.get("Retry-After", "")
            delay = min(float(retry_after), MAX_RETRY_AFTER) if retry_after.isdigit() else 2**attempt
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if attempt == attempts - 1:
                raise
            delay = 2**attempt
        time.sleep(delay)
    raise AssertionError("unreachable")


def on_this_machine(url: str) -> bool:
    return urlsplit(url).hostname in ("127.0.0.1", "localhost", "::1")


def wikipedia_raw_url(uri: str) -> str:
    """The source text of a revision, of Wikipedia or another MediaWiki, as it is."""
    return f"{uri}&action=raw"


@lru_cache(maxsize=32)
def _wikipedia_raw(oldid: int) -> bytes | None:
    """One English Wikipedia revision's wikitext (action=raw), fetched once per process: through the blob link of
    its passages when the open index has them, else directly."""
    uri = f"https://en.wikipedia.org/w/index.php?oldid={oldid}"
    return web_bytes(wikipedia_raw_url(uri), lambda: store.kb_().linked_bytes("DocPassage", uri) if store.is_open() else None)


def web_reader_settings() -> None:
    """What nanolance's web reader should send, unless the environment says otherwise."""
    os.environ.setdefault("NANOS3READER_HTTP_USER_AGENT", user_agent())
    os.environ.setdefault("NANOS3READER_HTTP_RETRIES", "0")


def web_bytes(url: str, linked, **options) -> bytes | None:
    """What a web address gives, None when it is gone. ``linked`` reads it by nanolance through the index's blob link
    (None: no such link); that is tried once, and ``fetch``, which knows how long to wait for a busy server, does it
    (with ``options``) when it fails."""
    web_reader_settings()
    data = None
    if not os.environ.get("DOCMEM_CA_BUNDLE"):
        try:
            data = linked()
        except (ValueError, OSError, RuntimeError) as e:  # RuntimeError: a nanolance built without libcurl
            if re.search(r": HTTP (404|410)\b", str(e)):
                return None
    return fetch(url, **options) if data is None else data


def converted(extractor: str | None) -> bool:
    """Whether offsets in a file:// document count in the text ``extractor`` makes from it, not in the file."""
    from . import readers

    return extractor in STRUCTURED_LOCAL or (bool(extractor) and (readers.get(extractor) is not None or readers.outdated(extractor)))


def revision_wikitext(uri: str, doc_sha256: str | None = None):
    """(wikitext or None, status) of a wiki revision URI: English Wikipedia, or another MediaWiki read through the
    api.php beside its index.php. Local bridges (SharePoint pages) are "unsupported": their text is not wikitext."""
    from urllib.parse import urlsplit

    from . import mediawiki

    m = WIKI_OLDID.match(uri)
    w = None if m else mediawiki.INDEX_URI.match(uri)
    if m:
        raw = _wikipedia_raw(int(m.group(1)))
    elif w and urlsplit(uri).hostname not in ("127.0.0.1", "localhost", "::1"):
        text = _mediawiki_site(w.group("index")[: -len("index.php")] + "api.php").revision_text(int(w.group("revid")))
        raw = text.encode("utf-8") if text is not None else None
    else:
        return None, "unsupported"
    if raw is None:
        return None, "missing"
    if doc_sha256 is not None and hashlib.sha256(raw).hexdigest() != doc_sha256:
        return None, "changed"
    return raw.decode("utf-8"), "ok"


@lru_cache(maxsize=128)
def _markdown(oldid: int, title: str, doc_sha256: str | None, extractor: str):
    """(markdown bytes or None, status) for one revision: action=raw is byte-identical to the dump's text
    (checked on sampled articles), so a hash mismatch means the revision changed, not a format difference."""
    raw = _wikipedia_raw(oldid)
    if raw is None:
        return None, "missing"
    if doc_sha256 is not None and hashlib.sha256(raw).hexdigest() != doc_sha256:
        return None, "changed"
    md, _ = RENDERERS[extractor](title, raw.decode("utf-8"))
    return md.encode("utf-8"), "ok"


@lru_cache(maxsize=16)
def _mediawiki_site(api: str):
    from . import mediawiki

    return mediawiki.Site(api)


_unlinked: set[str] = set()  # wikis whose links did not give the text: behind a login or a check for robots


def _linked_wikitext(index: str, revid: int, doc_sha256: str | None) -> str | None:
    """The text of a revision through the blob link of its passages; None when that does not give exactly the indexed
    text, and the API is to be asked. A wiki that refused once is not tried again in this process."""
    if not (doc_sha256 and store.is_open()) or index in _unlinked or os.environ.get("DOCMEM_CA_BUNDLE"):
        return None
    web_reader_settings()
    try:
        raw = store.kb_().linked_bytes("DocPassage", f"{index}?oldid={revid}")
    except (ValueError, OSError, RuntimeError) as e:
        if not re.search(r": HTTP (404|410)\b", str(e)):  # else only this page is gone
            _unlinked.add(index)
        return None
    if raw is None:
        return None
    if hashlib.sha256(raw).hexdigest() != doc_sha256:
        _unlinked.add(index)
        return None
    return raw.decode("utf-8")


@lru_cache(maxsize=128)
def _mediawiki_markdown(index: str, revid: int, title: str, doc_sha256: str | None, extractor: str):
    """(markdown bytes or None, status) for one revision of a wiki other than English Wikipedia, read through
    the api.php beside its index.php."""
    identity = _sharepoint_identity(title)
    key = (index, identity, doc_sha256) if identity and doc_sha256 else None
    upstream = _bridge_version(index, revid) if _disk_cache is not None and identity else None
    disk_key = ('sharepoint:' + index + ':' + upstream['drive_id'] + ':' + upstream['item_id'] + ':' + extractor
                if upstream else None)
    cached = _disk_cache.get(disk_key, upstream['version']) if disk_key and not _force_disk_refresh else None
    text = cached.decode('utf-8') if cached is not None else (
        _verified_mediawiki_raw.get(key) if key and _disk_cache is None else None)
    if text is None and not identity:
        text = _linked_wikitext(index, revid, doc_sha256)
    if text is None:
        text = _mediawiki_site(index[: -len("index.php")] + "api.php").revision_text(revid)
        if text is None:
            return None, "missing"
        raw = text.encode("utf-8")
        if disk_key:
            after = _bridge_version(index, revid)
            if after != upstream:
                raise SourceUnavailable('SharePoint file changed while it was being read')
            _disk_cache.put(disk_key, upstream['version'], raw)
        if doc_sha256 is not None and hashlib.sha256(raw).hexdigest() != doc_sha256:
            return None, "changed"
        if not disk_key and key and _disk_cache is None:
            _verified_mediawiki_raw[key] = text
    elif doc_sha256 is not None and hashlib.sha256(text.encode('utf-8')).hexdigest() != doc_sha256:
        return None, 'changed'
    md, _ = RENDERERS[extractor](title, text)
    return md.encode("utf-8"), "ok"


@lru_cache(maxsize=128)
def _confluence_markdown(base: str, page_id: str, version: int, title: str, doc_sha256: str | None,
                         extractor: str):
    """(markdown bytes or None, status) for one page version, like _markdown for a revision."""
    from . import confluence

    if base != confluence.base_url():
        raise SystemExit(f"docmem: the page is on {base}, but DOCMEM_CONFLUENCE_URL is {confluence.base_url()}")
    metadata_url = f'{base}/rest/api/content/{page_id}?expand=version'
    disk_key = f'confluence:{base}:{page_id}:{extractor}'
    if _disk_cache is not None:
        metadata = confluence.get(metadata_url)
        if metadata is None:
            return None, 'missing'
        latest = (metadata.get('version') or {}).get('number')
        if latest is None:
            raise SourceUnavailable('Confluence did not return a current version')
        if int(latest) != version:
            latest_version = int(latest)
            if _disk_cache.get(disk_key, str(latest_version)) is None:
                updated = confluence.page_version(page_id, latest_version)
                if updated is None:
                    return None, 'missing'
                after = confluence.get(metadata_url)
                if after is None or (after.get('version') or {}).get('number') != latest_version:
                    raise SourceUnavailable('Confluence page changed while it was being read')
                _disk_cache.put(disk_key, str(latest_version), updated['storage'].encode('utf-8'))
            return None, 'changed'
        cached = None if _force_disk_refresh else _disk_cache.get(disk_key, str(version))
        if cached is not None:
            if doc_sha256 is not None and hashlib.sha256(cached).hexdigest() != doc_sha256:
                return None, 'changed'
            md, _ = RENDERERS[extractor](title, cached.decode('utf-8'))
            return md.encode('utf-8'), 'ok'
    page = confluence.page_version(page_id, version)
    if page is None:
        return None, "missing"
    raw = page["storage"].encode("utf-8")
    if doc_sha256 is not None and hashlib.sha256(raw).hexdigest() != doc_sha256:
        return None, "changed"
    if _disk_cache is not None:
        after = confluence.get(metadata_url)
        if after is None or (after.get('version') or {}).get('number') != version:
            raise SourceUnavailable('Confluence page changed while it was being read')
        _disk_cache.put(disk_key, str(version), raw)
    md, _ = RENDERERS[extractor](title, page["storage"])
    return md.encode("utf-8"), "ok"


def clear_read_cache():
    """Discard process-local source content and statuses before a fresh read."""
    _verified_mediawiki_raw.clear()
    _markdown.cache_clear()
    _mediawiki_markdown.cache_clear()
    _confluence_markdown.cache_clear()
    from .docx_pdf import read_markdown
    read_markdown.cache_clear()
    from .structured import read_bridge, read_local
    read_local.cache_clear()
    read_bridge.cache_clear()
    from . import readers
    readers.clear_cache()
    _file_sha256.cache_clear()


def read_span(
    uri: str,
    offset: int,
    length: int,
    sha256: str | None = None,
    extractor: str | None = None,
    doc_sha256: str | None = None,
    title: str | None = None,
):
    from . import trace_log

    if not trace_log.enabled(2):
        return _read_span_impl(uri, offset, length, sha256, extractor, doc_sha256, title)
    t0 = time.perf_counter()
    try:
        text, status = _read_span_impl(uri, offset, length, sha256, extractor, doc_sha256, title)
    except Exception as exc:
        trace_log.emit(
            "sources.read_span",
            min_level=1,
            uri=uri,
            offset=offset,
            length=length,
            extractor=extractor,
            status="error",
            error_type=type(exc).__name__,
            error=str(exc),
            duration_ms=round((time.perf_counter() - t0) * 1000, 1),
        )
        raise
    trace_log.emit(
        "sources.read_span",
        min_level=2,
        uri=uri,
        offset=offset,
        length=length,
        extractor=extractor,
        status=status,
        chars=len(text),
        duration_ms=round((time.perf_counter() - t0) * 1000, 1),
    )
    return text, status


@lru_cache(maxsize=64)
def _file_sha256(path, mtime_ns: int, size: int) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def _file_span(uri: str, offset: int, length: int, sha256: str | None, doc_sha256: str | None):
    """A span of a local file, which has its own hash or, like a whole section, only the document's."""
    if sha256 is None and doc_sha256 is not None:
        path = store.uri_path(uri)
        try:
            at = path.stat()
            if _file_sha256(path, at.st_mtime_ns, at.st_size) != doc_sha256:
                return "", "changed"
        except (FileNotFoundError, NotADirectoryError):
            return "", "missing"
    return store.read_span(uri, offset, length, sha256)


def _document(uri: str, extractor: str | None, doc_sha256: str | None, title: str | None):
    """(the text the passage offsets count in, status) of a document that is not a plain local file."""
    if uri.startswith("docmem-structured://"):
        from .structured import read_bridge

        return read_bridge(uri, doc_sha256, extractor)
    if uri.startswith("docmem-docx://"):
        from .docx_pdf import read_markdown

        return read_markdown(uri, doc_sha256)
    if uri.startswith("file://"):
        if extractor in STRUCTURED_LOCAL:
            from .structured import read_local
        else:
            from .readers import read_local

        return read_local(uri, doc_sha256, extractor)
    from . import confluence, mediawiki

    m = WIKI_OLDID.match(uri)
    c = None if m else confluence.URI.match(uri)
    w = None if m or c else mediawiki.INDEX_URI.match(uri)
    if not m and not c and not w:
        raise ValueError(f"no reader for {uri}")
    if extractor not in RENDERERS:
        raise ValueError(
            f"{uri}: extractor {extractor!r} is not one docmem reads (only {sorted(RENDERERS)})"
        )
    if title is None:
        raise ValueError(f"{uri}: a passage of an extracted text needs the document's title")
    if m:
        return _markdown(int(m.group(1)), title, doc_sha256, extractor)
    if w:
        return _mediawiki_markdown(w.group("index"), int(w.group("revid")), title, doc_sha256, extractor)
    return _confluence_markdown(c.group("base"), c.group("id"), int(c.group("version")), title,
                                doc_sha256, extractor)


def _read_span_impl(
    uri: str,
    offset: int,
    length: int,
    sha256: str | None = None,
    extractor: str | None = None,
    doc_sha256: str | None = None,
    title: str | None = None,
):
    if uri.startswith("file://") and not converted(extractor):
        return _file_span(uri, offset, length, sha256, doc_sha256)
    md, status = _document(uri, extractor, doc_sha256, title)
    if status != "ok":
        return "", status
    data = md[offset : offset + length]
    if sha256 is not None and hashlib.sha256(data).hexdigest() != sha256:
        status = "changed"
    return data.decode("utf-8", "replace"), status
