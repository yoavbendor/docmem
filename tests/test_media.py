import pytest

from docmem.media import resolve


def test_visio_assets_include_original_and_preview():
    class Site:
        def latest(self, titles):
            return [{'title': titles[0], 'revid': 42,
                     'wikitext': '[[File:Diagram - page 1.png|thumb|Page 1]]'}]

        def call(self, params):
            assert params['titles'] == 'File:Diagram.vsdx|File:Diagram - page 1.png'
            return {'query': {'pages': [
                {'title': 'File:Diagram.vsdx', 'imageinfo': [{'url': 'http://localhost/original'}]},
                {'title': 'File:Diagram - page 1.png', 'imageinfo': [{'url': 'http://localhost/preview'}]},
            ]}}

        def info(self):
            return {'server': 'http://localhost'}

        def revision_uri(self, revid):
            return f'http://localhost/w/index.php?oldid={revid}'

    result = resolve(Site(), 'File:Diagram.vsdx')
    assert result['revision_uri'].endswith('oldid=42')
    assert result['original']['url'].endswith('/original')
    assert result['preview']['url'].endswith('/preview')


def test_visio_assets_require_a_preview():
    class Site:
        def latest(self, titles):
            return [{'title': titles[0], 'revid': 1, 'wikitext': 'No preview'}]

    with pytest.raises(ValueError, match='no published PNG'):
        resolve(Site(), 'File:Diagram.vsdx')
