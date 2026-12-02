import asyncio
from types import SimpleNamespace

from docmem import refresh_topic


class Graph:
    async def get_graph_data(self):
        return ([('a', {'type': 'DocFile', 'name': 'file:///a', 'title': 'SYS-A design'}),
                 ('b', {'type': 'DocFile', 'name': 'file:///b', 'title': 'Logger'}),
                 ('p', {'type': 'DocPassage', 'name': 'file:///a'}),
                 ('s', {'type': 'DocSection'}), ('t', {'type': 'DocTarget'})],
                [('p', 's', 'section', {}), ('s', 'a', 'doc', {}),
                 ('p', 't', 'links_to', {}), ('b', 't', 'is_target', {})])


class Keywords:
    def search(self, query, k):
        assert k is None
        return [('p', 1.0)]


def test_select_follows_all_indexed_document_links():
    direct = asyncio.run(refresh_topic.select(Graph(), Keywords(), ['SYS-A']))
    linked = asyncio.run(refresh_topic.select(Graph(), Keywords(), ['SYS-A'], True))
    assert {x['uri'] for x in direct} == {'file:///a'}
    assert {x['uri'] for x in linked} == {'file:///a', 'file:///b'}


def test_refresh_job_resumes_only_unfinished(tmp_path, monkeypatch):
    monkeypatch.setattr(refresh_topic.store, 'configure', lambda *a: None)
    monkeypatch.setattr(refresh_topic.store, 'kb_', lambda: Graph())
    monkeypatch.setattr(refresh_topic, 'KeywordIndex', lambda *a: Keywords())
    calls = []
    def rebuild(args):
        calls.append(args.uri)
        if len(calls) == 1:
            raise RuntimeError('temporary failure')
    monkeypatch.setattr(refresh_topic.rebuild, 'rebuild', rebuild)
    import pytest
    with pytest.raises(SystemExit):
        refresh_topic.main(['--db', str(tmp_path), '--topic', 'SYS-A', '--no-follow-links', '--run'])
    with refresh_topic.job_db(tmp_path) as db:
        job = db.execute('SELECT id FROM jobs').fetchone()[0]
    refresh_topic.main(['--db', str(tmp_path), '--resume', job])
    assert calls == ['file:///a', 'file:///a']
    with refresh_topic.job_db(tmp_path) as db:
        assert db.execute('SELECT status FROM items').fetchone()[0] == 'done'


def test_cli_follows_links_by_default_and_can_disable(tmp_path, monkeypatch, capsys):
    import json
    monkeypatch.setattr(refresh_topic.store, 'configure', lambda *a: None)
    monkeypatch.setattr(refresh_topic.store, 'kb_', lambda: Graph())
    monkeypatch.setattr(refresh_topic, 'KeywordIndex', lambda *a: Keywords())
    refresh_topic.main(['--db', str(tmp_path), '--topic', 'SYS-A'])
    assert json.loads(capsys.readouterr().out)['count'] == 2
    refresh_topic.main(['--db', str(tmp_path), '--topic', 'SYS-A', '--no-follow-links'])
    assert json.loads(capsys.readouterr().out)['count'] == 1


def test_resume_prioritizes_pending_sharepoint_and_keeps_failures(tmp_path, monkeypatch):
    with refresh_topic.job_db(tmp_path) as db:
        db.execute('INSERT INTO jobs VALUES (?, ?, ?, ?, ?)', ('job', '[]', 1, 0, 'vision'))
        db.executemany('INSERT INTO items VALUES (?, ?, ?, ?, ?)', [
            ('job', 'a', 'Polarion/first', 'pending', ''),
            ('job', 'b', 'SharePoint/second', 'pending', ''),
            ('job', 'c', 'SharePoint/failed', 'failed', 'old error'),
            ('job', 'd', 'SharePoint/done', 'done', ''),
        ])
    monkeypatch.setattr(refresh_topic.store, 'configure', lambda *args: None)
    monkeypatch.setattr(refresh_topic.store, 'kb_', lambda: Graph())
    calls = []
    monkeypatch.setattr(refresh_topic.rebuild, 'rebuild', lambda args: calls.append(args.uri))
    refresh_topic.main(['--db', str(tmp_path), '--resume', 'job', '--sharepoint-first'])
    assert calls == ['b', 'a', 'c']
