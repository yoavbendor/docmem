"""The contract every docmem reader must keep (docmem.readers): a file scanned through a reader reads back
byte-for-byte, so `docmem read` and the modeling loop's source check can verify quotes from any format.

Runs for every registered reader that ships a sample (plugins included): add a reader, give it a sample,
and it is checked here with no new test code."""
import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from docmem import readers, scan, sources  # noqa: E402

SAMPLED = [r for r in readers.all_readers() if r.sample is not None]


def _scan(tmp_path, reader):
    name, raw = reader.sample()
    f = tmp_path / name
    f.write_bytes(raw)
    return f, raw, list(scan.scan_file(f, 40, 80, reader=reader))


def test_builtin_readers_are_registered_with_unique_names_and_suffixes():
    names = [r.short for r in readers.all_readers()]
    assert {"html", "rst", "pdf", "csv"} <= set(names)
    assert len(names) == len(set(names))
    seen = {}
    for r in readers.all_readers():
        for s in r.suffixes:
            assert s.startswith(".") and s == s.lower(), (r.short, s)
            assert s not in seen, f"{s} claimed by {seen.get(s)} and {r.short}"
            seen[s] = r.short


@pytest.mark.parametrize("reader", SAMPLED, ids=[r.short for r in SAMPLED])
def test_render_is_deterministic(tmp_path, reader):
    name, raw = reader.sample()
    assert reader.render(raw, tmp_path / name) == reader.render(raw, tmp_path / name)


@pytest.mark.parametrize("reader", SAMPLED, ids=[r.short for r in SAMPLED])
def test_scan_records_name_the_reader_and_hash_the_file(tmp_path, reader):
    f, raw, recs = _scan(tmp_path, reader)
    doc = recs[0]
    assert doc["type"] == "doc" and doc["extractor"] == reader.name
    assert doc["sha256"] == hashlib.sha256(raw).hexdigest(), "the doc hash is of the file, so a file change is seen"
    assert doc["title"]
    assert recs[-1]["type"] == "end"
    assert any(r["type"] == "passage" for r in recs), "a sample must yield at least one passage"


@pytest.mark.parametrize("reader", SAMPLED, ids=[r.short for r in SAMPLED])
def test_every_passage_reads_back_ok(tmp_path, reader):
    f, raw, recs = _scan(tmp_path, reader)
    md = reader.render(raw, f).encode("utf-8")
    doc_sha = recs[0]["sha256"]
    for p in (r for r in recs if r["type"] == "passage"):
        span = md[p["offset"]: p["offset"] + p["length"]]
        assert span.decode("utf-8", "replace") == p["text"]
        assert hashlib.sha256(span).hexdigest() == p["sha256"]
        text, status = sources.read_span(p["uri"], p["offset"], p["length"], p["sha256"], extractor=reader.name,
                                         doc_sha256=doc_sha)
        assert status == "ok", (reader.short, p["path"], status)
        assert text == p["text"]
        # the stated line is where the passage starts in the rendered text
        assert md.split(b"\n")[p["line"] - 1].decode("utf-8", "replace").strip() in p["text"]


@pytest.mark.parametrize("reader", SAMPLED, ids=[r.short for r in SAMPLED])
def test_changed_file_reads_back_changed(tmp_path, reader):
    f, raw, recs = _scan(tmp_path, reader)
    p = next(r for r in recs if r["type"] == "passage")
    f.write_bytes(raw + b"\n")
    sources.clear_read_cache()
    _, status = sources.read_span(p["uri"], p["offset"], p["length"], p["sha256"], extractor=reader.name,
                                  doc_sha256=recs[0]["sha256"])
    assert status == "changed"


@pytest.mark.parametrize("reader", SAMPLED, ids=[r.short for r in SAMPLED])
def test_section_paths_nest(tmp_path, reader):
    f, raw, recs = _scan(tmp_path, reader)
    sections = [tuple(r["path"]) for r in recs if r["type"] == "section"]
    for s in sections:
        assert all(s[:i] in sections for i in range(1, len(s))), f"{s} has no parent section"
    for p in (r for r in recs if r["type"] == "passage"):
        assert tuple(p["path"]) in sections or len(p["path"]) == 1


def test_html_reader_keeps_structure_and_drops_chrome(tmp_path):
    r = readers.get("html")
    name, raw = r.sample()
    md = r.render(raw, tmp_path / name)
    assert md.startswith("# Pump P40")
    assert "## Components" in md and "- Impeller, cast bronze" in md
    assert "| P40 | 40 m3/h |" in md
    assert "[P20](p20.html)" in md
    assert "var x" not in md and "Home | About" not in md and "(c) 2026" not in md


def test_html_reader_preserves_header_headings(tmp_path):
    r = readers.get("html")
    raw = (
        b"<html><body><header><nav>Top Nav</nav><h1>Pump P40 Spec</h1></header>"
        b"<main><p>Rated flow 40 m3/h.</p></main><footer>(c) 2026</footer></body></html>"
    )
    f = tmp_path / "spec.html"
    f.write_bytes(raw)
    md = r.render(raw, f)
    assert "# Pump P40 Spec" in md
    assert "Rated flow 40 m3/h." in md
    assert "Top Nav" not in md and "(c) 2026" not in md
    recs = list(scan.scan_file(f, 40, 80, reader=r))
    doc_sha = recs[0]["sha256"]
    for p in (x for x in recs if x["type"] == "passage"):
        text, status = sources.read_span(
            p["uri"], p["offset"], p["length"], p["sha256"], extractor=r.name, doc_sha256=doc_sha
        )
        assert status == "ok" and text == p["text"]


def test_rst_headings_take_levels_in_order_of_use(tmp_path):
    r = readers.get("rst")
    name, raw = r.sample()
    md = r.render(raw, tmp_path / name)
    assert "# Pump guide" in md and "## Installation" in md and "### Electrical" in md and "## Maintenance" in md


def test_pdf_headings_from_font_size(tmp_path):
    r = readers.get("pdf")
    name, raw = r.sample()
    md = r.render(raw, tmp_path / name)
    assert md.splitlines()[0] == "# Pump P40 datasheet"
    assert "## Ratings" in md and "## Maintenance" in md
    assert "The P40 delivers 40 m3/h at 6 bar. Its motor is rated 7.5 kW." in md


def test_scan_cli_reader_flag_and_default_unchanged(tmp_path, capsys):
    (tmp_path / "a.md").write_text("# A\n\nText.\n")
    name, raw = readers.get("html").sample()
    (tmp_path / name).write_bytes(raw)
    scan.main([str(tmp_path)])
    default = capsys.readouterr().out
    assert name not in default, "without --reader the scan output is what it was"
    scan.main([str(tmp_path), "--reader", "html"])
    out = capsys.readouterr().out
    assert name in out and '"extractor": "html-md/1"' in out


def test_plugin_reader_registers_and_scans(tmp_path):
    r = readers.register(readers.Reader("upper-md/1", "upper", (".upx",), lambda raw, p: "# Up\n\n" + raw.decode().upper(),
                                        sample=lambda: ("a.upx", b"pump p40\n")))
    try:
        f, raw, recs = _scan(tmp_path, r)
        p = next(x for x in recs if x["type"] == "passage")
        assert p["text"].strip() == "PUMP P40"
        assert sources.read_span(p["uri"], p["offset"], p["length"], p["sha256"], extractor="upper-md/1",
                                 doc_sha256=recs[0]["sha256"])[1] == "ok"
    finally:
        readers._REGISTRY.pop("upper-md/1", None)


@pytest.mark.parametrize("reader", [r for r in SAMPLED if r.pictures], ids=lambda r: r.short)
def test_reporting_pictures_changes_no_text_and_each_can_be_read(tmp_path, reader):
    f, raw, recs = _scan(tmp_path, reader)
    text, found = reader.pictures(raw, f)
    assert text == reader.render(raw, f)
    images = [r for r in recs if r["type"] == "image"]
    assert images and recs[0]["images"] == len(images) == len(found)
    paths = {tuple(r["path"]) for r in recs if r["type"] == "section"}
    for r in images:
        address, _, part = r["source"].partition("#")
        assert address == f.as_uri() and r["hash"] == "sha256:" + hashlib.sha256(raw).hexdigest()
        assert tuple(r["path"]) in paths and part
        if reader.short != "visio":  # drawn by LibreOffice, from a complete file: tests/test_visio_images.py
            assert reader.picture(raw, part)
