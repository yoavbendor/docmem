"""Enumerate indexed documents and read a document's verified passages."""

import argparse
import asyncio
import json
import sqlite3
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from . import ask, media, mediawiki, sources, store


async def docx_list(graph):
    """List indexed Word revisions and link any indexed PDF-derived extraction."""
    from .docx_pdf import is_docx, uri_parts

    nodes, _ = await graph.get_filtered_graph_data([{'type': ['DocFile']}], include_edges=False)
    rows = [store.node_props({'id': n[0], **n[1]}) if isinstance(n, (tuple, list))
            else store.node_props(n) for n in nodes]
    extracts = {}
    originals = []
    for row in rows:
        uri, title = row.get('name', ''), row.get('title', '')
        if uri.startswith('docmem-docx://'):
            try:
                index, oldid, _ = uri_parts(uri)
            except (ValueError, KeyError):
                continue
            extracts.setdefault(f'{index}?oldid={oldid}', []).append(uri)
        elif is_docx(title) or unquote(urlsplit(title).path).lower().endswith('.docx'):
            originals.append({'title': title, 'uri': uri, 'sha256': row.get('sha256', '')})
    for item in originals:
        item['extraction_uris'] = sorted(extracts.get(item['uri'], []))
    return sorted(originals, key=lambda item: (item['title'], item['uri']))


def filename_from_source(source):
    source = unquote(unquote(source))
    if source.startswith('SharePoint/'):
        source = 'https://' + source[len('SharePoint/'):]
    parsed = urlsplit(source)
    query = {k.lower(): v for k, v in parse_qs(parsed.query).items()}
    return query.get('file', [parsed.path])[0]


async def file_list(graph, extensions):
    from .docx_pdf import uri_parts

    nodes, _ = await graph.get_filtered_graph_data([{'type': ['DocFile']}], include_edges=False)
    result, extracts = [], {}
    for node in nodes:
        row = store.node_props({'id': node[0], **node[1]}) if isinstance(node, (tuple, list)) else store.node_props(node)
        if row.get('name', '').startswith('docmem-structured://'):
            uri = row['name']
            try:
                index, oldid, _ = uri_parts(uri.replace('docmem-structured://', 'docmem-docx://', 1))
            except (ValueError, KeyError):
                continue
            extracts.setdefault(f'{index}?oldid={oldid}', []).append(uri)
            continue
        if filename_from_source(row.get('title', '')).lower().endswith(extensions):
            result.append({'title': row['title'], 'uri': row['name'], 'sha256': row.get('sha256', '')})
    for item in result:
        item['extraction_uris'] = sorted(extracts.get(item['uri'], []))
    return sorted(result, key=lambda item: (item['title'], item['uri']))


def queued_files(db, status, extensions):
    """Return matching frontier entries, including their recorded failure reasons."""
    path = db / 'crawl_queue.sqlite3'
    if not path.exists():
        return []
    with sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute('SELECT key, kind, source, depth, status, error FROM sources ORDER BY sequence')
        result = []
        for row in rows:
            item = dict(row)
            filename = filename_from_source(item['source'])
            if (status == 'all' or item['status'] == status) and filename.lower().endswith(extensions):
                result.append(item)
        return result


def queued_docx(db, status):
    return queued_files(db, status, ('.docx',))


async def visio_list(graph, site=None):
    nodes, _ = await graph.get_filtered_graph_data([{'type': ['DocFile']}], include_edges=False)
    documents = []
    for node in nodes:
        props = store.node_props({'id': node[0], **node[1]}) if isinstance(node, (tuple, list)) else store.node_props(node)
        title = props.get('title', '')
        if title.startswith('File:') and title.lower().endswith('.vsdx'):
            documents.append({'title': title, 'uri': props['name'], 'sha256': props.get('sha256', '')})
    sections = await store.nodes_of(graph, 'DocSection', [d['uri'] for d in documents]) if documents else []
    description_uris = {s['name'] for s in sections if s.get('path', '').endswith(' › AI-generated description')}
    for item in documents:
        item['description_uri'] = item['uri'] if item['uri'] in description_uris else None
        item['description_section'] = 'AI-generated description' if item['description_uri'] else None
        item['image_uri'] = None
        item['original_uri'] = None
        if site is None:
            continue
        try:
            asset = media.resolve(site, item['title'])
            item['image_uri'] = asset['preview']['url']
            item['original_uri'] = asset['original']['url']
            item['page_uri'] = asset['page_url']
            item['media_revision_uri'] = asset['revision_uri']
            item['media_status'] = ('current_text_revision' if asset['revision_uri'] == item['uri']
                                    else 'text_revision_changed')
        except (sources.SourceUnavailable, OSError, ValueError) as exc:
            item['media_status'] = 'unavailable'
            item['media_error'] = str(exc)
    return sorted(documents, key=lambda d: (d['title'], d['uri']))


class DocumentNotFound(ValueError):
    """The requested revision does not identify one indexed document."""


async def document(graph, uri):
    files = await store.nodes_of(graph, 'DocFile', [uri])
    if len(files) != 1:
        raise DocumentNotFound(f'indexed document not found: {uri}')
    nodes = await store.nodes_of(graph, 'DocPassage', [uri])
    hits = [{**n, 'uri': n['name']} for n in sorted(nodes, key=lambda n: n['offset'])]
    read = ask.read_hits(hits, 'passage', 0)
    return {'title': files[0]['title'], 'uri': uri, 'node_id': files[0].get('id'),
            'passages': [{'path': h['path'], 'line': h.get('line'), 'offset': h['offset'], 'length': h.get('length'),
                          'extractor': h.get('extractor') or '', 'status': h['status'],
                          'text': h['text'] if h['status'] == 'ok' else '',
                          **({'error': h['error']} if h.get('error') else {})} for h in read]}


def main(argv=None):
    parser = argparse.ArgumentParser(prog='docmem documents', description=__doc__)
    parser.add_argument('--db', required=True, type=Path)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument('--visio', action='store_true', help='list indexed Visio file pages')
    selection.add_argument('--docx', action='store_true', help='list indexed Word documents and extracted revisions')
    selection.add_argument('--xlsx', '--excel', action='store_true', help='list indexed Excel workbooks (.xlsx, .xlsm, .xls)')
    selection.add_argument('--arxml', action='store_true', help='list indexed AUTOSAR XML documents')
    selection.add_argument('--uri', help='read every indexed passage for this document URI')
    parser.add_argument('--status', choices=('indexed', 'done', 'pending', 'failed', 'all'),
                        default='indexed', help='document inventory status (default: indexed)')
    args = parser.parse_args(argv)
    if args.status != 'indexed' and not (args.docx or args.xlsx or args.arxml):
        parser.error('--status requires --docx, --xlsx, or --arxml')
    store.configure(args.db)
    if args.uri:
        sources.enable_disk_cache(args.db)
        sources.begin_query()
    if args.visio:
        result = asyncio.run(visio_list(store.kb_(), mediawiki.Site('http://127.0.0.1:8000/w/api.php')))
    elif args.docx or args.xlsx or args.arxml:
        extensions = ('.docx',) if args.docx else (('.xlsx', '.xlsm', '.xls') if args.xlsx else ('.arxml',))
        async def indexed():
            return await docx_list(store.kb_()) if args.docx else await file_list(store.kb_(), extensions)
        if args.status == 'indexed':
            result = asyncio.run(indexed())
        elif args.status == 'all':
            result = {'indexed': asyncio.run(indexed()), 'queue': queued_files(args.db, 'all', extensions)}
        else:
            result = queued_files(args.db, args.status, extensions)
    else:
        result = asyncio.run(document(store.kb_(), args.uri))
    print(json.dumps(result, ensure_ascii=False, indent=2))
