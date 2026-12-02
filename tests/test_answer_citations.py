"""Stale passages must never shift citations or reach the answer model."""

import asyncio
from types import SimpleNamespace

from docmem import ask


def test_unavailable_source_does_not_stop_other_passages(monkeypatch):
    from docmem import sources

    def span(hit, *args):
        if hit['id'] == 'bad':
            raise sources.SourceUnavailable('bridge upstream_error')
        return 'verified evidence', 'ok'

    monkeypatch.setattr(ask, 'span', span)
    hits = [{'id': 'bad', 'uri': 'https://example.test/bad', 'offset': 0, 'length': 1, 'sha256': 'x'},
            {'id': 'good', 'uri': 'https://example.test/good', 'offset': 0, 'length': 1, 'sha256': 'x'}]
    result = ask.read_hits(hits, 'passage', 100)
    assert [h['status'] for h in result] == ['unavailable', 'ok']
    assert result[0]['error'] == 'bridge upstream_error'
    assert result[1]['text'] == 'verified evidence'


def test_source_timing_separates_bridge_and_confluence(monkeypatch):
    monkeypatch.setattr(ask, 'span', lambda hit, *args: ('verified', 'ok'))
    hits = [
        {'uri': 'http://127.0.0.1:8000/w/index.php?oldid=1', 'path': 'SharePoint/example › Shapes',
         'offset': 0, 'length': 1, 'sha256': 'x'},
        {'uri': 'https://confluence.example/spaces/A/pages/1?version=1', 'path': 'Page',
         'offset': 0, 'length': 1, 'sha256': 'x'},
    ]
    timings = []
    result = ask.read_hits(hits, 'passage', 100, timings)
    assert [t['source'] for t in timings] == ['bridge_sharepoint', 'confluence']
    assert all(t['seconds'] >= 0 and t['status'] == 'ok' for t in timings)
    assert [h['text'] for h in result] == ['verified', 'verified']


def test_answer_preserves_positions_when_passage_is_stale():
    class Chat:
        def complete(self, system, prompt):
            self.prompt = prompt
            return 'Fact [2]'

    chat = Chat()
    hits = [
        {'uri': 'https://example.test/old', 'path': 'Old', 'text': 'stale secret', 'status': 'changed'},
        {'uri': 'https://example.test/current', 'path': 'Current', 'text': 'current fact', 'status': 'ok'},
    ]
    assert ask.answer(chat, 'What happened?', hits) == 'Fact [2]'
    assert '[2] https://example.test/current' in chat.prompt
    assert 'stale secret' not in chat.prompt
    assert '[1] https://example.test/current' not in chat.prompt


def test_link_notes_not_renumbered_when_hit_is_stale():
    hits = [{'status': 'changed'}, {'status': 'ok'}]
    assert asyncio.run(ask.notes_for(hits, SimpleNamespace(link_notes=True))) is None


def test_cohere_reranks_only_verified_passages(monkeypatch):
    import json
    from docmem import sources, llm

    hits = [
        {'id': 'stale', 'path': 'old', 'text': 'stale', 'status': 'changed'},
        {'id': 'first', 'path': 'first', 'text': 'irrelevant', 'status': 'ok'},
        {'id': 'second', 'path': 'second', 'text': 'matching text', 'status': 'ok'},
    ]
    def fetch(url, headers, data):
        body = json.loads(data)
        assert len(body['sources']) == 2
        assert 'stale' not in data.decode()
        return json.dumps({'results': [{'index': 1, 'relevanceScore': 0.9},
                                       {'index': 0, 'relevanceScore': 0.1}]}).encode()
    monkeypatch.setattr(sources, 'fetch', fetch)
    monkeypatch.setattr(llm, 'api_token', lambda _: 'synthetic')
    ranked = ask.cohere_rerank('question', hits, 2, 'http://localhost/v1/api', None)
    assert [h['id'] for h in ranked] == ['second', 'first']


def test_cohere_rejects_duplicate_result_indices(monkeypatch):
    import pytest
    from docmem import sources, llm
    monkeypatch.setattr(sources, 'fetch', lambda *a, **kw: b'{"results": [{"index": 0}, {"index": 0}]}')
    monkeypatch.setattr(llm, 'api_token', lambda _: 'synthetic')
    hits = [{'path': 'x', 'text': 'x', 'status': 'ok'}, {'path': 'y', 'text': 'y', 'status': 'ok'}]
    with pytest.raises(ValueError, match='duplicate'):
        ask.cohere_rerank('question', hits, 2, 'http://localhost/v1/api', None)


def test_gemma_option_uses_local_auth_with_persistent_server(monkeypatch, tmp_path):
    import argparse
    from docmem import crawl, llm, store

    parser = argparse.ArgumentParser()
    ask.add_common(parser)
    args = parser.parse_args(['--db', str(tmp_path), '--llm', 'gemma-gpu'])
    checks = []
    monkeypatch.setattr(crawl, 'check_local_llm', lambda base, model: checks.append((base, model)))
    monkeypatch.setattr(store, 'configure', lambda *a, **kw: None)
    monkeypatch.setattr(ask.sources, 'enable_disk_cache', lambda *a: None)
    monkeypatch.setattr(llm, 'Chat', lambda base, key, model, auth: (base, model, auth))
    monkeypatch.setenv('DOCMEM_AUTH', 'token-cmd')
    result = ask.open_db(args)
    assert result == ('http://127.0.0.1:8002/v1', 'gemma4-e4b', 'local')
    assert checks == [(result[0], result[1])]


def test_api_chat_enables_persistent_source_cache_by_default(monkeypatch, tmp_path):
    import argparse
    from docmem import llm, store

    parser = argparse.ArgumentParser()
    ask.add_common(parser)
    monkeypatch.setenv('DOCMEM_API_BASE', 'https://llm.corp.example/v1')
    monkeypatch.setenv('DOCMEM_AUTH', 'token-cmd')
    args = parser.parse_args(['--db', str(tmp_path), '--llm', 'api'])
    caches = []
    monkeypatch.setattr(store, 'configure', lambda *a, **kw: None)
    monkeypatch.setattr(ask.sources, 'enable_disk_cache', caches.append)
    monkeypatch.setattr(llm, 'Chat', lambda base, key, model, auth: (base, model, auth))
    result = ask.open_db(args)
    assert caches == [tmp_path]
    assert result[0] == 'https://llm.corp.example/v1'
    assert result[2] == 'token-cmd'


def test_interactive_reuses_session_and_refreshes_cache(monkeypatch, tmp_path):
    questions = iter(['one', ':refresh', 'two', ':quit'])
    calls, output = [], []
    monkeypatch.setattr('builtins.input', lambda: next(questions))
    monkeypatch.setattr(ask, 'open_db', lambda args: 'chat')
    monkeypatch.setattr(ask.sources, 'force_next_query', lambda: calls.append('refresh'))
    async def run(question, args, chat):
        assert chat == 'chat'
        calls.append(question)
        return question
    monkeypatch.setattr(ask, 'ask_one', run)
    monkeypatch.setattr(ask, 'print_result', lambda result, as_json: output.append(result))
    ask.main(['--db', str(tmp_path), '--interactive'])
    assert calls == ['one', 'refresh', 'two']
    assert output == ['one', 'two']


def test_vision_interpretations_are_labelled_and_not_presented_as_native_evidence(monkeypatch):
    from docmem import docx_pdf
    raw = (b'## Page 1\n\nNative text\n\n### Visual content \xe2\x80\x94 page 1 (vision)\n\n'
           b'### Components\n\nAn inferred connection\n')
    offset = raw.index(b'An inferred connection')
    monkeypatch.setattr(ask, 'span', lambda *args: ('An inferred connection', 'ok'))
    monkeypatch.setattr(docx_pdf, 'read_markdown', lambda *args: (raw, 'ok'))
    hits = [{'uri': 'docmem-docx://localhost/test', 'path': 'Page 1 › Components', 'offset': offset,
             'length': 22, 'sha256': 'x', 'doc_sha256': 'y'}]
    read = ask.read_hits(hits, 'passage', 0)
    assert read[0]['origin'] == 'generated_vision'
    class Chat:
        def complete(self, system, prompt):
            self.system, self.prompt = system, prompt
            return 'Interpretation [1]'
    chat = Chat()
    ask.answer(chat, 'What is connected?', read)
    assert 'not native document text' in chat.system
    assert 'AI-generated vision interpretation' in chat.prompt
