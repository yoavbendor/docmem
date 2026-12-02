import hashlib
import io
import zipfile
from types import SimpleNamespace

from docmem import docx_pdf, sources
from docmem.source_cache import SourceCache


INDEX = 'http://127.0.0.1:8000/w/index.php'
TITLE = 'SharePoint/team.sharepoint.com/sites/group/design.docx'
UPSTREAM = {'source': 'sharepoint', 'drive_id': 'drive', 'item_id': 'item', 'version': 'v1'}


def archive(markdown=b'## Page 1\n\nIT123 sensor\n'):
    output = io.BytesIO()
    with zipfile.ZipFile(output, 'w') as z:
        z.writestr('document.md', markdown)
        z.writestr('document.pdf', b'%PDF-test')
        z.writestr('document_figures/document_page_0001.png', b'png')
    return output.getvalue()


def test_docx_identity_and_version_checked_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(sources, '_disk_cache', SourceCache(tmp_path / 'cache', 1000000))
    monkeypatch.setattr(sources, '_bridge_version', lambda index, oldid: UPSTREAM)
    uri = docx_pdf.derived_uri(INDEX, 42, UPSTREAM)
    assert docx_pdf.is_docx(TITLE)
    assert docx_pdf.is_docx('SharePoint/team.sharepoint.com/sites/group/_layouts/15/Doc.aspx?file=design.docx')
    assert not docx_pdf.is_docx(TITLE + '.pdf')
    data = b'## Page 1\n\nIT123 sensor\n'
    assert sources._disk_cache.put('docx:' + uri, 'v1', archive(data))
    checksum = hashlib.sha256(data).hexdigest()
    assert sources.read_span(uri, 0, len(data), checksum, doc_sha256=checksum) == (data.decode(), 'ok')
    sources.clear_read_cache()
    monkeypatch.setattr(sources, '_bridge_version', lambda index, oldid: {**UPSTREAM, 'version': 'v2'})
    assert sources.read_span(uri, 0, len(data), checksum, doc_sha256=checksum) == ('', 'changed')
    sources.clear_read_cache()
    monkeypatch.setattr(sources, '_bridge_version', lambda index, oldid: UPSTREAM)
    assert sources.read_span(uri, 0, len(data), checksum, doc_sha256='wrong') == ('', 'changed')
    sources.clear_read_cache()
    monkeypatch.setattr(sources, '_disk_cache', SourceCache(tmp_path / 'other-cache', 1000000))
    assert sources.read_span(uri, 0, len(data), checksum, doc_sha256=checksum) == ('', 'missing')


def test_index_uses_cached_artifact_and_identifier_links(tmp_path, monkeypatch):
    from docmem import crawl
    cache = SourceCache(tmp_path / 'cache', 1000000)
    monkeypatch.setattr(sources, '_disk_cache', cache)
    monkeypatch.setattr(sources, '_bridge_version', lambda index, oldid: UPSTREAM)
    uri = docx_pdf.derived_uri(INDEX, 42, UPSTREAM)
    assert cache.put('docx:' + uri, 'v1', archive())
    monkeypatch.setattr(docx_pdf, 'extract_pdf', lambda *args: (_ for _ in ()).throw(AssertionError('re-extracted')))
    records = []
    monkeypatch.setattr(crawl, 'index_records', lambda rows, args: records.extend(rows))
    args = SimpleNamespace(vision_model='model', enrich=False)
    assert docx_pdf.index_docx(INDEX, 42, TITLE, args) == uri
    assert any(r.get('target') == 'IT123' and r.get('kind') == 'id' for r in records)
    assert any(r.get('type') == 'passage' and 'sensor' in r.get('text', '') for r in records)
    sources.clear_read_cache()


def test_refresh_rebuilds_docx_without_overwriting_cached_previous_artifact(tmp_path, monkeypatch):
    from docmem import crawl
    cache = SourceCache(tmp_path / 'cache', 1000000)
    monkeypatch.setattr(sources, '_disk_cache', cache)
    monkeypatch.setattr(sources, '_bridge_version', lambda *args: UPSTREAM)
    old_uri = docx_pdf.derived_uri(INDEX, 42, UPSTREAM)
    old_archive = archive(b'old description')
    new_archive = archive(b'new description')
    assert cache.put('docx:' + old_uri, 'v1', old_archive)
    calls = []
    monkeypatch.setattr(docx_pdf, 'extract_pdf', lambda *args: calls.append(True) or new_archive)
    monkeypatch.setattr(crawl, 'index_records', lambda *args: {})
    args = SimpleNamespace(vision_model='model', enrich=False)
    new_uri = docx_pdf.index_docx(INDEX, 42, TITLE, args, refresh=True)
    assert calls == [True] and new_uri != old_uri
    assert cache.get('docx:' + old_uri, 'v1') == old_archive
    assert cache.get('docx:' + new_uri, 'v1') == new_archive
    assert docx_pdf.read_markdown(new_uri)[0] == b'new description'
    sources.clear_read_cache()


def test_short_link_preserves_access_parameter_and_uses_resolved_name():
    title = 'SharePoint/team.sharepoint.com/%3Aw%3A/s/team/opaque?e%3Dsecret'
    assert not docx_pdf.is_docx(title)
    assert docx_pdf.is_docx(title, {'name': 'System Design.docx'})
    assert sources._sharepoint_source(title).endswith('?e=secret')
    assert 'e=' not in sources._sharepoint_identity(title)


def test_candidates_include_opaque_word_links_by_resolved_metadata(monkeypatch):
    import asyncio
    class Graph:
        async def get_filtered_graph_data(self, filters, include_edges):
            return ([('a', {'name': INDEX + '?oldid=44',
                            'title': 'SharePoint/team.sharepoint.com/%3Aw%3A/s/team/opaque?e%3Daccess'}),
                     ('b', {'name': INDEX + '?oldid=45',
                            'title': 'SharePoint/team.sharepoint.com/%3Aw%3A/s/team/other'})], [])
    monkeypatch.setattr(sources, '_bridge_version', lambda index, revid: {'name': 'document.docx' if revid == 44 else 'old.doc'})
    result = asyncio.run(docx_pdf.candidates(Graph()))
    assert [item['name'] for item in result] == [INDEX + '?oldid=44']


def test_extract_pdf_packages_text_tables_images_and_descriptions(tmp_path, monkeypatch):
    import pymupdf
    from docmem import vision

    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_text((72, 72), 'ECU Alpha IT123')
    page.insert_link({'kind': pymupdf.LINK_URI, 'from': pymupdf.Rect(72, 60, 200, 80),
                      'uri': 'https://team.sharepoint.com/sites/av/design.docx'})
    page.draw_line((72, 120), (300, 120))
    content = pdf.tobytes()
    pdf.close()
    monkeypatch.setattr(sources, 'fetch', lambda url: content)
    monkeypatch.setattr(sources, '_bridge_version', lambda *args: UPSTREAM)
    class Chat:
        def complete_with_image(self, system, user, image_path, max_tokens):
            assert image_path.read_bytes().startswith(b'\x89PNG')
            return '### Components\nECU Alpha IT123'
    monkeypatch.setattr(vision, 'build_vision_chat', lambda **kwargs: Chat())
    result = docx_pdf.extract_pdf(INDEX, 42, TITLE, UPSTREAM, 'model')
    with zipfile.ZipFile(io.BytesIO(result)) as z:
        markdown = z.read('document.md').decode()
        assert 'ECU Alpha IT123' in markdown
        assert '### Visual content — page 1 (vision)' in markdown
        assert 'document_figures/document_page_0001.png' in markdown
        assert 'https://team.sharepoint.com/sites/av/design.docx' in markdown
        assert z.read('document.pdf') == content
        assert z.read('document_figures/document_page_0001.png').startswith(b'\x89PNG')


def test_sharepoint_link_is_a_graph_edge_to_the_target_identity():
    from docmem import index, store
    DocFile, _, _, *_ = store.models()
    source = DocFile(name='docmem-docx://source', key=store.key('file', 'source'),
                     title='source', sha256='hash', size=1, mtime=0)
    target_url = 'https://team.sharepoint.com/sites/av/design.docx'
    link = {'kind': 'url', 'target': target_url, 'anchor': 'Design', 'offset': 0}
    nodes, edges = index.plan_links({'uri': source.name, 'title': source.title}, source, [], [link], index.Stats())
    target = store.target('url', target_url)
    assert any(str(n.id) == str(target.id) for n in nodes)
    assert any(src == str(source.id) and dst == str(target.id) and rel == 'links_to'
               for src, dst, rel, _ in edges)
    destination = DocFile(name='destination', key=store.key('file', 'destination'),
                          title='destination', sha256='hash', size=1, mtime=0)
    _, dest_edges = index.plan_links({'uri': 'destination', 'title': 'destination', 'url': target_url},
                                     destination, [], [], index.Stats())
    assert any(src == str(destination.id) and dst == str(target.id) and rel == 'is_target'
               for src, dst, rel, _ in dest_edges)
