import numpy as np

from docmem import local_rerank


def test_long_passage_scores_every_chunk():
    class Encoding:
        def __init__(self, ids):
            self.ids = ids

    class Tokenizer:
        def encode(self, text, add_special_tokens=False):
            return Encoding([10] if text == 'question' else list(range(11, 20)))

    class Session:
        def __init__(self):
            self.chunks = []

        def run(self, _, inputs):
            ids = inputs['input_ids'][0].tolist()
            self.chunks.append(ids)
            return [np.array([[max(ids)]], dtype=np.float32)]

    model = object.__new__(local_rerank.LocalReranker)
    model.tokenizer, model.session, model.context, model.cls, model.sep = Tokenizer(), Session(), 8, 1, 2
    assert model.scores('question', ['document']) == [19.0]
    assert len(model.session.chunks) == 3
    assert 19 in model.session.chunks[-1]


def test_rerank_excludes_unavailable_and_preserves_relevance_order(monkeypatch):
    class Model:
        def __init__(self, path): pass
        def scores(self, question, documents):
            assert all('stale' not in text for text in documents)
            return [0.1, 0.9]
    monkeypatch.setattr(local_rerank, 'LocalReranker', Model)
    hits = [{'id': 'old', 'status': 'changed', 'text': 'stale', 'path': ''},
            {'id': 'a', 'status': 'ok', 'text': 'a', 'path': ''},
            {'id': 'b', 'status': 'ok', 'text': 'b', 'path': ''}]
    assert [h['id'] for h in local_rerank.rerank('q', hits, 2, 'model')] == ['b', 'a']


def test_local_auth_environment_never_uses_api_key(monkeypatch):
    from docmem.llm import api_token
    monkeypatch.setenv('DOCMEM_AUTH', 'local')
    monkeypatch.setenv('DOCMEM_API_KEY', 'secret')
    assert api_token(None) == 'none'


def test_context_overflow_explains_options_without_discarding_sources():
    import httpx
    import pytest
    from openai import BadRequestError
    from types import SimpleNamespace
    from docmem.llm import Chat

    request = httpx.Request('POST', 'http://localhost/v1/chat/completions')
    response = httpx.Response(400, request=request)
    def create(**kwargs):
        raise BadRequestError('maximum context length is 4096', response=response, body=None)
    chat = object.__new__(Chat)
    chat.model = 'test-model'
    chat.client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    with pytest.raises(SystemExit, match='Fewer passages can miss relevant evidence'):
        chat.complete('system', 'question')
