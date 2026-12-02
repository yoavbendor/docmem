"""The worker enqueues links only after the current page is indexed."""

import pytest

from docmem import crawl
from docmem import bridge_supervisor
from docmem.llm import api_token
from docmem.crawl_queue import CrawlQueue
from docmem.kb import KB
from test_crawl_queue import Embedder


def test_bridge_page_queues_links_and_deduplicates_its_title(tmp_path, monkeypatch):
    queue = CrawlQueue(KB(tmp_path, Embedder()))
    queue.add_heads([('bridge:root', 'bridge', 'root')])
    page = {'title': 'Polarion/P/S/Home', 'revid': 12}

    class Site:
        def latest(self, titles):
            return [page]

    records = [{'type': 'doc', 'title': page['title'], 'uri': 'revision'},
               {'type': 'link', 'kind': 'wiki', 'target': page['title']},
               {'type': 'link', 'kind': 'wiki', 'target': 'SharePoint/host/document'}]
    monkeypatch.setattr(crawl.bridge_supervisor, 'ensure', lambda: None)
    monkeypatch.setattr(crawl.scan_mediawiki, 'page_records', lambda *a: records)
    monkeypatch.setattr(crawl.scan_mediawiki, 'check_read_back', lambda *a: None)
    monkeypatch.setattr(crawl, 'index_records', lambda *a: None)
    crawl.crawl_one(queue.next(), queue, None, Site())
    assert queue.next()['source'] == 'SharePoint/host/document'
    assert sum(r['status'] == 'pending' for r in queue.rows()) == 1
    assert (tmp_path / 'crawl.log').exists()


def test_index_failure_does_not_complete_or_enqueue(tmp_path, monkeypatch):
    queue = CrawlQueue(KB(tmp_path, Embedder()))
    queue.add_heads([('bridge:root', 'bridge', 'root')])

    class Site:
        def latest(self, titles):
            return [{'title': 'Polarion/P/S/Home', 'revid': 12}]

    monkeypatch.setattr(crawl.bridge_supervisor, 'ensure', lambda: None)
    monkeypatch.setattr(crawl.scan_mediawiki, 'page_records', lambda *a: [
        {'type': 'doc', 'title': 'Home', 'uri': 'revision'},
        {'type': 'link', 'kind': 'wiki', 'target': 'Polarion/P/S/Child'},
    ])
    monkeypatch.setattr(crawl.scan_mediawiki, 'check_read_back', lambda *a: None)
    def fail(*args):
        raise RuntimeError('index failed')
    monkeypatch.setattr(crawl, 'index_records', fail)
    with pytest.raises(RuntimeError, match='index failed'):
        crawl.crawl_one(queue.next(), queue, None, Site())
    assert queue.next()['key'] == 'bridge:root'
    assert len(queue.rows()) == 1
    assert not (tmp_path / 'crawl.log').exists()


def test_bridge_is_restarted_only_when_unhealthy(monkeypatch):
    calls = []
    monkeypatch.setattr(bridge_supervisor, 'healthy', lambda: False)
    monkeypatch.setattr(bridge_supervisor, 'restart', lambda: calls.append('restart'))
    bridge_supervisor.ensure()
    assert calls == ['restart']
    monkeypatch.setattr(bridge_supervisor, 'healthy', lambda: True)
    bridge_supervisor.ensure()
    assert calls == ['restart']


def test_llm_choices_do_not_forward_api_credentials(monkeypatch):
    monkeypatch.setenv('DOCMEM_AUTH', 'token-cmd')
    monkeypatch.setenv('DOCMEM_API_BASE', 'https://llm.corp.example/v1')
    monkeypatch.setenv('DOCMEM_API_KEY', 'secret')
    assert crawl.llm_config('gemma-cpu') == ('http://127.0.0.1:8001/v1', 'gemma4-e4b', 'local')
    assert crawl.llm_config('gemma-gpu') == ('http://127.0.0.1:8002/v1', 'gemma4-e4b', 'local')
    assert crawl.llm_config('api')[2] == 'token-cmd'
    assert api_token(None, auth='local') == 'none'
    with pytest.raises(ValueError, match='loopback'):
        crawl.llm_config('gemma-cpu', base='https://remote.example/v1')


def test_local_server_preflight_rejects_wrong_model(monkeypatch):
    import io

    monkeypatch.setattr(crawl.urllib.request, 'urlopen',
                        lambda *args, **kwargs: io.BytesIO(b'{"data": [{"id": "different"}]}'))
    with pytest.raises(SystemExit, match='not served'):
        crawl.check_local_llm('http://127.0.0.1:8001/v1', 'gemma4-e4b')


def test_waiting_refresh_takes_priority_between_crawl_items(tmp_path):
    import threading
    from filelock import FileLock

    order = []
    refresh_waiting = threading.Event()
    refresh_inside = threading.Event()
    release_refresh = threading.Event()

    def refresh():
        with FileLock(str(tmp_path / '.refresh-priority.lock')):
            refresh_waiting.set()
            with FileLock(str(tmp_path / '.crawl.lock')):
                order.append('refresh')
                refresh_inside.set()
                assert release_refresh.wait(5)

    def next_item():
        with crawl.crawl_turn(tmp_path):
            order.append('crawl')

    with crawl.crawl_turn(tmp_path):
        r = threading.Thread(target=refresh); r.start()
        assert refresh_waiting.wait(5)
        c = threading.Thread(target=next_item); c.start()
    assert refresh_inside.wait(5)
    release_refresh.set()
    r.join(5); c.join(5)
    assert order == ['refresh', 'crawl']


def test_derived_docx_links_are_enqueued_after_indexing(tmp_path, monkeypatch):
    from docmem import docx_pdf, sources
    from types import SimpleNamespace
    queue = CrawlQueue(KB(tmp_path, Embedder()))
    queue.add_heads([('bridge:root', 'bridge', 'root')])
    page = {'title': 'SharePoint/team.sharepoint.com/design.docx', 'revid': 12}
    class Site:
        def latest(self, titles): return [page]
        def info(self): return {'index': 'http://127.0.0.1:8000/w/index.php'}
    source_records = [{'type': 'doc', 'title': page['title'], 'uri': 'revision', 'sha256': 'hash'}]
    derived_records = [{'type': 'link', 'kind': 'url', 'target': 'https://polarion.corp.example/polarion/',
                        'fragment': '/project/AV/wiki/Design/Home'}]
    operations = []
    monkeypatch.setattr(crawl.bridge_supervisor, 'ensure', lambda: None)
    monkeypatch.setattr(crawl.scan_mediawiki, 'page_records', lambda *a: source_records)
    monkeypatch.setattr(crawl.scan_mediawiki, 'check_read_back', lambda *a: None)
    monkeypatch.setattr(sources, '_bridge_version', lambda *a: {'name': 'design.docx'})
    monkeypatch.setattr(crawl, 'index_records', lambda *a: operations.append('source'))
    monkeypatch.setattr(docx_pdf, 'index_docx', lambda *a, **kw: operations.append('derived') or 'derived')
    monkeypatch.setattr(docx_pdf, 'records_for', lambda *a: derived_records)
    crawl.crawl_one(queue.next(), queue, SimpleNamespace(), Site())
    assert operations == ['source', 'derived']
    assert queue.next()['source'] == 'https://polarion.corp.example/polarion/#/project/AV/wiki/Design/Home'
