import asyncio

import pytest

from docmem import sources, topology, store
from docmem.source_cache import SourceCache


def test_topology_reads_source_and_reuses_versioned_extraction(tmp_path, monkeypatch):
    graph = object(); uri = 'http://127.0.0.1:8000/w/index.php?oldid=9'
    async def nodes(*args): return [{'name': uri, 'title': 'File:Design.vsdx'}]
    monkeypatch.setattr(store, 'nodes_of', nodes)
    info = {'revision_uri': uri, 'original': {'url': 'http://127.0.0.1:8000/original'},
            'preview': {'url': 'http://127.0.0.1:8000/preview'}, 'preview_page': 1}
    monkeypatch.setattr(topology.media, 'resolve', lambda *args: info)
    monkeypatch.setattr(sources, 'fetch', lambda *args: b'visio-content')
    monkeypatch.setattr(sources, '_disk_cache', SourceCache(tmp_path / 'cache', 1000000))
    calls = []
    monkeypatch.setattr(topology, 'extract_topology', lambda data: calls.append(data) or
                        {'diagram': {'source': 'temporary', 'pages': [{'edges': [], 'inferred_edges': []}]}, 'geometry': []})
    first = asyncio.run(topology.topology(graph, uri, object()))
    second = asyncio.run(topology.topology(graph, uri, object()))
    assert len(calls) == 1 and first == second
    assert first['diagram']['source'] == uri and first['preview_page'] == 1
    assert len(first['original_sha256']) == 64
    monkeypatch.setattr(topology.media, 'resolve', lambda *args: {**info, 'revision_uri': 'different'})
    with pytest.raises(sources.SourceUnavailable, match='differs'):
        asyncio.run(topology.topology(graph, uri, object()))
