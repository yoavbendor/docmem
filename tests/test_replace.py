"""Replacing rows of a type's own table: one commit, so a search that runs meanwhile never misses them."""

import importlib
import threading

import numpy as np
import pytest

pytest.importorskip("nanolance")

import nanolance.lance as lance

from docmem import store
import test_passage_table

open_kb = test_passage_table.open_kb
Merge = importlib.import_module("nanolance.lance.dataset").MergeInsertBuilder
can_merge = hasattr(Merge, "allow_external_blob_outside_bases")  # nanolance from 25 December 2026 on
newer = pytest.mark.skipif(not can_merge, reason="this nanolance replaces rows in two commits")


def image(path, n, caption, says="x"):
    return store.models()[8](name="file:///d.md", key=str(n), path="P", caption=caption, source=path.as_uri(),
                             at=(n, 3), embed_text=says)


@pytest.fixture
def kb(open_kb, tmp_path):
    (tmp_path / "f").write_bytes(b"0123456789" * 200)
    return open_kb()


def put(kb, points, embed=True):
    kb.commit(kb.prepare(points if embed else [], [] if embed else points))


def rows(kb):
    ds = lance.dataset(kb._path(store.IMAGES))
    got = ds.to_table(columns=["key", "caption"]).to_pylist()
    blobs = ds.read_blobs("content", indices=list(range(len(got))))
    return {int(r["key"]): (r["caption"], data) for r, (_, data) in zip(got, blobs)}


def data(n):
    return (b"0123456789" * 200)[n:n + 3]


def test_replaced_kept_and_new_rows(kb, tmp_path):
    f = tmp_path / "f"
    put(kb, [image(f, n, "old", f"text {n}") for n in range(6)])
    before = kb.all_vectors(store.IMAGES)
    put(kb, [image(f, n, "new") for n in (4, 5, 6, 7)], embed=False)
    assert rows(kb) == {n: ("old" if n < 4 else "new", data(n)) for n in range(8)}
    after = kb.all_vectors(store.IMAGES)  # a row written without embedding keeps its vector; a new one has none
    assert after.keys() == before.keys() and all(np.array_equal(after[i], before[i]) for i in before)
    assert kb.count_nodes("DocImage") == 8


def test_more_rows_than_one_filter_takes(kb, tmp_path, monkeypatch):
    monkeypatch.setattr("docmem.kb._IN_CHUNK", 7)
    f = tmp_path / "f"
    put(kb, [image(f, n, "old") for n in range(30)])
    put(kb, [image(f, n, "new") for n in range(5, 40)])
    assert rows(kb) == {n: ("old" if n < 5 else "new", data(n)) for n in range(40)}


@newer
def test_replacing_is_one_commit(kb, tmp_path):
    f = tmp_path / "f"
    put(kb, [image(f, n, "old") for n in range(6)])
    version = lance.dataset(kb._path(store.IMAGES)).version
    put(kb, [image(f, n, "new") for n in range(3, 9)])
    assert lance.dataset(kb._path(store.IMAGES)).version == version + 1


@newer
def test_a_reader_never_misses_a_row_that_is_replaced(kb, tmp_path):
    f, stop, seen = tmp_path / "f", threading.Event(), set()
    put(kb, [image(f, n, "0") for n in range(300)])

    def read():
        while not stop.is_set():
            got = lance.dataset(kb._path(store.IMAGES)).to_table(columns=["caption"]).column("caption").to_pylist()
            seen.add((len(got), len(set(got))))

    reader = threading.Thread(target=read)
    reader.start()
    for turn in range(1, 25):
        put(kb, [image(f, n, str(turn)) for n in range(300)])
    stop.set()
    reader.join()
    assert seen == {(300, 1)}  # all rows, all of one turn


def test_a_nanolance_without_the_merge(kb, tmp_path, monkeypatch):
    f = tmp_path / "f"
    put(kb, [image(f, n, "old") for n in range(6)])
    if can_merge:
        monkeypatch.delattr(Merge, "allow_external_blob_outside_bases")
    put(kb, [image(f, n, "new") for n in range(3, 9)])
    assert rows(kb) == {n: ("old" if n < 3 else "new", data(n)) for n in range(9)}
