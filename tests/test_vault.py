import json

import pytest
import yaml

from docmem import vault

A, B, C = "file:///a.md", "file:///b.md", "file:///c.md"


def _section(uri, sid, path, text, status="ok"):
    return {"section_id": sid, "uri": uri, "title": path.split(" › ")[0], "path": path, "status": status,
            "text": text, "doc_sha256": "abc"}


def _link(src, sid, anchor, target, dests=(), fragment="", url=None):
    return {"source_uri": src, "source_title": "", "source_section_id": sid, "source_path": "", "source_line": 1,
            "anchor": anchor, "target": target, "kind": "wiki", "fragment": fragment,
            "destinations": list(dests), "status": "resolved" if dests else "unresolved", "target_url": url}


@pytest.fixture
def export_dir(tmp_path):
    out = tmp_path / "export"
    out.mkdir()
    docs = [
        {"number": 1, "uri": A, "title": "Pump: P40", "source_type": "other", "status": "partial", "sections": 4,
         "original_uri": "https://wiki.example/P40"},
        {"number": 2, "uri": B, "title": "Pump: P40", "source_type": "other", "status": "ok", "sections": 4,
         "original_uri": None},
        {"number": 3, "uri": C, "title": "Line", "source_type": "pdf", "status": "ok", "sections": 1,
         "original_uri": "https://docs.example/line.pdf"},
    ]
    sections = [
        _section(A, "a0", "Pump: P40", "", "no_passages"),
        _section(A, "a1", "Pump: P40 › Hydraulics", "## Hydraulics\n\nFeeds the line via the [valve](b.md#Wiring).\n"
                 "The Line runs north. See vendor docs.\n"),
        _section(A, "a2", "Pump: P40 › Motor", "Rated 5.5 kW.\n"),
        _section(A, "a3", "Pump: P40 › Old", "", "changed"),
        _section(B, "b0", "Pump: P40", "# Pump: P40\n\nSecond pump.\n"),
        _section(B, "b1", "Pump: P40 › Electrical", "", "no_passages"),
        _section(B, "b2", "Pump: P40 › Electrical › Wiring", "### Wiring\n\nRed to red.\n"),
        _section(B, "b3", "Pump: P40 › Mechanical › Wiring", "### Wiring\n\nBolts.\n"),
        _section(C, "c0", "Line", "# Line\n\nOverview.\n"),
    ]
    wiring = {"uri": B, "title": "Pump: P40", "in_export": True, "section_status": "resolved",
              "section_candidates": [{"section_id": "b2", "path": "Pump: P40 › Electrical › Wiring", "line": 5}]}
    links = [
        _link(A, "a1", "valve", "B", [wiring], fragment="Wiring"),
        _link(A, "a1", "Line", "Line", [{"uri": C, "title": "Line", "in_export": True}]),
        _link(A, "a1", "vendor docs", "Vendor", url="https://vendor.example/docs"),
        _link(A, "a1", "not in the text", "Ghost", url="https://example.test/ghost"),
        _link(A, "a2", "kW", "Watt"),
    ]
    (out / "plan.json").write_text(json.dumps({"scope": "Pumps/line", "documents": []}))
    (out / "documents.jsonl").write_text("".join(json.dumps(d) + "\n" for d in docs))
    (out / "sections.jsonl").write_text("".join(json.dumps(s) + "\n" for s in sections))
    (out / "links.json").write_text(json.dumps({"links": links}))
    (out / "coverage.json").write_text(json.dumps({"generated_at": "2026-12-09T00:00:00+00:00", "check_only": False}))
    (out / "coverage.md").write_text("# Coverage: Pumps/line\n")
    return out


def test_vault_notes_links_headings_and_check(export_dir, tmp_path):
    result = vault.write_vault(export_dir, tmp_path / "v")
    root = tmp_path / "v" / "Pumps-line"
    assert sorted(p.name for p in root.iterdir()) == [
        "Line.md", "Pump- P40 (2).md", "Pump- P40.md", "Pumps-line coverage.md", "Pumps-line index.md"]
    a = (root / "Pump- P40.md").read_text()
    meta = yaml.safe_load(a.split("---\n")[1])
    assert meta["title"] == "Pump: P40" and meta["source"] == "https://wiki.example/P40" and meta["status"] == "partial"
    assert "[Open original ↗](https://wiki.example/P40)" in a
    # an inline markdown link to a heading that occurs twice in the destination gets its parent
    assert "[[Pumps-line/Pump- P40 (2)#Electrical#Wiring|valve]]" in a and "(b.md#Wiring)" not in a
    assert "The [[Pumps-line/Line|Line]] runs north" in a
    assert "See [vendor docs](https://vendor.example/docs)." in a
    assert "Rated 5.5 kW." in a  # no destination and no URL: left as text
    assert "## Old\n\n> [!warning] Section not available (changed)" in a
    assert "# Pump: P40\n\n" in a  # heading of a section without text is written
    assert "## Motor\n\nRated 5.5 kW." in a  # a section whose text has no heading gets one
    assert "> [!links]- Outgoing links (5)" in a and "[Ghost](https://example.test/ghost)" in a
    assert "> - Watt (not in the corpus)" in a and "[[Pumps-line/Pump- P40 (2)#Electrical#Wiring|B › Wiring]]" in a
    b = (root / "Pump- P40 (2).md").read_text()
    assert "No public original location" in b and "## Electrical" in b
    assert result["inline_internal"] == 2 and result["inline_external"] == 1 and result["not_placed"] == 2
    index = (root / "Pumps-line index.md").read_text()
    assert "[[Pumps-line/Pump- P40 (2)\\|Pump: P40]]" in index and "## pdf" in index
    check = vault.check_vault(tmp_path / "v")
    assert check["ok"], check["problems"]
    assert check["front_matter_ok"] == 3


def test_vault_check_reports_missing_targets_headings_and_bad_front_matter(export_dir, tmp_path):
    vault.write_vault(export_dir, tmp_path / "v")
    note = tmp_path / "v" / "Pumps-line" / "Pump- P40.md"
    text = note.read_text().replace("#Electrical#Wiring|valve", "#Hydraulic#Wiring|valve", 1)
    text = text.replace("[[Pumps-line/Line|Line]]", "[[Pumps-line/Lines|Line]]", 1)
    note.write_text(text.replace("status: partial", "status: [partial", 1))
    check = vault.check_vault(tmp_path / "v")
    assert not check["ok"]
    assert sorted(p["problem"] for p in check["problems"]) == ["front matter", "missing heading", "missing target"]


def test_vault_refuses_check_only_exports_and_nonempty_targets(export_dir, tmp_path):
    vault.write_vault(export_dir, tmp_path / "v")
    with pytest.raises(SystemExit, match="not empty"):
        vault.write_vault(export_dir, tmp_path / "v")
    cov = json.loads((export_dir / "coverage.json").read_text())
    (export_dir / "coverage.json").write_text(json.dumps({**cov, "check_only": True}))
    with pytest.raises(SystemExit, match="check-only"):
        vault.write_vault(export_dir, tmp_path / "w")


def test_heading_paths_and_safe_names():
    assert vault.safe_name('a/b:c*d?"e<f>g|h#i^j[k]l') == "a-b-c-d--e-f-g-h-i-j-k-l"
    headings = vault.note_headings("# T\n## A\n### W\n## B\n### W\n```\n# not a heading\n```\n")
    assert {"T", "A", "A#W", "T#A#W", "B#W", "W"} <= headings and "not a heading" not in headings


def test_vault_copies_visio_and_rendered_assets_and_embeds_figures(tmp_path):
    out = tmp_path / "export"
    v, d = out / "assets" / "000001", out / "assets" / "000002"
    v.mkdir(parents=True)
    (v / "original.vsdx").write_bytes(b"vsdx")
    (v / "preview.png").write_bytes(b"png")
    (d / "rendered" / "document_figures").mkdir(parents=True)
    (d / "rendered" / "document.pdf").write_bytes(b"%PDF-")
    (d / "rendered" / "document_figures" / "p1-f1.png").write_bytes(b"png")
    (d / "rendered" / "document.md").write_text("not copied")
    V, D = "http://127.0.0.1/w/index.php?oldid=1", "docmem-pdf://abc"
    docs = [
        {"number": 1, "uri": V, "title": "File:Plant.vsdx", "source_type": "visio", "status": "ok", "sections": 1,
         "original_uri": None, "attachments": [
             {"kind": "original", "download_status": "saved", "local_path": "/elsewhere/original.vsdx"},
             {"kind": "preview", "download_status": "saved", "local_path": "/elsewhere/preview.png"}]},
        {"number": 2, "uri": D, "title": "Spec", "source_type": "pdf", "status": "ok", "sections": 1,
         "original_uri": None, "attachments": [],
         "rendered_assets": {"status": "saved", "local_path": "/elsewhere/rendered"}},
    ]
    sections = [
        _section(V, "v0", "File:Plant.vsdx", "# File:Plant.vsdx\n\nPump feeds Valve.\n"),
        _section(D, "d0", "Spec", "# Spec\n\n![The Pump cutaway](document_figures/p1-f1.png)\n"
                 "![gone](document_figures/p9.png)\nThe Pump is shown.\n"),
    ]
    links = [_link(D, "d0", "Pump", "Plant", [{"uri": V, "title": "File:Plant.vsdx", "in_export": True}])]
    (out / "plan.json").write_text(json.dumps({"scope": "Plant", "documents": []}))
    (out / "documents.jsonl").write_text("".join(json.dumps(x) + "\n" for x in docs))
    (out / "sections.jsonl").write_text("".join(json.dumps(x) + "\n" for x in sections))
    (out / "links.json").write_text(json.dumps({"links": links}))
    (out / "coverage.json").write_text(json.dumps({"generated_at": "2026-12-09T00:00:00+00:00", "check_only": False}))
    (out / "coverage.md").write_text("# Coverage\n")

    result = vault.write_vault(out, tmp_path / "v")
    root = tmp_path / "v" / "Plant"
    att = root / "_attachments"
    assert (att / "File-Plant.vsdx" / "preview.png").read_bytes() == b"png"
    assert (att / "Spec" / "rendered" / "document_figures" / "p1-f1.png").exists()
    assert not (att / "Spec" / "rendered" / "document.md").exists()
    plant = (root / "File-Plant.vsdx.md").read_text()
    assert "![[Plant/_attachments/File-Plant.vsdx/preview.png]]" in plant
    assert "[[Plant/_attachments/File-Plant.vsdx/original.vsdx|original.vsdx]]" in plant
    spec = (root / "Spec.md").read_text()
    assert "![[Plant/_attachments/Spec/rendered/document_figures/p1-f1.png|The Pump cutaway]]" in spec
    assert "![gone](document_figures/p9.png)" in spec  # a figure that was not exported stays as it was
    assert "[[Plant/_attachments/Spec/rendered/document.pdf|document.pdf]]" in spec
    # the link goes on the text, not inside the image's alt text
    assert "The [[Plant/File-Plant.vsdx|Pump]] is shown." in spec
    assert result["attachments"] == 4 and result["images_embedded"] == 1 and result["images_missing"] == 1
    check = vault.check_vault(tmp_path / "v")
    assert check["ok"], check["problems"]
    assert check["embeds"] == 2
    (att / "Spec" / "rendered" / "document_figures" / "p1-f1.png").unlink()
    assert [p["problem"] for p in vault.check_vault(tmp_path / "v")["problems"]] == ["missing target"]
