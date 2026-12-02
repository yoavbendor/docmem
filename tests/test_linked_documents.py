import asyncio

from docmem.linked_documents import traverse


class Graph:
    async def get_graph_data(self):
        return ([('a', {'type': 'DocFile', 'name': 'file:///a', 'title': 'A'}),
                 ('b', {'type': 'DocFile', 'name': 'file:///b', 'title': 'B'}),
                 ('c', {'type': 'DocFile', 'name': 'file:///c', 'title': 'C'}),
                 ('p', {'type': 'DocPassage', 'name': 'file:///a', 'path': 'A › Scope', 'line': 3}),
                 ('s', {'type': 'DocSection'}),
                 ('tb', {'type': 'DocTarget', 'name': 'B', 'kind': 'wiki'}),
                 ('tc', {'type': 'DocTarget', 'name': 'C', 'kind': 'wiki'}),
                 ('ta', {'type': 'DocTarget', 'name': 'A', 'kind': 'wiki'}),
                 ('u', {'type': 'DocTarget', 'name': 'https://other.example/x', 'kind': 'url'})],
                [('p', 's', 'section', {}), ('s', 'a', 'doc', {}),
                 ('b', 'tb', 'is_target', {}), ('c', 'tc', 'is_target', {}),
                 ('a', 'ta', 'is_target', {}),
                 ('p', 'tb', 'links_to', {'anchor': 'Design'}),
                 ('b', 'tc', 'links_to', {}), ('c', 'ta', 'links_to', {}),
                 ('p', 'u', 'links_to', {})])


def test_traversal_preserves_direction_provenance_and_stops_cycles():
    result = asyncio.run(traverse(Graph(), 'file:///a'))
    assert [(d['uri'], d['distance']) for d in result['documents']] == [
        ('file:///a', 0), ('file:///b', 1), ('file:///c', 2)]
    assert len(result['links']) == 3
    assert result['links'][0]['source_path'] == 'A › Scope'
    assert result['links'][0]['anchor'] == 'Design'
    assert result['unresolved'][0]['target'] == 'https://other.example/x'


def test_incoming_and_both_do_not_duplicate_edges():
    incoming = asyncio.run(traverse(Graph(), 'file:///b', 'incoming'))
    assert [d['uri'] for d in incoming['documents']] == ['file:///b', 'file:///a', 'file:///c']
    both = asyncio.run(traverse(Graph(), 'file:///a', 'both'))
    assert len(both['documents']) == 3 and len(both['links']) == 3
