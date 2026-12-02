import os

from docmem.source_cache import SourceCache


def test_cache_checks_version_and_survives_restart(tmp_path):
    cache = SourceCache(tmp_path / 'cache', 1_000_000)
    assert cache.put('item', 'revision-1', b'private content')
    assert cache.get('item', 'revision-1') == b'private content'
    assert cache.get('item', 'revision-2') is None
    assert SourceCache(tmp_path / 'cache', 1_000_000).get('item', 'revision-1') == b'private content'
    assert os.stat(cache.root).st_mode & 0o077 == 0
    assert all(p.stat().st_mode & 0o077 == 0 for p in cache.root.glob('*.data'))


def test_cache_evicts_least_recently_used_to_stay_within_disk_budget(tmp_path):
    block = os.statvfs(tmp_path).f_frsize or 1
    size = max(block + 1, 80_000)
    cache = SourceCache(tmp_path / 'cache', max(4 * block, 200_000))
    assert cache.put('one', '1', b'a' * size)
    assert cache.put('two', '1', b'b' * size)
    assert cache.get('one', '1') is not None
    assert cache.put('three', '1', b'c' * size)
    assert cache.get('one', '1') is not None
    assert cache.get('two', '1') is None
    assert cache.disk_bytes() <= cache.max_size


def test_oversized_entry_is_not_cached(tmp_path):
    cache = SourceCache(tmp_path / 'cache', 50_000)
    assert not cache.put('large', '1', b'x' * 60_000)
    assert cache.get('large', '1') is None


def test_lower_budget_evicts_old_entries_on_reopen(tmp_path):
    root = tmp_path / 'cache'
    block = os.statvfs(tmp_path).f_frsize or 1
    size = max(block + 1, 80_000)
    cache = SourceCache(root, max(10 * block, 1_000_000))
    assert cache.put('one', '1', b'a' * size)
    assert cache.put('two', '1', b'b' * size)
    assert cache.put('three', '1', b'c' * size)
    budget = max(3 * block, 200_000)
    smaller = SourceCache(root, budget)
    assert smaller.disk_bytes() <= budget
    assert smaller.get('one', '1') is None
    assert smaller.get('three', '1') == b'c' * size


def test_concurrent_cache_instances_keep_shared_index_consistent(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    root = tmp_path / 'cache'
    first, second = SourceCache(root, 1_000_000), SourceCache(root, 1_000_000)
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert all(pool.map(lambda pair: pair[0].put(pair[1], 'v', pair[1].encode()),
                            [(first, 'one'), (second, 'two')]))
    assert first.get('two', 'v') == b'two'
    assert second.get('one', 'v') == b'one'


def test_sharepoint_cache_rechecks_upstream_and_never_uses_changed_index(monkeypatch, tmp_path):
    import hashlib
    from docmem import sources

    cache = SourceCache(tmp_path / 'cache', 1_000_000)
    monkeypatch.setattr(sources, '_disk_cache', cache)
    state = {'version': 'one', 'text': 'old text', 'reads': 0}
    def version(index, revid):
        return {'drive_id': 'drive', 'item_id': 'item', 'version': state['version']}
    class Site:
        def revision_text(self, revid):
            state['reads'] += 1
            return state['text']
    monkeypatch.setattr(sources, '_bridge_version', version)
    monkeypatch.setattr(sources, '_mediawiki_site', lambda _: Site())
    title = 'SharePoint/example.sharepoint.com/file'
    digest = hashlib.sha256(b'old text').hexdigest()
    def read():
        return sources._mediawiki_markdown('http://localhost/w/index.php', 1, title, digest, 'wikiplain/2')[1]
    try:
        sources.clear_read_cache()
        assert read() == 'ok' and state['reads'] == 1
        sources.clear_read_cache()
        assert read() == 'ok' and state['reads'] == 1
        sources.force_next_query()
        sources.begin_query()
        assert read() == 'ok' and state['reads'] == 2
        sources.begin_query()
        state.update(version='two', text='new text')
        assert read() == 'changed' and state['reads'] == 3
    finally:
        sources.clear_read_cache()


def test_sharepoint_change_during_fetch_is_not_cached(monkeypatch, tmp_path):
    import pytest
    from docmem import sources

    cache = SourceCache(tmp_path / 'cache', 1_000_000)
    monkeypatch.setattr(sources, '_disk_cache', cache)
    versions = iter(['one', 'two'])
    monkeypatch.setattr(sources, '_bridge_version', lambda *a: {
        'drive_id': 'd', 'item_id': 'i', 'version': next(versions)})
    class Site:
        def revision_text(self, revid): return 'text'
    monkeypatch.setattr(sources, '_mediawiki_site', lambda _: Site())
    sources.clear_read_cache()
    try:
        with pytest.raises(sources.SourceUnavailable, match='changed while'):
            sources._mediawiki_markdown('http://localhost/w/index.php', 1,
                                        'SharePoint/example.sharepoint.com/file', None, 'wikiplain/2')
        assert not cache.index
    finally:
        sources.clear_read_cache()


def test_confluence_cache_checks_latest_version_each_query(monkeypatch, tmp_path):
    import hashlib
    from docmem import confluence, sources

    cache = SourceCache(tmp_path / 'cache', 1_000_000)
    monkeypatch.setattr(sources, '_disk_cache', cache)
    monkeypatch.setattr(confluence, 'base_url', lambda: 'https://confluence.example')
    state = {'version': 7, 'reads': 0}
    monkeypatch.setattr(confluence, 'get', lambda url: {'version': {'number': state['version']}})
    def page(page_id, version):
        state['reads'] += 1
        return {'storage': '<p>Some facts.</p>'}
    monkeypatch.setattr(confluence, 'page_version', page)
    digest = hashlib.sha256(b'<p>Some facts.</p>').hexdigest()
    def read():
        return sources._confluence_markdown('https://confluence.example', '1', 7, 'Title', digest, 'confluence/2')[1]
    try:
        sources.clear_read_cache()
        assert read() == 'ok' and state['reads'] == 1
        sources.clear_read_cache()
        assert read() == 'ok' and state['reads'] == 1
        state['version'] = 8
        sources.clear_read_cache()
        assert read() == 'changed' and state['reads'] == 2
        assert cache.get('confluence:https://confluence.example:1:confluence/2', '8') is not None
    finally:
        sources.clear_read_cache()


def test_loopback_bridge_502_is_retried_without_retrying_remote_502(monkeypatch):
    import io
    import urllib.error
    import pytest
    from docmem import sources

    calls = []
    def open_url(req, **kwargs):
        calls.append(req.full_url)
        if len(calls) == 1:
            raise urllib.error.HTTPError(req.full_url, 502, 'Bad Gateway', {}, None)
        return io.BytesIO(b'ok')
    monkeypatch.setattr(sources.urllib.request, 'urlopen', open_url)
    monkeypatch.setattr(sources.time, 'sleep', lambda _: None)
    assert sources.fetch('http://127.0.0.1:8000/test') == b'ok'
    assert len(calls) == 2
    calls.clear()
    with pytest.raises(urllib.error.HTTPError):
        sources.fetch('https://remote.example/test')
    assert len(calls) == 1
