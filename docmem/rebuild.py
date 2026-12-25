"""Redownload and rebuild one indexed document and its supported derived content."""

import argparse
import asyncio
import hashlib
import sys
from urllib.parse import urlsplit
from pathlib import Path

from filelock import FileLock

from . import bridge_pictures, confluence, crawl, docx_pdf, mediawiki, scan, scan_confluence, scan_mediawiki, sources, store, structured
from .documents import filename_from_source


def original_uri(uri):
    if uri.startswith(('docmem-docx://', 'docmem-structured://')):
        index, revid, _ = docx_pdf.uri_parts(uri.replace('docmem-structured://', 'docmem-docx://', 1))
        return f'{index}?oldid={revid}'
    return uri


def _rebuild(args):
    uri = original_uri(args.uri)
    sources.enable_disk_cache(args.db)
    sources.force_next_query()
    sources.begin_query()
    graph = store.kb_()
    parsed = urlsplit(uri)
    direct_sharepoint = parsed.scheme == 'https' and bool(parsed.hostname) and parsed.hostname.lower().endswith('.sharepoint.com')
    if direct_sharepoint:
        doc = {'title': uri}
    else:
        nodes = asyncio.run(store.nodes_of(graph, 'DocFile', [uri]))
        if len(nodes) != 1:
            raise ValueError('indexed source URI not found')
        doc = nodes[0]
    extra = None
    prepared_uri = None
    discovered = []
    kind = ''
    if uri.startswith('file://'):
        path = store.uri_path(uri)
        if path.suffix.lower() in ('.xlsx', '.xlsm', '.arxml', '.csv'):
            records = structured.records(path)
        else:
            old_pas = asyncio.run(store.nodes_of(graph, 'DocPassage', [uri]))
            extractor = next((store.node_props(n).get('extractor') for n in old_pas
                              if store.node_props(n).get('extractor')), None)
            records = list(scan.scan_indexed_file(path, extractor))
    elif match := confluence.URI.match(uri):
        page = confluence.page_version(match.group('id'))
        if page is None:
            raise sources.SourceUnavailable('Confluence page is missing')
        records = scan_confluence.page_records(page, confluence.base_url(), 180, 320, 'confluence/2')
        scan_confluence.check_read_back(records)
        discovered.extend(crawl.confluence_links(records, page))
        kind = 'confluence'
    elif direct_sharepoint or (match := mediawiki.INDEX_URI.match(uri)):
        api = crawl.BRIDGE_API if direct_sharepoint else match.group('index')[:-len('index.php')] + 'api.php'
        site = mediawiki.Site(api)
        pages = site.latest([doc['title']])
        if len(pages) != 1:
            raise sources.SourceUnavailable('current bridge source is missing')
        page = pages[0]
        records = scan_mediawiki.page_records(site, page, 'wikiplain/2', 180, 320)
        scan_mediawiki.check_read_back(records)
        kind = 'bridge'
        discovered.extend(crawl.bridge_links(records, page['title']))
        info = sources._bridge_version(site.info()['index'], page['revid']) if page['title'].startswith('SharePoint/') else None
        bridge_pictures.add(records, (info or {}).get('name') or '')
        filename = (info.get('name') if info else None) or filename_from_source(page['title'])
        if docx_pdf.is_docx(page['title'], info):
            prepared_uri = docx_pdf.index_docx(site.info()['index'], page['revid'], page['title'], args,
                                                source_sha256=records[0]['sha256'], prepare_only=True, refresh=True)
        elif page['title'].startswith('SharePoint/') and filename.lower().endswith(('.xlsx', '.arxml')):
            extra = structured.bridge_records(site.info()['index'], page['revid'], page['title'],
                                              source_sha256=records[0]['sha256'], refresh=True)
    else:
        raise ValueError('refresh supports indexed local, Confluence and bridge source URIs')

    print('Source prepared; waiting for the crawler lock before updating the index.', file=sys.stderr, flush=True)
    with FileLock(str(args.db / '.refresh-priority.lock')), FileLock(str(args.db / '.crawl.lock')):
        sources.clear_read_cache()
        if uri.startswith('file://'):
            if hashlib.sha256(store.uri_path(uri).read_bytes()).hexdigest() != records[0]['sha256']:
                raise sources.SourceUnavailable('local file changed while waiting to index')
        elif kind == 'bridge':
            scan_mediawiki.check_read_back(records)
        elif kind == 'confluence':
            scan_confluence.check_read_back(records)
        result = crawl.index_records(records, args)
        if result and result.get('enrich_gap_sections'):
            raise RuntimeError('source enrichment left gaps')
        if prepared_uri:
            derived = docx_pdf.index_docx(site.info()['index'], page['revid'], page['title'], args,
                                           source_sha256=records[0]['sha256'], prepared_uri=prepared_uri)
            discovered.extend(crawl.bridge_links(docx_pdf.records_for(derived, page['title']), page['title']))
        elif extra:
            derived = extra[0]['uri']
            md, status = structured.read_bridge(derived, extra[0]['sha256'], extra[0]['extractor'])
            if status != 'ok' or md is None:
                raise sources.SourceUnavailable('prepared structured source is no longer current')
            result = crawl.index_records(extra, args)
            discovered.extend(crawl.bridge_links(extra, page['title']))
            if result and result.get('enrich_gap_sections'):
                raise RuntimeError('structured document enrichment left gaps')
        else:
            derived = None
        if discovered:
            from .crawl_queue import CrawlQueue
            CrawlQueue(graph).enqueue_many(discovered, 1)
    return records[0]['uri'], derived


def rebuild(args):
    try:
        return _rebuild(args)
    finally:
        sources.begin_query()


def main(argv=None):
    parser = argparse.ArgumentParser(prog='docmem rebuild', description=__doc__)
    parser.add_argument('--db', type=Path, required=True)
    parser.add_argument('--uri', required=True, help='indexed source or derived URI, or SharePoint URL')
    parser.add_argument('--refresh', action='store_true', required=True,
                        help='fetch the current source and rebuild its index and cache')
    enrichment = parser.add_mutually_exclusive_group()
    enrichment.add_argument('--enrich', dest='enrich', action='store_true', default=True,
                            help='rebuild graph topics and entities (default)')
    enrichment.add_argument('--no-enrich', dest='enrich', action='store_false',
                            help='skip graph LLM enrichment')
    parser.add_argument('--vision-model', default='global.anthropic.claude-haiku-5-5')
    args = parser.parse_args(argv)
    store.configure(args.db)
    source, derived = rebuild(args)
    print('Indexed source:', source)
    if derived:
        print('Indexed extraction:', derived)


if __name__ == '__main__':
    main()
