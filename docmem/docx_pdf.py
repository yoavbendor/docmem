"""Index revision-bound SharePoint DOCX PDF text, tables and vision descriptions."""

import argparse
import asyncio
import hashlib
import io
import os
import tempfile
import urllib.parse
import zipfile
from functools import lru_cache
from pathlib import Path

from filelock import FileLock

from . import identifiers, scan, sources, store
from .links import markdown_links

EXTRACTOR = 'sharepoint-docx-pdf/1'


def is_docx(title, upstream=None):
    if upstream and upstream.get('name'):
        return upstream['name'].lower().endswith('.docx')
    identity = sources._sharepoint_identity(title)
    if not identity:
        return False
    parsed = urllib.parse.urlsplit(identity)
    filename = urllib.parse.parse_qs(parsed.query).get('file', [parsed.path])[0]
    return urllib.parse.unquote(filename).lower().endswith('.docx')


def derived_uri(index, revid, upstream, generation=None):
    base = urllib.parse.urlsplit(index)
    fields = {'oldid': revid, 'drive': upstream['drive_id'],
              'item': upstream['item_id'], 'version': upstream['version']}
    if generation:
        fields['generation'] = generation
    query = urllib.parse.urlencode(fields)
    return urllib.parse.urlunsplit(('docmem-docx', base.netloc, base.path, query, ''))


def uri_parts(uri):
    u = urllib.parse.urlsplit(uri)
    params = urllib.parse.parse_qs(u.query, strict_parsing=True)
    if u.scheme != 'docmem-docx' or u.hostname not in ('127.0.0.1', 'localhost', '::1'):
        raise ValueError('invalid DOCX artifact URI')
    required = {'oldid', 'drive', 'item', 'version'}
    if not required <= set(params) or set(params) - required - {'generation'} or any(len(v) != 1 for v in params.values()):
        raise ValueError('invalid DOCX artifact identity')
    oldid = int(params['oldid'][0])
    index = urllib.parse.urlunsplit(('http', u.netloc, u.path, '', ''))
    return index, oldid, {'drive_id': params['drive'][0], 'item_id': params['item'][0],
                          'version': params['version'][0]}


def get_archive(uri):
    index, oldid, expected = uri_parts(uri)
    current = sources._bridge_version(index, oldid)
    if current is None:
        raise sources.SourceUnavailable('SharePoint revision metadata is unavailable')
    if any(current[k] != v for k, v in expected.items()):
        return None, 'changed'
    if sources._disk_cache is None:
        raise sources.SourceUnavailable('DOCX extraction requires the source cache')
    data = sources._disk_cache.get('docx:' + uri, expected['version'])
    return (data, 'ok') if data is not None else (None, 'missing')


@lru_cache(maxsize=None)
def read_markdown(uri, doc_sha256=None):
    archive, status = get_archive(uri)
    if status != 'ok':
        return None, status
    try:
        with zipfile.ZipFile(io.BytesIO(archive)) as z:
            md = z.read('document.md')
    except (KeyError, zipfile.BadZipFile) as exc:
        raise sources.SourceUnavailable('cached DOCX artifact is invalid') from exc
    if doc_sha256 and hashlib.sha256(md).hexdigest() != doc_sha256:
        return None, 'changed'
    return md, 'ok'


def records_for(uri, title, file_name=''):
    md, status = read_markdown(uri)
    if status != 'ok':
        raise sources.SourceUnavailable('DOCX artifact is no longer available in the cache')
    sha = hashlib.sha256(md).hexdigest()
    doc = {'uri': uri, 'title': title + ' (PDF extraction)', 'sha256': sha, 'size': len(md),
           'mtime': 0, 'format': 'markdown', 'extractor': EXTRACTOR,
           'url': sources._sharepoint_identity(title), 'file_name': file_name}
    links = markdown_links(md, uri, ()) + identifiers.mentions(md.decode('utf-8'))
    return list(scan.scan_bytes(md, doc, title, 180, 320, links=links))


def extract_pdf(index, revid, title, upstream, model):
    source_url = sources._sharepoint_source(title)
    url = urllib.parse.urlunsplit(('http', urllib.parse.urlsplit(index).netloc, '/sharepoint',
                                  urllib.parse.urlencode({'url': source_url}), ''))
    pdf = sources.fetch(url)
    if not pdf or not pdf.startswith(b'%PDF-'):
        raise sources.SourceUnavailable('SharePoint did not return an exported PDF')
    if sources._bridge_version(index, revid) != upstream:
        raise sources.SourceUnavailable('SharePoint file changed while downloading its PDF')
    from .markitdown_figures import FigureDescribeOptions, convert_pdf_to_markdown_with_figures
    from .vision import build_vision_chat

    with tempfile.TemporaryDirectory(prefix='docmem-docx-') as temp:
        root = Path(temp)
        (root / 'document.pdf').write_bytes(pdf)
        options = FigureDescribeOptions(describe_all_pages=True, markdown_path=root / 'document.md',
                                        link_style='markdown')
        markdown = convert_pdf_to_markdown_with_figures(root / 'document.pdf', model=model,
                    options=options, chat=build_vision_chat(vision_model=model))
        (root / 'document.md').write_text(markdown, encoding='utf-8')
        if sources._bridge_version(index, revid) != upstream:
            raise sources.SourceUnavailable('SharePoint file changed during DOCX extraction')
        out = io.BytesIO()
        with zipfile.ZipFile(out, 'w', compression=zipfile.ZIP_DEFLATED) as z:
            z.write(root / 'document.md', 'document.md')
            z.write(root / 'document.pdf', 'document.pdf')
            for image in sorted((root / 'document_figures').glob('*.png')):
                z.write(image, 'document_figures/' + image.name)
        return out.getvalue()


def index_docx(index, revid, title, args, source_sha256=None, prepare_only=False, refresh=False,
               prepared_uri=None, file_name=''):
    upstream = sources._bridge_version(index, revid)
    if upstream is None:
        raise sources.SourceUnavailable('SharePoint DOCX has no upstream revision')
    if not is_docx(title, upstream):
        raise ValueError('source is not a SharePoint DOCX')
    if source_sha256:
        sources._mediawiki_markdown.cache_clear()
        _, source_status = sources._mediawiki_markdown(index, revid, title, source_sha256, 'wikiplain/2')
        if source_status != 'ok':
            raise sources.SourceUnavailable(f'indexed SharePoint source is {source_status}; revisit it first')
        if sources._bridge_version(index, revid) != upstream:
            raise sources.SourceUnavailable('SharePoint file changed while checking its indexed revision')
    uri = prepared_uri or derived_uri(index, revid, upstream)
    archive, status = (None, 'missing') if refresh and not prepared_uri else get_archive(uri)
    if status == 'changed':
        raise sources.SourceUnavailable('SharePoint file changed during processing')
    if archive is None:
        archive = extract_pdf(index, revid, title, upstream, args.vision_model)
        if refresh:
            uri = derived_uri(index, revid, upstream, hashlib.sha256(archive).hexdigest())
        if not sources._disk_cache.put('docx:' + uri, upstream['version'], archive):
            raise sources.SourceUnavailable('DOCX artifact does not fit in the source cache')
    md, status = read_markdown(uri)
    if status != 'ok':
        raise sources.SourceUnavailable('DOCX artifact is no longer available in the cache')
    if prepare_only:
        return uri
    records = records_for(uri, title, file_name)
    from . import bridge_pictures
    bridge_pictures.add(records, file_name)
    from .crawl import index_records
    result = index_records(records, args)
    if result and result.get('enrich_gap_sections'):
        raise RuntimeError('DOCX graph enrichment left gaps')
    return uri


async def candidates(graph):
    nodes, _ = await graph.get_filtered_graph_data([{'type': ['DocFile']}], include_edges=False)
    rows = [store.node_props({'id': n[0], **n[1]}) if isinstance(n, (tuple, list))
            else store.node_props(n) for n in nodes]
    found = []
    for row in rows:
        title, uri = row.get('title', ''), row.get('name', '')
        if not uri.startswith('http://127.0.0.1:8000/w/index.php?oldid='):
            continue
        if is_docx(title):
            found.append(row)
            continue
        source = sources._sharepoint_source(title)
        if not source or '/:w:/' not in urllib.parse.unquote(urllib.parse.urlsplit(source).path).lower():
            continue
        parsed = urllib.parse.urlsplit(uri)
        try:
            info = sources._bridge_version(uri.split('?', 1)[0], int(urllib.parse.parse_qs(parsed.query)['oldid'][0]))
            if is_docx(title, info):
                found.append(row)
        except (Exception, SystemExit) as exc:
            print(f'Could not resolve short-link revision {parsed.query}: {type(exc).__name__}',
                  file=__import__('sys').stderr, flush=True)
    return sorted(found, key=lambda row: row['name'])


def extract_assets(uri, target):
    """Write the cached derived artifact of ``uri`` (Markdown and images) under ``target``.

    Returns the artifact status; nothing is written unless it is "ok". Existing files are never overwritten."""
    archive, status = get_archive(uri)
    if status != 'ok':
        return status
    target = Path(target)
    target.mkdir(parents=True, exist_ok=True, mode=0o700)
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        for name in z.namelist():
            p = Path(name)
            if p.is_absolute() or '..' in p.parts:
                raise ValueError('invalid archive path')
            out = target / p
            out.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, 'wb') as f:
                f.write(z.read(name))
    return 'ok'


def main(argv=None):
    parser = argparse.ArgumentParser(prog='docmem docx-pdf', description=__doc__)
    parser.add_argument('--db', type=Path, required=True)
    parser.add_argument('--vision-model', default='global.anthropic.claude-haiku-5-5')
    parser.add_argument('--uri', help='one indexed SharePoint bridge revision; default: all indexed DOCX')
    parser.add_argument('--assets', type=Path, help='extract a cached derived DOCX URI to this directory')
    enrichment = parser.add_mutually_exclusive_group()
    enrichment.add_argument('--enrich', dest='enrich', action='store_true', default=True,
                            help='enrich extracted sections into graph topics (default)')
    enrichment.add_argument('--no-enrich', dest='enrich', action='store_false',
                            help='skip graph LLM enrichment')
    args = parser.parse_args(argv)
    store.configure(args.db)
    sources.enable_disk_cache(args.db)
    if args.assets:
        if not args.uri:
            parser.error('--assets requires a derived --uri')
        status = extract_assets(args.uri, args.assets)
        if status != 'ok':
            raise SystemExit(f'DOCX artifact {status}; reprocess its source')
        print(f'Extracted cached assets to {args.assets}')
        return
    rows = asyncio.run(candidates(store.kb_()))
    if args.uri:
        rows = [r for r in rows if r['name'] == args.uri]
        if not rows:
            raise SystemExit('Indexed SharePoint DOCX revision not found')
    print(f'Found {len(rows)} indexed SharePoint DOCX revisions', flush=True)
    failures = 0
    ready = []
    for row in rows:
        try:
            u = urllib.parse.urlsplit(row['name'])
            revid = int(urllib.parse.parse_qs(u.query)['oldid'][0])
            index = urllib.parse.urlunsplit((u.scheme, u.netloc, u.path, '', ''))
            print(f'Processing bridge revision {revid}', flush=True)
            uri = index_docx(index, revid, row['title'], args, source_sha256=row['sha256'], prepare_only=True)
            ready.append((index, revid, row))
            print(f'Prepared {uri}', flush=True)
        except (Exception, SystemExit) as exc:
            failures += 1
            print(f'Failed {row["name"]}: {exc}', file=__import__('sys').stderr, flush=True)
    if ready:
        print('Waiting for the current crawl item before writing the shared index', flush=True)
        with FileLock(str(args.db / '.refresh-priority.lock')), FileLock(str(args.db / '.crawl.lock')):
            for index, revid, row in ready:
                try:
                    uri = index_docx(index, revid, row['title'], args, source_sha256=row['sha256'])
                    print(f'Indexed {uri}', flush=True)
                except (Exception, SystemExit) as exc:
                    failures += 1
                    print(f'Failed {row["name"]}: {exc}', file=__import__('sys').stderr, flush=True)
    if failures:
        raise SystemExit(f'{failures} DOCX documents failed; rerun to retry')
