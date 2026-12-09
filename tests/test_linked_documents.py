import asyncio

from docmem import linked_documents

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


def test_export_preserves_explicit_fragment_and_resolves_unique_heading(monkeypatch):
    class IndexedGraph:
        nodes = {
            "a": {"type": "DocFile", "name": "file:///a", "title": "A"},
            "b": {"type": "DocFile", "name": "file:///b", "title": "B"},
            "p": {"type": "DocPassage", "path": "A › Scope", "line": 3},
            "s": {"type": "DocSection", "path": "A › Scope", "line": 2},
            "h": {"type": "DocSection", "path": "B › Wiring diagram", "line": 4},
            "t": {"type": "DocTarget", "kind": "wiki", "name": "B"},
            "u": {"type": "DocTarget", "kind": "url", "name": "https://example.test/"},
            "i": {"type": "DocTarget", "kind": "id", "name": "CAB-123"},
        }
        rows = [
            ("s", "a", "doc", {}), ("h", "b", "doc", {}), ("p", "s", "section", {}),
            ("p", "t", "links_to", {"anchor": "diagram", "fragment": "Wiring_diagram"}),
            ("p", "u", "links_to", {"fragment": "Missing"}), ("p", "i", "links_to", {}),
            ("b", "t", "is_target", {}),
        ]

        async def get_nodes(self, ids):
            return [{"id": i, **self.nodes[i]} for i in ids]

        def edges(self, *, rels, src=None, dst=None, src_type=None):
            return [r for r in self.rows if r[2] in rels
                    and (src is None or r[0] in src) and (dst is None or r[1] in dst)
                    and (src_type is None or self.nodes[r[0]]["type"] == src_type)]

    async def selected(graph, kind, uris):
        return [{"id": i, **n} for i, n in graph.nodes.items() if n["type"] == kind and n["name"] in uris]

    monkeypatch.setattr(linked_documents.store, "nodes_of", selected)
    result = asyncio.run(linked_documents.export_links(IndexedGraph(), ["file:///a", "file:///gone"]))
    assert result["missing_documents"] == ["file:///gone"]
    assert len(result["links"]) == 2
    link = next(row for row in result["links"] if row["status"] == "resolved")
    assert link["fragment"] == "Wiring_diagram" and link["source_section_id"] == "s"
    target = link["destinations"][0]
    assert target["section_status"] == "resolved"
    assert target["section_candidates"][0]["section_id"] == "h"
    assert not target["in_export"]
