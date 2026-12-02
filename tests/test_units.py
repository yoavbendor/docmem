import hashlib
import json

from docmem.units import split_units, vision_ranges


def hit(text, offset=0, path='Document › Worksheet', status='ok'):
    return {'uri': 'file:///source', 'text': text, 'offset': offset, 'length': len(text.encode()),
            'path': path, 'status': status}


def test_row_units_preserve_unicode_offsets_and_structured_cells():
    row = json.dumps({'worksheet': 'מכונית', 'row': 7,
                      'cells': [{'column': 'C', 'inferred_header': 'Port', 'value': 'P1'}]}, ensure_ascii=False)
    text = 'Intro α\n\n' + row + '\n\nTrailing'
    units = split_units(hit(text, 21))
    assert [u['kind'] for u in units] == ['paragraph', 'table_row', 'paragraph']
    u = units[1]
    assert u['offset'] == 21 + len('Intro α\n\n'.encode())
    assert u['sha256'] == hashlib.sha256(row.encode()).hexdigest()
    assert u['data']['cells'][0]['value'] == 'P1'
    assert u['unit_id'] == split_units(hit(text, 21))[1]['unit_id']


def test_figure_descriptions_are_marked_generated_across_nested_headings():
    raw = ('## Page 1\n\nOriginal source\n\n### Visual content — page 1 (vision)\n\n'
           '![figure](p.png)\n\n### Components\n\nECU inferred\n\n## Page 2\n\nSource text\n').encode()
    ranges = vision_ranges(raw)
    start = raw.index(b'ECU inferred')
    end = raw.index(b'Source text')
    assert split_units(hit('ECU inferred', start), ranges)[0]['origin'] == 'generated_vision'
    assert split_units(hit('Source text', end), ranges)[0]['origin'] == 'source_extraction'


def test_changed_passages_do_not_expose_text():
    result = split_units(hit('not safe to expose', status='changed'))
    assert result[0]['status'] == 'changed' and 'text' not in result[0]


def test_select_sheet_uses_exact_explicit_scope():
    from docmem.units import select_sheet
    items = [
        {'path': 'Worksheet VAR1 (B1)', 'kind': 'paragraph'},
        {'path': 'Worksheet VAR1 (B1)', 'data': {'worksheet': 'VAR1 (B1)', 'row': 2}},
        {'path': 'Worksheet VAR1 (B2)', 'data': {'worksheet': 'VAR1 (B2)', 'row': 2}},
        {'path': 'Worksheet Shared', 'data': {'worksheet': 'Shared', 'row': 2}},
    ]
    selected = select_sheet(items, 'VAR1 (B1)')
    assert selected == items[:2]
    assert select_sheet(items, 'VAR1') == []
