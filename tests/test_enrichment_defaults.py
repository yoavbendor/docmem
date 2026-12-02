from docmem import index


def test_index_enrichment_is_default_and_can_be_disabled(tmp_path):
    parser = index.parser()
    assert parser.parse_args(['--db', str(tmp_path)]).enrich is True
    assert parser.parse_args(['--db', str(tmp_path), '--no-enrich']).enrich is False
    assert parser.parse_args(['--db', str(tmp_path), '--enrich']).enrich is True
