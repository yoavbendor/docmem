from docmem.identifiers import mentions


def test_identifiers_preserve_utf8_offsets_and_normalize_spaces():
    text = 'מערכת SY2211002, AS 7000218 and ITM000796; CAB001038 / CAM000064.'
    data = text.encode()
    rows = mentions(text)
    assert [r['target'] for r in rows] == ['SY2211002', 'AS7000218', 'ITM000796', 'CAB001038', 'CAM000064']
    assert all(data[r['offset']:r['offset'] + r['length']].decode() == r['anchor'] for r in rows)


def test_identifiers_do_not_match_inside_words():
    assert mentions('XAS7000218 AS7000218X system and as7000218') == []
