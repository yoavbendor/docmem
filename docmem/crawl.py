"""Index the shared crawl frontier one source at a time."""

import argparse
import asyncio
import json
import os
import re
import sys
import urllib.parse
import urllib.error
import urllib.request
from contextlib import contextmanager
from pathlib import Path

from filelock import FileLock

from . import PROTOCOL, bridge_pictures, confluence, index, mediawiki, scan_confluence, scan_mediawiki, sources, store
from .crawl_queue import CrawlQueue
from . import bridge_supervisor

BRIDGE_API = 'http://127.0.0.1:8000/w/api.php'


@contextmanager
def crawl_turn(db):
    """Let a waiting refresh take priority before starting the next crawl item."""
    lock = FileLock(str(db / '.crawl.lock'))
    with FileLock(str(db / '.refresh-priority.lock')):
        lock.acquire()
    try:
        yield
    finally:
        lock.release()


def bridge_key(title):
    return 'bridge-title:' + title


def confluence_id(source):
    u = urllib.parse.urlsplit(source)
    m = re.search(r'/pages/(\d+)(?:/|$)', u.path)
    if m:
        return m.group(1)
    ids = urllib.parse.parse_qs(u.query).get('pageId', [])
    if ids and ids[0].isdigit():
        return ids[0]
    raise ValueError(f'Cannot identify Confluence page: {source}')


def children(page_id):
    base = confluence.base_url()
    url = f'{base}/rest/api/content/{page_id}/child/page?limit=100'
    while url:
        response = confluence.get(url)
        if response is None:
            raise ValueError(f'Cannot list children of page {page_id}')
        for child in response.get('results', []):
            yield str(child['id'])
        nxt = (response.get('_links') or {}).get('next')
        url = base + nxt if nxt and nxt.startswith('/') else nxt


def confluence_links(records, page):
    base = confluence.base_url()
    for r in records:
        if r.get('type') != 'link':
            continue
        conf_host = (urllib.parse.urlsplit(base).hostname or '').lower()
        pol_host = (urllib.parse.urlsplit(os.environ.get('DOCMEM_POLARION_URL', '')).hostname or '').lower()
        target = r.get('target', '')
        if r.get('kind') == 'confluence':
            space, _, title = target.partition(':')
            query = urllib.parse.urlencode({'spaceKey': space or page['space'], 'title': title, 'type': 'page'})
            data = confluence.get(base + '/rest/api/content?' + query)
            found = (data or {}).get('results') or []
            if len(found) != 1:
                raise ValueError(f'Cannot resolve Confluence link {target!r}')
            pid = str(found[0]['id'])
            yield (f'confluence:{conf_host}:{pid}', 'confluence', base + '/pages/viewpage.action?pageId=' + pid)
        elif r.get('kind') == 'url':
            u = urllib.parse.urlsplit(target)
            uhost = (u.hostname or '').lower()
            if uhost.endswith('.sharepoint.com'):
                yield ('bridge:' + target, 'bridge', target)
            elif conf_host and uhost == conf_host:
                try:
                    pid = confluence_id(target)
                except ValueError:
                    continue
                yield (f'confluence:{conf_host}:{pid}', 'confluence', base + '/pages/viewpage.action?pageId=' + pid)
            elif (pol_host and uhost == pol_host) or u.path.startswith('/polarion'):
                yield ('bridge:' + target, 'bridge', target)


def bridge_links(records, page_title):
    """Discover supported sources from source and derived document records."""
    conf_host = (urllib.parse.urlsplit(os.environ.get('DOCMEM_CONFLUENCE_URL', '')).hostname or '').lower()
    pol_host = (urllib.parse.urlsplit(os.environ.get('DOCMEM_POLARION_URL', '')).hostname or '').lower()
    for r in records:
        if r.get('type') != 'link':
            continue
        target = r.get('target', '')
        if r.get('kind') == 'wiki' and target != page_title and target.startswith(
                ('Polarion/', 'PolarionItem/', 'SharePoint/')):
            yield (bridge_key(target), 'bridge', target)
        elif r.get('kind') == 'url':
            u = urllib.parse.urlsplit(target)
            host = (u.hostname or '').lower()
            if (pol_host and host == pol_host) or u.path.startswith('/polarion') or host.endswith('.sharepoint.com'):
                if r.get('fragment'):
                    target += '#' + r['fragment']
                yield ('bridge:' + target, 'bridge', target)
            elif conf_host and host == conf_host:
                try:
                    pid = confluence_id(target)
                except ValueError:
                    continue
                yield (f'confluence:{conf_host}:{pid}', 'confluence', target)


def index_records(records, args):
    # Force makes replay rebuild vectors and keyword entries after an interrupted write.
    options = ['--db', str(args.db), '--force']
    options.append('--enrich' if args.enrich else '--no-enrich')
    a = index.parser().parse_args(options)
    if getattr(args, 'llm_config', None):
        a.api_base, a.model, a.enrich_auth = args.llm_config
    stream = [json.dumps({'type': 'scan_start', 'protocol': PROTOCOL})]
    stream.extend(json.dumps(r, ensure_ascii=False) for r in records)
    stream.append(json.dumps({'type': 'scan_end', 'roots': [], 'uris': [records[0]['uri']]}))
    return asyncio.run(index.run(stream, a))


def compact_if_due(queue):
    try:
        completed = queue.maintenance_due(100)
        if completed is None:
            return
        summary = queue.kb.compact(exclude=('crawl_queue',))
        queue.maintenance_done(completed)
        freed_mb = sum(s.get('bytes_removed', 0) for s in summary.values()) / (1024 * 1024)
        pruned = sum(s.get('old_versions_removed', 0) for s in summary.values())
        print(
            f'Compacted graph and vector tables after {completed} completed pages '
            f'(pruned {pruned} old versions, freed {freed_mb:.1f} MiB)',
            flush=True,
        )
    except Exception as e:
        print(f'Compaction failed; it will be retried: {e}', file=sys.stderr, flush=True)


def crawl_one(row, queue, args, site):
    sources.begin_query()
    if row['kind'] == 'confluence':
        pid = confluence_id(row['source'])
        page = confluence.page_version(pid)
        if page is None:
            raise ValueError(f'Confluence page {pid} not found')
        records = scan_confluence.page_records(page, confluence.base_url(), 180, 320, 'confluence/2')
        scan_confluence.check_read_back(records)
        links = list(confluence_links(records, page))
        conf_host = (urllib.parse.urlsplit(confluence.base_url()).hostname or '').lower()
        for child in children(pid):
            links.append((f'confluence:{conf_host}:{child}', 'confluence',
                          confluence.base_url() + '/pages/viewpage.action?pageId=' + child))
        revision = str(page['version'])
    elif row['kind'] == 'bridge':
        bridge_supervisor.ensure()
        try:
            pages = site.latest([row['source']])
        except urllib.error.HTTPError:
            raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            bridge_supervisor.restart()
            pages = site.latest([row['source']])
        if len(pages) != 1:
            raise ValueError(f'Bridge could not resolve {row["source"]!r}')
        page = pages[0]
        canonical = bridge_key(page['title'])
        if canonical != row['key'] and any(
            r['key'] == canonical and r['status'] == 'done' for r in queue.rows()
        ):
            queue.complete(row['key'], title=page['title'], revision=str(page['revid']), discovered=0)
            print(f'Already indexed {page["title"]}', flush=True)
            return
        records = scan_mediawiki.page_records(site, page, 'wikiplain/2', 180, 320)
        try:
            scan_mediawiki.check_read_back(records)
        except urllib.error.HTTPError:
            raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            bridge_supervisor.restart()
            scan_mediawiki.check_read_back(records)
        links = list(bridge_links(records, page['title']))
        revision = str(page['revid'])
    else:
        raise ValueError(f'unknown source type {row["kind"]!r}')
    # a SharePoint file's own name (from the bridge) is stored with its documents, so the vault can show it
    info, file_name = None, ''
    if row['kind'] == 'bridge' and page['title'].startswith('SharePoint/'):
        info = sources._bridge_version(site.info()['index'], page['revid'])
        file_name = (info or {}).get('name') or ''
        for record in records:
            if record.get('type') == 'doc' and file_name:
                record['file_name'] = file_name
    if row['kind'] == 'bridge':
        bridge_pictures.add(records, file_name)
    result = index_records(records, args)
    if row['kind'] == 'bridge':
        from . import docx_pdf

        if docx_pdf.is_docx(page['title'], info):
            derived = docx_pdf.index_docx(site.info()['index'], page['revid'], page['title'], args,
                                          source_sha256=records[0]['sha256'], file_name=file_name)
            links.extend(bridge_links(docx_pdf.records_for(derived, page['title'], file_name), page['title']))
        elif page['title'].startswith('SharePoint/'):
            from . import structured
            from .documents import filename_from_source

            filename = (info.get('name') if info else None) or filename_from_source(page['title'])
            if filename.lower().endswith(('.xlsx', '.arxml')):
                extra = structured.bridge_records(site.info()['index'], page['revid'], page['title'],
                                                  source_sha256=records[0]['sha256'])
                for record in extra:
                    if record.get('type') == 'doc' and file_name:
                        record['file_name'] = file_name
                extra_result = index_records(extra, args)
                links.extend(bridge_links(extra, page['title']))
                if extra_result and extra_result.get('enrich_gap_sections'):
                    raise RuntimeError('structured document enrichment left section gaps; retry this page')
    queue.enqueue_many(links, row['depth'] + 1)
    if result and result.get('enrich_gap_sections'):
        raise RuntimeError(f"enrichment left {result['enrich_gap_sections']} section gaps; retry this page")
    queue.complete(row['key'], title=records[0]['title'], revision=revision, discovered=len(links))
    if row['kind'] == 'bridge' and canonical != row['key']:
        queue.enqueue(canonical, 'bridge', page['title'], row['depth'])
        queue.update(canonical, 'done')
    print(f'Indexed {records[0]["title"]}: {len(links)} links', flush=True)


def main(argv=None):
    ap = argparse.ArgumentParser(prog='docmem crawl', description=__doc__)
    ap.add_argument('--db', type=Path, required=True)
    enrichment = ap.add_mutually_exclusive_group()
    enrichment.add_argument('--enrich', dest='enrich', action='store_true', default=True,
                            help='extract topics, entities and relations (default)')
    enrichment.add_argument('--no-enrich', dest='enrich', action='store_false',
                            help='skip graph LLM enrichment')
    ap.add_argument('--llm', choices=['api', 'gemma-cpu', 'gemma-gpu'],
                    help='select an enrichment server')
    ap.add_argument('--llm-base', help='override the selected enrichment server URL')
    ap.add_argument('--llm-model', help='override the selected model name')
    ap.add_argument('--vision-model', default=os.environ.get('DOCMEM_VISION_MODEL', 'claude-haiku-4-5'),
                    help='vision model for SharePoint DOCX PDF pages')
    args = ap.parse_args(argv)
    if args.llm:
        args.llm_config = llm_config(args.llm, args.llm_base, args.llm_model)
        if args.llm.startswith('gemma-'):
            check_local_llm(args.llm_config[0], args.llm_config[1])
    elif args.llm_base or args.llm_model:
        ap.error('--llm-base and --llm-model require --llm')
    store.configure(args.db)
    sources.enable_disk_cache(args.db)
    queue = CrawlQueue(store.kb_())
    site = mediawiki.Site(BRIDGE_API)
    with FileLock(str(args.db / '.crawl-worker.lock'), timeout=0):
        while True:
            with crawl_turn(args.db):
                row = queue.next()
                if row is None:
                    break
                print(f'Visiting {row["kind"]}: {row["source"]}', flush=True)
                try:
                    crawl_one(row, queue, args, site)
                    compact_if_due(queue)
                except (Exception, SystemExit) as e:
                    message = str(e) or type(e).__name__
                    queue.update(row['key'], 'failed', message)
                    print(f'Failed: {message}', file=sys.stderr, flush=True)
    print('No pending pages. Failed pages remain available for retry.', flush=True)


def llm_config(provider, base=None, model=None):
    """Select an already running server; the local modes never send external auth credentials."""
    if provider == 'api':
        url = base or os.environ.get('DOCMEM_API_BASE')
        if not url:
            raise ValueError('API provider requires --llm-base or DOCMEM_API_BASE')
        return (url,
                model or os.environ.get('DOCMEM_MODEL') or 'claude-haiku-4-5',
                os.environ.get('DOCMEM_AUTH'))
    if provider in ('gemma-cpu', 'gemma-gpu'):
        port = 8001 if provider == 'gemma-cpu' else 8002
        url = base or f'http://127.0.0.1:{port}/v1'
        parsed = urllib.parse.urlsplit(url)
        if parsed.scheme != 'http' or parsed.hostname not in ('127.0.0.1', 'localhost', '::1'):
            raise ValueError('Gemma server must be an HTTP loopback URL')
        return (url, model or 'gemma4-e4b', 'local')
    raise ValueError(f'unknown LLM provider {provider!r}')


def check_local_llm(base, model):
    """Fail before touching the queue when the selected local server is unavailable."""
    try:
        with urllib.request.urlopen(base.rstrip('/') + '/models', timeout=10) as response:
            models = json.load(response).get('data', [])
    except (OSError, ValueError) as e:
        raise SystemExit(f'docmem crawl: local LLM server unavailable at {base}: {e}') from None
    if not any(row.get('id') == model for row in models):
        raise SystemExit(f'docmem crawl: model {model!r} is not served at {base}')


if __name__ == '__main__':
    main()
