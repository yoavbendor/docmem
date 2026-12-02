import asyncio
import sqlite3

from docmem import documents, store


def test_docx_queue_filters_status_and_encoded_names(tmp_path):
    path = tmp_path / 'crawl_queue.sqlite3'
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE sources (key TEXT, kind TEXT, source TEXT, depth INTEGER, status TEXT, error TEXT, sequence INTEGER)')
        db.executemany('INSERT INTO sources VALUES (?, ?, ?, ?, ?, ?, ?)', [
            ('a', 'bridge', 'SharePoint/example.com/a.docx%3Fweb%3D1', 2, 'failed', 'not found', 2),
            ('b', 'bridge', 'https://example.com/b.docx', 1, 'pending', '', 1),
            ('c', 'bridge', 'https://example.com/c.pdf', 1, 'failed', 'error', 3),
            ('d', 'bridge', 'https://example.com/_layouts/15/Doc.aspx?file=Design.docx', 1, 'failed', 'error', 4),
            ('e', 'bridge', 'https://example.com/search.aspx?q=Design.docx', 1, 'failed', 'error', 5),
        ])
    failed = documents.queued_docx(tmp_path, 'failed')
    assert [r['key'] for r in failed] == ['a', 'd']
    assert failed[0]['error'] == 'not found'
    assert [r['key'] for r in documents.queued_docx(tmp_path, 'all')] == ['b', 'a', 'd']


def test_docx_list_pairs_original_revision_with_extraction():
    from docmem.docx_pdf import derived_uri

    index = 'http://127.0.0.1:8000/w/index.php'
    uri = derived_uri(index, 12, {'drive_id': 'd', 'item_id': 'i', 'version': 'v1'})

    class Graph:
        async def get_filtered_graph_data(self, filters, include_edges):
            return ([('a', {'name': f'{index}?oldid=12',
                            'title': 'SharePoint/team.sharepoint.com/path/design.docx'}),
                     ('b', {'name': uri, 'title': 'design.docx (PDF extraction)'}),
                     ('c', {'name': 'file:///report.docx', 'title': 'report.docx'}),
                     ('d', {'name': 'other', 'title': 'design.pdf'})], [])

    result = asyncio.run(documents.docx_list(Graph()))
    assert len(result) == 2
    assert next(r for r in result if r['uri'].endswith('oldid=12'))['extraction_uris'] == [uri]
    assert next(r for r in result if r['uri'].startswith('file:'))['extraction_uris'] == []


def test_visio_list_keeps_all_indexed_revisions():
    class Graph:
        async def get_filtered_graph_data(self, filters, include_edges):
            if filters[0]['type'] == ['DocSection']:
                return ([('s', {'name': 'uri-1', 'path': 'File:A.vsdx › AI-generated description'})], [])
            return ([('a', {'name': 'uri-1', 'title': 'File:A.vsdx'}),
                     ('b', {'name': 'uri-2', 'title': 'File:A.vsdx'}),
                     ('c', {'name': 'uri-3', 'title': 'File:A.png'})], [])

    result = asyncio.run(documents.visio_list(Graph()))
    assert [item['uri'] for item in result] == ['uri-1', 'uri-2']
    assert [item['description_uri'] for item in result] == ['uri-1', None]


def test_visio_list_reports_current_assets_and_changes(monkeypatch):
    class Graph:
        async def get_filtered_graph_data(self, filters, include_edges):
            if filters[0]['type'] == ['DocSection']:
                return ([], [])
            return ([('a', {'name': 'old-revision', 'title': 'File:A.vsdx'})], [])

    monkeypatch.setattr(documents.media, 'resolve', lambda site, title: {
        'revision_uri': 'new-revision', 'page_url': 'page',
        'preview': {'url': 'image'}, 'original': {'url': 'original'}})
    result = asyncio.run(documents.visio_list(Graph(), object()))
    assert result[0]['image_uri'] == 'image'
    assert result[0]['media_status'] == 'text_revision_changed'


def test_document_orders_passages_and_does_not_expose_changed_text(monkeypatch):
    async def nodes_of(graph, kind, uris):
        if kind == 'DocFile':
            return [{'title': 'File:A.vsdx'}]
        return [{'name': 'uri', 'offset': 4, 'path': 'Connections'},
                {'name': 'uri', 'offset': 1, 'path': 'Description'}]

    def read_hits(hits, context, max_bytes):
        assert [h['offset'] for h in hits] == [1, 4]
        return [{**hits[0], 'status': 'changed', 'text': 'unsafe'},
                {**hits[1], 'status': 'ok', 'text': 'verified'}]

    monkeypatch.setattr(store, 'nodes_of', nodes_of)
    monkeypatch.setattr(documents.ask, 'read_hits', read_hits)
    result = asyncio.run(documents.document(object(), 'uri'))
    assert [p['text'] for p in result['passages']] == ['', 'verified']
    assert result['passages'][0]['status'] == 'changed'
