from pathlib import Path
from types import SimpleNamespace

from docmem import rebuild, sources


def test_rebuild_scans_local_document_and_indexes_under_lock(tmp_path, monkeypatch):
    path = tmp_path / 'item.arxml'
    path.write_text('<AUTOSAR><SHORT-NAME>First</SHORT-NAME></AUTOSAR>')
    db = tmp_path / 'db'
    db.mkdir()
    uri = path.as_uri()
    monkeypatch.setattr(rebuild.store, 'kb_', lambda: object())
    async def nodes(graph, kind, names):
        return [{'name': uri, 'title': path.name}]
    monkeypatch.setattr(rebuild.store, 'nodes_of', nodes)
    calls = []
    monkeypatch.setattr(rebuild.crawl, 'index_records', lambda records, args: calls.append(records) or {})
    args = SimpleNamespace(uri=uri, db=db, enrich=False)
    assert rebuild.rebuild(args) == (uri, None)
    assert any(r.get('text', '').find('First') >= 0 for r in calls[0])
    sources.clear_read_cache()


def test_derived_uri_resolves_original_revision():
    from docmem.docx_pdf import derived_uri
    version = {'drive_id': 'd', 'item_id': 'i', 'version': 'v'}
    uri = derived_uri('http://127.0.0.1:8000/w/index.php', 123, version, 'generation')
    assert rebuild.original_uri(uri) == 'http://127.0.0.1:8000/w/index.php?oldid=123'
    assert rebuild.original_uri(uri.replace('docmem-docx://', 'docmem-structured://')) == rebuild.original_uri(uri)


def test_bridge_docx_rebuild_prepares_fresh_artifact_before_indexing(tmp_path, monkeypatch):
    db = tmp_path / 'db'
    db.mkdir()
    uri = 'http://127.0.0.1:8000/w/index.php?oldid=2'
    title = 'SharePoint/team.sharepoint.com/path/design.docx'
    monkeypatch.setattr(rebuild.store, 'kb_', lambda: object())
    async def nodes(graph, kind, names):
        return [{'name': uri, 'title': title}]
    monkeypatch.setattr(rebuild.store, 'nodes_of', nodes)
    class Site:
        def __init__(self, api): pass
        def latest(self, names): return [{'title': title, 'revid': 2}]
        def info(self): return {'index': 'http://127.0.0.1:8000/w/index.php'}
    monkeypatch.setattr(rebuild.mediawiki, 'Site', Site)
    monkeypatch.setattr(sources, '_bridge_version', lambda *_: {'name': 'design.docx'})
    records = [{'uri': uri, 'sha256': 'source'}]
    monkeypatch.setattr(rebuild.scan_mediawiki, 'page_records', lambda *args: records)
    monkeypatch.setattr(rebuild.scan_mediawiki, 'check_read_back', lambda *args: None)
    operations = []
    def docx(*args, **kwargs):
        operations.append(('docx', kwargs))
        return 'docmem-docx://prepared'
    monkeypatch.setattr(rebuild.docx_pdf, 'index_docx', docx)
    monkeypatch.setattr(rebuild.docx_pdf, 'records_for', lambda *args: [])
    monkeypatch.setattr(rebuild.crawl, 'index_records', lambda *args: operations.append(('index', {})) or {})
    args = SimpleNamespace(uri=uri, db=db, enrich=False, vision_model='model')
    assert rebuild.rebuild(args) == (uri, 'docmem-docx://prepared')
    assert operations[0][1]['refresh'] is True and operations[0][1]['prepare_only'] is True
    assert operations[1][0] == 'index'
    assert operations[2][1]['prepared_uri'] == 'docmem-docx://prepared'


def test_bridge_short_link_uses_resolved_filename_for_refresh(tmp_path, monkeypatch):
    db = tmp_path / 'db'; db.mkdir()
    uri = 'http://127.0.0.1:8000/w/index.php?oldid=44'
    title = 'SharePoint/team.sharepoint.com/%3Aw%3A/s/team/opaque?e%3Daccess'
    monkeypatch.setattr(rebuild.store, 'kb_', lambda: object())
    async def nodes(*_): return [{'name': uri, 'title': title}]
    monkeypatch.setattr(rebuild.store, 'nodes_of', nodes)
    class Site:
        def __init__(self, api): pass
        def latest(self, names): return [{'title': title, 'revid': 44}]
        def info(self): return {'index': 'http://127.0.0.1:8000/w/index.php'}
    monkeypatch.setattr(rebuild.mediawiki, 'Site', Site)
    monkeypatch.setattr(sources, '_bridge_version', lambda *_: {'name': 'System Design.docx'})
    records = [{'uri': uri, 'sha256': 'source'}]
    monkeypatch.setattr(rebuild.scan_mediawiki, 'page_records', lambda *args: records)
    monkeypatch.setattr(rebuild.scan_mediawiki, 'check_read_back', lambda *args: None)
    calls = []
    monkeypatch.setattr(rebuild.docx_pdf, 'index_docx', lambda *args, **kw: calls.append(kw) or 'derived')
    monkeypatch.setattr(rebuild.docx_pdf, 'records_for', lambda *args: [])
    monkeypatch.setattr(rebuild.crawl, 'index_records', lambda *args: {})
    assert rebuild.rebuild(SimpleNamespace(uri=uri, db=db, enrich=False, vision_model='m')) == (uri, 'derived')
    assert calls[0]['refresh'] and calls[1]['prepared_uri'] == 'derived'


def test_direct_short_url_can_be_refreshed_without_prior_index(tmp_path, monkeypatch):
    db = tmp_path / 'db'; db.mkdir()
    link = 'https://team.sharepoint.com/:w:/s/team/opaque?e=access'
    title = 'SharePoint/team.sharepoint.com/%3Aw%3A/s/team/opaque?e%3Daccess'
    monkeypatch.setattr(rebuild.store, 'kb_', lambda: object())
    class Site:
        def __init__(self, api): pass
        def latest(self, names):
            assert names == [link]
            return [{'title': title, 'revid': 44}]
        def info(self): return {'index': 'http://127.0.0.1:8000/w/index.php'}
    monkeypatch.setattr(rebuild.mediawiki, 'Site', Site)
    monkeypatch.setattr(sources, '_bridge_version', lambda *_: {'name': 'System Design.docx'})
    records = [{'uri': 'http://127.0.0.1:8000/w/index.php?oldid=44', 'sha256': 'source'}]
    monkeypatch.setattr(rebuild.scan_mediawiki, 'page_records', lambda *args: records)
    monkeypatch.setattr(rebuild.scan_mediawiki, 'check_read_back', lambda *args: None)
    monkeypatch.setattr(rebuild.docx_pdf, 'index_docx', lambda *args, **kw: 'derived')
    monkeypatch.setattr(rebuild.docx_pdf, 'records_for', lambda *args: [])
    monkeypatch.setattr(rebuild.crawl, 'index_records', lambda *args: {})
    assert rebuild.rebuild(SimpleNamespace(uri=link, db=db, enrich=False, vision_model='m')) == (records[0]['uri'], 'derived')
