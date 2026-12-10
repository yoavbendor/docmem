from openpyxl import Workbook

from docmem import sources, structured


def test_excel_preserves_all_sheets_rows_column_context_and_links(tmp_path):
    path = tmp_path / 'matrix.xlsx'
    book = Workbook()
    ws = book.active
    ws.title = 'VAR1 B1'
    ws.append(['System design'])
    ws.append(['Device', 'Port', 'VLAN'])
    ws.append(['ECU', 'P1', 123])
    ws['A3'].hyperlink = 'https://example.com/ecu'
    ws['D3'] = '=C3'
    ws2 = book.create_sheet('VAR2 B2')
    ws2.append(['Device', 'Port'])
    ws2.append(['SW', 'P2'])
    book.save(path)
    book.close()
    recs = structured.records(path)
    text = '\n'.join(r['text'] for r in recs if r['type'] == 'passage')
    worksheet_paths = {tuple(r['path']) for r in recs if r['type'] == 'passage'}
    assert 'System design' in text
    assert {('Worksheet VAR1 B1',), ('Worksheet VAR2 B2',)} <= worksheet_paths
    assert '| Row | A — Device | B — Port | C — VLAN | D |' in text
    assert '| 3 | ECU<br>Link: https://example.com/ecu | P1 | 123 | Formula: =C3 |' in text
    doc = recs[0]
    passage = next(r for r in recs if r['type'] == 'passage')
    result = sources.read_span(doc['uri'], passage['offset'], passage['length'], passage['sha256'],
                               extractor=doc['extractor'], doc_sha256=doc['sha256'])
    assert result == (passage['text'], 'ok')
    path.write_bytes(b'changed')
    sources.clear_read_cache()
    assert sources.read_span(doc['uri'], passage['offset'], passage['length'], passage['sha256'],
                             extractor=doc['extractor'], doc_sha256=doc['sha256'])[1] == 'changed'


def test_arxml_records_namespaced_elements_attributes_and_sibling_identity(tmp_path):
    path = tmp_path / 'system.arxml'
    path.write_text('<AUTOSAR xmlns="urn:autosar"><PACKAGES><PACKAGE ID="a"><SHORT-NAME>A</SHORT-NAME>'
                    '<REF DEST="PART">/A</REF><REF DEST="PART">/B</REF></PACKAGE></PACKAGES></AUTOSAR>')
    recs = structured.records(path)
    text = '\n'.join(r['text'] for r in recs if r['type'] == 'passage')
    assert '{urn:autosar}REF[1]' in text and '{urn:autosar}REF[2]' in text
    assert '"DEST": "PART"' in text and '"text": "/B"' in text
    doc = recs[0]
    p = next(r for r in recs if r['type'] == 'passage')
    assert sources.read_span(doc['uri'], p['offset'], p['length'], p['sha256'],
                             extractor=doc['extractor'], doc_sha256=doc['sha256']) == (p['text'], 'ok')


def test_bridge_rows_include_source_coordinates_formulas_and_sheets():
    import json
    raw = json.dumps({'sheets': [
        {'name': 'VAR1', 'visibility': 'Visible', 'address': "'VAR1'!C4:D5",
         'values': [['Port', 'IP'], ['P1', '10.0.0.1']],
         'formulas': [['Port', 'IP'], ['=A1', '10.0.0.1']]},
        {'name': 'VAR2', 'visibility': 'Hidden', 'address': "'VAR2'!A1:B2",
         'values': [['Sensor', 'Type'], ['CAM1', 'camera']], 'formulas': []},
    ]}).encode()
    out = structured.bridge_excel_markdown(raw)
    assert 'Worksheet VAR1' in out and 'Worksheet VAR2' in out
    assert '| Row | C — Port | D — IP |' in out
    assert '| 5 | P1<br>Formula: =A1 | 10.0.0.1 |' in out
    assert 'Worksheet visibility: Hidden' in out


def test_excel_markdown_tables_escape_cell_delimiters_and_keep_multiline_values():
    import json

    raw = json.dumps({'sheets': [{
        'name': 'Values', 'visibility': 'Visible', 'address': 'A1:B2',
        'values': [['Name', 'Value'], ['switch|one', 'line 1\nline 2']],
    }]}).encode()
    out = structured.bridge_excel_markdown(raw)
    assert '| Row | A — Name | B — Value |' in out
    assert '| 1 | Name' not in out  # the header row is the table header, not a repeated body row
    assert r'switch\|one' in out and 'line 1<br>line 2' in out


def test_bridge_cache_revalidates_and_reuses_source(tmp_path, monkeypatch):
    import hashlib
    import json
    from docmem.docx_pdf import derived_uri
    from docmem.source_cache import SourceCache
    upstream = {'source': 'sharepoint', 'drive_id': 'drive', 'item_id': 'item', 'version': 'v1'}
    uri = derived_uri('http://127.0.0.1:8000/w/index.php', 42, upstream).replace('docmem-docx://', 'docmem-structured://')
    data = json.dumps({'sheets': [{'name': 'A', 'address': 'A1:B2',
                                   'values': [['Port', 'Type'], ['A', 'CAN']]}]}).encode()
    monkeypatch.setattr(sources, '_disk_cache', SourceCache(tmp_path / 'cache', 1000000))
    monkeypatch.setattr(sources, '_bridge_version', lambda *args: upstream)
    calls = []
    monkeypatch.setattr(sources, 'fetch', lambda url: calls.append(url) or data)
    digest = hashlib.sha256(data).hexdigest()
    md, status = structured.read_bridge(uri, digest, structured.BRIDGE_EXCEL)
    assert status == 'ok' and b'CAN' in md and len(calls) == 1
    structured.read_bridge.cache_clear()
    assert structured.read_bridge(uri, digest, structured.BRIDGE_EXCEL)[1] == 'ok' and len(calls) == 1
    structured.read_bridge.cache_clear()
    monkeypatch.setattr(sources, '_bridge_version', lambda *args: {**upstream, 'version': 'v2'})
    assert structured.read_bridge(uri, digest, structured.BRIDGE_EXCEL)[1] == 'changed'
    structured.read_bridge.cache_clear()


def test_bridge_refresh_fetches_again_and_keeps_prior_cache(tmp_path, monkeypatch):
    import json
    from docmem.docx_pdf import derived_uri
    from docmem.source_cache import SourceCache
    upstream = {'source': 'sharepoint', 'drive_id': 'd', 'item_id': 'i', 'version': 'v1'}
    index = 'http://127.0.0.1:8000/w/index.php'
    cache = SourceCache(tmp_path / 'cache', 1000000)
    monkeypatch.setattr(sources, '_disk_cache', cache)
    monkeypatch.setattr(sources, '_bridge_version', lambda *args: upstream)
    old = json.dumps({'sheets': [{'name': 'old', 'address': 'A1:B1', 'values': [['A', 'B']]}]}).encode()
    new = json.dumps({'sheets': [{'name': 'new', 'address': 'A1:B1', 'values': [['C', 'D']]}]}).encode()
    base = derived_uri(index, 42, upstream).replace('docmem-docx://', 'docmem-structured://')
    assert cache.put('structured:' + base, 'v1', old)
    calls = []
    monkeypatch.setattr(sources, 'fetch', lambda url: calls.append(url) or new)
    rows = structured.bridge_records(index, 42, 'SharePoint/team.sharepoint.com/path/workbook.xlsx', refresh=True)
    uri = rows[0]['uri']
    assert len(calls) == 1 and uri != base
    assert cache.get('structured:' + base, 'v1') == old
    assert cache.get('structured:' + uri, 'v1') == new
    assert any('Worksheet new' in str(row) for row in rows)
    sources.clear_read_cache()


def test_csv_rows_name_cells_by_header_and_read_back(tmp_path):
    path = tmp_path / 'oresat0' / 'cards.csv'
    path.parent.mkdir()
    path.write_text('name,node_id,processor\nc3,0x1,octavo\nbattery_1,0x4,stm32\n')
    recs = structured.records(path)
    doc = recs[0]
    assert doc['title'] == 'oresat0/cards.csv' and doc['extractor'] == structured.CSV
    text = '\n'.join(r['text'] for r in recs if r['type'] == 'passage')
    assert '"value": "battery_1", "header": "name"' in text and '"row": 3' in text
    assert {tuple(r['path']) for r in recs if r['type'] == 'passage'} == {('Rows of oresat0/cards.csv',)}
    p = next(r for r in recs if r['type'] == 'passage')
    assert sources.read_span(doc['uri'], p['offset'], p['length'], p['sha256'],
                             extractor=doc['extractor'], doc_sha256=doc['sha256']) == (p['text'], 'ok')
