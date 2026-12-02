"""The shared frontier survives reopening and keeps breadth-first order."""

import numpy as np
import asyncio

from docmem.crawl_queue import CrawlQueue
from docmem.crawl_heads import source_key
from docmem import index
from docmem.kb import KB
from docmem.scan import scan_bytes


class Embedder:
    dims = 2

    def embed(self, texts):
        return [np.zeros(2, dtype=np.float32) for _ in texts]


def test_frontier_persists_and_deduplicates_across_sources(tmp_path):
    queue = CrawlQueue(KB(tmp_path, Embedder()))
    assert queue.enqueue("doc:one", "confluence", "one", 0)
    assert queue.enqueue("doc:two", "bridge", "two", 1)
    assert not queue.enqueue("doc:two", "confluence", "two", 1)
    assert queue.enqueue("doc:three", "bridge", "three", 0)
    assert queue.next()["key"] == "doc:one"
    queue.update("doc:one", "done")
    queue = CrawlQueue(KB(tmp_path, Embedder()))
    assert queue.next()["key"] == "doc:two"
    queue.update("doc:three", "pending", "interrupted")
    assert next(r for r in queue.rows() if r["key"] == "doc:three")["error"] == "interrupted"
    queue.update("doc:three", "done")
    assert queue.next()["key"] == "doc:two"
    queue.revisit_all()
    assert queue.next()["key"] == "doc:one"


def test_heads_precede_existing_frontier_and_failures_persist(tmp_path):
    queue = CrawlQueue(KB(tmp_path, Embedder()))
    queue.enqueue("old", "bridge", "old", 4)
    queue.enqueue("failed", "bridge", "failed", 1)
    queue.update("failed", "failed", "access denied")
    queue.add_heads([("a", "confluence", "a"), ("b", "bridge", "b")])
    queue.enqueue("child", "bridge", "child", 1)
    assert queue.next()["key"] == "a"
    queue.update("a", "done")
    assert queue.next()["key"] == "b"
    queue.update("b", "done")
    assert queue.next()["key"] == "old"
    queue.update("old", "done")
    assert queue.next()["key"] == "child"
    queue = CrawlQueue(KB(tmp_path, Embedder()))
    assert next(r for r in queue.rows() if r["key"] == "failed")["error"] == "access denied"
    queue.retry_failed()
    assert next(r for r in queue.rows() if r["key"] == "failed")["status"] == "pending"


def test_head_keys_preserve_polarion_fragment_and_confluence_identity():
    a = source_key("https://confluence.corp.example/spaces/ENG/pages/123/old-title")
    b = source_key("https://confluence.corp.example/spaces/ENG/pages/123/new-title")
    assert a[0] == b[0]
    key, kind, source = source_key(
        "https://polarion.corp.example/polarion/#/project/p/wiki/DNN%20Runtime/Home"
    )
    assert kind == "bridge"
    assert "#/project/p/wiki/DNN%20Runtime/Home" in source
    assert key == "bridge:" + source


def test_bridge_visio_page_can_be_added_as_a_head():
    url = 'http://127.0.0.1:8000/w/index.php?title=File%3ADrawing%20A.vsdx'
    assert source_key(url) == ('bridge-title:File:Drawing A.vsdx', 'bridge', 'File:Drawing A.vsdx')


def test_complete_logs_only_completed_page(tmp_path):
    import json

    queue = CrawlQueue(KB(tmp_path, Embedder()))
    queue.enqueue("root", "confluence", "https://example.test/page", 0)
    queue.enqueue("child", "bridge", "child", 1)
    queue.complete("root", title="Example", revision="42", discovered=1)
    event = json.loads((tmp_path / "crawl.log").read_text())
    assert event["event"] == "indexed"
    assert event["source"] == "https://example.test/page"
    assert event["title"] == "Example" and event["revision"] == "42"
    assert event["discovered"] == 1
    assert queue.next()["key"] == "child"


def test_log_failure_does_not_change_completion(tmp_path):
    queue = CrawlQueue(KB(tmp_path, Embedder()))
    queue.enqueue("root", "bridge", "root", 0)
    (tmp_path / "crawl.log").mkdir()
    queue.complete("root", title="Example", revision="42", discovered=0)
    assert queue.next() is None
    assert queue.rows()[0]["status"] == "done"


def test_enqueue_many_deduplicates_and_preserves_order(tmp_path):
    queue = CrawlQueue(KB(tmp_path, Embedder()))
    queue.enqueue("existing", "bridge", "existing", 0)
    assert queue.enqueue_many([
        ("existing", "bridge", "existing"),
        ("one", "bridge", "one"),
        ("two", "confluence", "two"),
        ("one", "bridge", "one"),
    ], 1) == 2
    assert [r["key"] for r in sorted(queue.rows(), key=lambda r: r["sequence"])] == [
        "existing", "one", "two"
    ]


def test_reset_to_heads_and_reopen(tmp_path):
    queue = CrawlQueue(KB(tmp_path, Embedder()))
    queue.enqueue('old', 'bridge', 'old', 1)
    queue.update('old', 'failed', 'inaccessible')
    queue.reset_to_heads([('a', 'confluence', 'a'), ('b', 'bridge', 'b')])
    queue = CrawlQueue(KB(tmp_path, Embedder()))
    assert [r['key'] for r in queue.rows()] == ['a', 'b']
    assert all(r['status'] == 'pending' for r in queue.rows())


def test_import_existing_lance_frontier(tmp_path):
    import pyarrow as pa

    graph = KB(tmp_path, Embedder())
    schema = pa.schema([
        ('key', pa.string()), ('kind', pa.string()), ('source', pa.string()),
        ('depth', pa.int64()), ('sequence', pa.int64()), ('status', pa.string()), ('error', pa.string()),
    ])
    table = graph._table('crawl_queue', schema)
    graph._upsert(table, 'key', [{'key': 'x', 'kind': 'bridge', 'source': 'x', 'depth': 2,
                                 'sequence': 4, 'status': 'failed', 'error': 'denied'}], schema)
    q = CrawlQueue(graph)
    assert q.rows()[0]['error'] == 'denied'
    assert CrawlQueue(KB(tmp_path, Embedder())).rows() == q.rows()


def test_maintenance_counter_survives_reopen(tmp_path):
    queue = CrawlQueue(KB(tmp_path, Embedder()))
    queue.enqueue('root', 'bridge', 'root', 0)
    queue.complete('root', title='Root', revision='1', discovered=0)
    assert queue.maintenance_due(1) == 1
    queue.maintenance_done(1)
    queue = CrawlQueue(KB(tmp_path, Embedder()))
    assert queue.maintenance_due(1) is None
    queue.complete('root', title='Root', revision='1', discovered=0)
    assert queue.maintenance_due(1) is None


def test_force_rebuilds_vectors_after_partial_write(tmp_path):
    graph = KB(tmp_path, Embedder())
    raw = b"# Example\n\nA recoverable passage.\n"
    doc = {"uri": "file:///example.md", "title": "Example", "sha256": "hash", "size": len(raw), "mtime": 0}
    records = list(scan_bytes(raw, doc, "Example", 180, 320))
    sections = [r for r in records if r["type"] == "section"]
    passages = [r for r in records if r["type"] == "passage"]

    async def check():
        initial = await index.plan_doc(graph, doc, sections, passages, False, index.Stats())
        # Simulate a write that stored graph nodes before vector or keyword writes.
        await graph.add_data_points(initial["embed"], graph_only=True)
        assert await index.plan_doc(graph, doc, sections, passages, False, index.Stats()) is None
        retry = await index.plan_doc(graph, doc, sections, passages, True, index.Stats())
        assert any(p.type == "DocPassage" for p in retry["embed"])
        assert any(p.type == "DocSection" for p in retry["embed"])
        assert len(retry["kw_add"]) == len(passages)
        assert retry["new"] == set(range(len(passages)))

    asyncio.run(check())
