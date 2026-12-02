import asyncio
import hashlib

import pytest

from docmem import kb, relationships, sources, store, units
from test_kb import FakeEmbedder


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def corpus(tmp_path):
    graph = kb.KB(tmp_path / 'db', FakeEmbedder())
    file = tmp_path / 'source.md'
    raw = 'AS1234 connects to IT5678.\n'.encode()
    file.write_bytes(raw)
    uri = file.as_uri()
    DocFile, DocSection, DocPassage, *_ = store.models()
    doc = DocFile(name=uri, key=store.key('file', uri), title='source.md',
                  sha256=hashlib.sha256(raw).hexdigest(), size=len(raw), mtime=0)
    sec = DocSection(name=uri, key='section', path='source.md', level=0, offset=0,
                     length=len(raw), line=1, doc=doc)
    pas = DocPassage(name=uri, key='passage', path='source.md', offset=0, length=len(raw),
                     line=1, end_line=2, sha256=hashlib.sha256(raw).hexdigest(),
                     section_offset=0, section_length=len(raw), section=sec)
    left, right = store.target('id', 'AS1234'), store.target('id', 'IT5678')
    run(graph.add_data_points([pas, left, right], graph_only=True))
    sources.clear_read_cache()
    source = run(units.document_units(graph, uri))
    return graph, file, uri, str(left.id), str(right.id), source['units'][0]['unit_id']


def test_proposals_and_votes_keep_evidence_and_deduplicate(corpus):
    graph, file, uri, left, right, unit = corpus
    claim = run(relationships.propose(graph, left, 'connected_to', right, 'SYS-A B0', False, 'agent-1', uri, unit))
    assert len(graph.edges(rel_prefix='agent_assertion:', src=[left], dst=[right])) == 1
    assert not graph.edges(rel_prefix='agent_assertion:', src=[right], dst=[left])
    assert claim == run(relationships.propose(graph, left, 'connected_to', right, 'SYS-A B0', False, 'agent-1', uri, unit))
    run(relationships.vote(graph, claim, 'agent-1', 'support', uri, unit, 'additional rationale'))
    run(relationships.vote(graph, claim, 'agent-2', 'support', uri, unit))
    run(relationships.vote(graph, claim, 'agent-2', 'dispute', uri, unit, 'different interpretation'))
    result = run(relationships.list_assertions(graph, right))
    assert len(result) == 1 and result[0]['status'] == 'candidate'
    assert result[0]['support_agents'] == 2 and result[0]['support_sources'] == 1
    assert result[0]['dispute_agents'] == 1 and len(result[0]['evidence']) == 4
    assert all(item['evidence_status'] == 'ok' for item in result[0]['evidence'])
    file.write_text('AS1234 connects to IT5678.\nChanged elsewhere.')
    sources.clear_read_cache()
    result = run(relationships.list_assertions(graph, right))
    assert result[0]['support_agents'] == 0 and result[0]['dispute_agents'] == 0
    assert all(item['evidence_status'] == 'changed' for item in result[0]['evidence'])


def test_bidirectional_identity_and_endpoint_validation(corpus):
    graph, file, uri, left, right, unit = corpus
    claim = run(relationships.propose(graph, left, 'related_to', right, '', True, 'agent', uri, unit))
    assert len(graph.edges(rel_prefix='agent_assertion:', src=[left], dst=[right])) == 1
    assert len(graph.edges(rel_prefix='agent_assertion:', src=[right], dst=[left])) == 1
    assert claim == run(relationships.propose(graph, right, 'related_to', left, '', True, 'agent', uri, unit))
    assert len(run(relationships.list_assertions(graph, left))) == 1
    assert len(run(relationships.list_assertions(graph, right))) == 1
    with pytest.raises(ValueError, match='endpoints'):
        run(relationships.propose(graph, left, 'related_to', 'missing', '', False, 'agent', uri, unit))
    with pytest.raises(ValueError, match='unit'):
        run(relationships.vote(graph, claim, 'agent', 'support', uri, 'unknown'))
    run(graph.delete_nodes([right]))
    assert run(relationships.list_assertions(graph, left))[0]['status'] == 'orphaned'


def test_sharepoint_alias_and_derived_artifact_are_one_source(monkeypatch):
    from docmem.docx_pdf import derived_uri
    meta = {'drive_id': 'drive', 'item_id': 'item', 'version': 'v1'}
    monkeypatch.setattr(sources, '_bridge_version', lambda *args: meta)
    index = 'http://127.0.0.1:8000/w/index.php'
    original = index + '?oldid=42'
    derived = derived_uri(index, 42, meta, 'other-generation')
    title = 'SharePoint/example.sharepoint.com/opaque'
    assert relationships.source_identity(original, title) == relationships.source_identity(derived, title)


def test_generated_vision_is_not_counted_as_native_source(corpus, monkeypatch):
    graph, file, uri, left, right, unit = corpus
    original = relationships.verify_unit
    async def generated(*args):
        data = await original(*args)
        return {**data, 'origin': 'generated_vision'}
    monkeypatch.setattr(relationships, 'verify_unit', generated)
    run(relationships.propose(graph, left, 'related_to', right, '', False, 'vision-agent', uri, unit))
    result = run(relationships.list_assertions(graph))[0]
    assert result['support_agents'] == 1 and result['support_vision_agents'] == 1
    assert result['support_source_extractions'] == 0


def test_agent_relationship_notes_are_navigation_not_evidence(corpus, monkeypatch):
    from types import SimpleNamespace
    from docmem import ask
    graph, file, uri, left, right, unit = corpus
    run(relationships.propose(graph, left, 'connected_to', right, 'SYS-A', False, 'agent', uri, unit))
    passage = run(store.nodes_of(graph, 'DocPassage', [uri]))[0]
    run(graph.add_edges([(passage['id'], left, 'links_to', {})]))
    async def engines(): return graph, None
    monkeypatch.setattr(store, 'engines', engines)
    hits = [{**passage, 'uri': uri, 'status': 'ok', 'text': 'verified excerpt'}]
    notes = run(ask.notes_for(hits, SimpleNamespace(link_notes=False, agent_links=True)))
    assert notes and 'Candidate only:' in notes[0] and 'connected_to' in notes[0]
    class Chat:
        def complete(self, system, prompt):
            self.system, self.prompt = system, prompt
            return 'answer'
    chat = Chat(); ask.answer(chat, 'question', hits, notes=notes)
    assert 'navigation hints, not evidence' in chat.system
    assert 'Candidate only:' in chat.prompt


def test_changed_source_between_verification_and_write_is_rejected(corpus, monkeypatch):
    graph, file, uri, left, right, unit = corpus
    original = relationships.verify_unit
    async def change_after_read(*args):
        evidence = await original(*args)
        file.write_text('AS1234 connects to IT5678.\nNew revision.')
        return evidence
    monkeypatch.setattr(relationships, 'verify_unit', change_after_read)
    with pytest.raises(ValueError, match='changed'):
        run(relationships.propose(graph, left, 'connected_to', right, '', False, 'agent', uri, unit))
    assert run(relationships.list_assertions(graph)) == []
