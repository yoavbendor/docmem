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
        "Line.md", "Pump- P40 (2).md", "Pump- P40.md", "Pumps-line coverage.md", "Pumps-line index.md", "_index"]
    a = (root / "Pump- P40.md").read_text()
    meta = yaml.safe_load(a.split("---\n")[1])
    assert meta["title"] == "Pump: P40" and meta["source"] == "https://wiki.example/P40" and meta["status"] == "partial"
    assert "[Open original ↗](https://wiki.example/P40)" in a
    # an inline markdown link to a heading that occurs twice in the destination gets its parent
    assert "[[Pump- P40 (2)#Electrical#Wiring|valve]]" in a and "(b.md#Wiring)" not in a
    assert "The [[Line|Line]] runs north" in a
    assert "See [vendor docs](https://vendor.example/docs)." in a
    assert "Rated 5.5 kW." in a  # no destination and no URL: left as text
    assert "## Old\n\n> [!warning] Section not available (changed)" in a
    assert "# Pump: P40\n\n" in a  # heading of a section without text is written
    assert "## Motor\n\nRated 5.5 kW." in a  # a section whose text has no heading gets one
    assert "> [!links]- Outgoing links (5)" in a and "[Ghost](https://example.test/ghost)" in a
    assert "> - Watt (not in the corpus)" in a and "[[Pump- P40 (2)#Electrical#Wiring|B › Wiring]]" in a
    b = (root / "Pump- P40 (2).md").read_text()
    assert "No public original location" in b and "## Electrical" in b
    assert result["inline_internal"] == 2 and result["inline_external"] == 1 and result["not_placed"] == 2
    index = (root / "Pumps-line index.md").read_text()
    assert "[[Pump- P40 (2)\\|Pump: P40]]" in index and "## pdf" in index
    check = vault.check_vault(tmp_path / "v")
    assert check["ok"], check["problems"]
    assert check["front_matter_ok"] == 4  # 3 notes and the topics index


def test_vault_check_reports_missing_targets_headings_and_bad_front_matter(export_dir, tmp_path):
    vault.write_vault(export_dir, tmp_path / "v")
    note = tmp_path / "v" / "Pumps-line" / "Pump- P40.md"
    text = note.read_text().replace("#Electrical#Wiring|valve", "#Hydraulic#Wiring|valve", 1)
    text = text.replace("[[Line|Line]]", "[[Lines|Line]]", 1)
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
    image_target = "_assets/000002/rendered/document_figures/p1-f1.png"
    assert (root / image_target).is_file()  # figures live under the numbered folder, not the note's name
    assert not (att / "Spec" / "rendered" / "document.md").exists()
    plant = (root / "File-Plant.vsdx.md").read_text()
    assert "![[preview.png]]" in plant
    assert "[[original.vsdx|original.vsdx]]" in plant
    spec = (root / "Spec.md").read_text()
    assert f"![[{image_target}|The Pump cutaway]]" in spec
    assert "![gone](document_figures/p9.png)" in spec  # a figure that was not exported stays as it was
    assert "[[document.pdf|document.pdf]]" in spec
    # the link goes on the text, not inside the image's alt text
    assert "The [[File-Plant.vsdx|Pump]] is shown." in spec
    assert result["attachments"] == 4 and result["images_embedded"] == 1 and result["images_missing"] == 1
    check = vault.check_vault(root)
    assert check["ok"], check["problems"]
    assert check["embeds"] == 2
    cli_root = tmp_path / "cli-v"
    vault.main([str(out), str(cli_root), "--no-index"])
    assert vault.check_vault(cli_root / "Plant")["ok"]
    (root / image_target).unlink()
    assert [p["problem"] for p in vault.check_vault(root)["problems"]] == ["missing target"]


def test_encoded_sharepoint_titles_name_the_note_by_the_file_in_the_link():
    docs = [
        {'uri': 'u1', 'title': 'SharePoint-example.sharepoint.com-sites-team-Docs-%5FLayouts-Doc.aspx-sourc',
         'original_uri': 'https://example.sharepoint.com/sites/team/_layouts/15/Doc.aspx?sourcedoc=%7B1%7D'
                         '&file=Sample+Design+%28Set+A%29.docx&action=default'},
        {'uri': 'u2', 'title': 'SharePoint-example.sharepoint.com-%3Ax%3A-s-team-Sample', 'original_uri': None},
        {'uri': 'u3', 'title': 'Apollo program', 'original_uri': 'https://en.wikipedia.org/wiki/Apollo_program'},
    ]
    names = vault.note_names(docs)
    assert names['u1'] == 'Sample Design (Set A).docx'
    assert names['u2'] == 'SharePoint-example.sharepoint.com-%3Ax%3A-s-team-Sample'  # no file name in the link
    assert names['u3'] == 'Apollo program'
    stored = {'uri': 'u4', 'title': 'SharePoint-example.sharepoint.com-%3Ax%3A-s-team-Sample',
              'original_uri': None, 'file_name': 'Stored Name.xlsx'}
    extraction = {'uri': 'u5', 'title': 'SharePoint-example.sharepoint.com-sites-team-Docs-%5FLayouts-Doc.aspx-sourc'
                                        ' (PDF extraction)',
                  'original_uri': None, 'file_name': 'Sample Design (Set A).docx'}
    assert vault.display_title(stored) == 'Stored Name.xlsx'  # the stored name needs no link
    assert vault.display_title(extraction) == 'Sample Design (Set A) (PDF extraction)'
    names = vault.note_names([docs[0], extraction])
    assert names['u1'] == 'Sample Design (Set A).docx' and names['u5'] == 'Sample Design (Set A) (PDF extraction)'
    base = {'source_type': 'sharepoint-docx', 'status': 'ok', 'sections': 0}
    fm = vault.front_matter({**docs[0], **base}, [], '2026-12-10')
    assert 'title: Sample Design (Set A).docx' in fm


def test_worksheet_rows_show_as_a_table_and_keep_the_json_lines_folded_when_asked():
    import json

    rows = [
        json.dumps({'worksheet': 'VAR1', 'row': 2, 'cells': [
            {'column': 'A', 'value': 'ECU', 'inferred_header': 'Device'},
            {'column': 'C', 'value': '123', 'formula': '=B2'}]}, ensure_ascii=False),
        json.dumps({'worksheet': 'VAR1', 'row': 3, 'cells': [
            {'column': 'A', 'value': 'a|b', 'hyperlink': 'https://x'}]}, ensure_ascii=False),
    ]
    out = vault.worksheet_tables('\n'.join(rows + ['Plain text']), raw_rows=True)
    assert '| Row | A — Device | C |' in out
    assert '| 2 | ECU | 123<br>Formula: =B2 |' in out
    assert r'| 3 | a\|b<br>Link: https://x |  |' in out
    assert '> ```json' in out and '> ' + rows[0] in out  # the facts stay as JSON lines, folded
    assert out.endswith('Plain text')
    assert vault.worksheet_tables('no rows here') == 'no rows here'


def test_vault_index_pages_list_every_section_a_term_occurs_in(export_dir, tmp_path):
    extra = _section(C, "c1", "Line › Reqs", "## Reqs\n\nMeets REQ-12 and req 12? No: REQ 12. "
                     "See [spec](http://x.test/REQ-99) for the hydraulic\nline.\n")
    with (export_dir / "sections.jsonl").open("a") as f:
        f.write(json.dumps(extra) + "\n")
    (export_dir / "terms.json").write_text(json.dumps({
        "id_prefixes": ["REQ"], "learned": ["red"],
        "concepts": [{"name": "Pump", "kind": "device", "aliases": ["pumps", "P"]}],
        "ontology": [{"name": "Hydraulics", "scheme": "eng", "definition": "Fluid power.",
                      "items": [{"uri": A, "score": 0.7}, {"section_id": "a1", "score": 0.61},
                                {"section_id": "not-exported", "score": 0.9}]}]}))
    phrases = vault.vault_index.read_terms_file(_write(tmp_path / "terms.txt",
                                                       "# chosen\nHydraulic line = line; the Line\n\n"))
    assert phrases == [{"name": "Hydraulic line", "aliases": ["line", "the Line"]}]
    result = vault.write_vault(export_dir, tmp_path / "v", phrases=phrases, max_refs=2)
    idx = tmp_path / "v" / "Pumps-line" / "_index"
    assert result["index_identifiers"] == 1 and result["index_phrases"] == 1
    ids = (idx / "Pumps-line identifiers.md").read_text()
    # REQ-12 and REQ 12 are one identifier; "req 12" is not (IDs are case-sensitive); a URL is not text
    assert "### REQ12\n\n2 mentions in 1 sections of 1 notes" in ids and "REQ99" not in ids
    assert "- [[Line#Reqs|Line › Reqs]] ×2" in ids
    concepts = (idx / "Pumps-line concepts.md").read_text()
    # "Pump" and "pump" of the second note; the first note's title section has no text; "P" is too short
    assert "### Pump\n\nalso: pumps, P · 2 mentions in 1 sections of 1 notes" in concepts
    assert "- [[Pump- P40 (2)|Pump: P40]] ×2" in concepts
    learned = (idx / "Pumps-line learned terms.md").read_text()
    assert "### red\n\n2 mentions in 1 sections of 1 notes" in learned
    phrase = (idx / "Pumps-line phrases.md").read_text()
    # every spelling counts for the phrase; the longest variant wins; the list is cut at --max-refs
    assert "### Hydraulic line\n\nalso: line, the Line · 4 mentions in 3 sections of 2 notes" in phrase
    # export order: the first note's section, then Line; the third section is cut by --max-refs
    assert "- [[Pump- P40#Hydraulics|Pump: P40 › Hydraulics]] ×2\n- [[Line|Line]]\n" \
           "- … and 1 more sections" in phrase
    topics = (idx / "Pumps-line topics.md").read_text()
    assert "### Line\n\n[[Line|note]] · 1 mentions" in topics
    assert "### Vendor\n\n[original ↗](https://vendor.example/docs) · 1 mentions" in topics
    assert "[[#B]] · [[#G]] · [[#L]] · [[#V]] · [[#W]]" in topics and "## G\n\n### Ghost" in topics
    onto = (idx / "Pumps-line ontology.md").read_text()
    # a document-level classification links to the note (its first section); unknown items are dropped
    assert "### Hydraulics\n\nscheme `eng` · Fluid power. · 2 sections of 1 notes\n\n" \
           "- [[Pump- P40|Pump: P40]] (score 0.70)\n" \
           "- [[Pump- P40#Hydraulics|Pump: P40 › Hydraulics]] (score 0.61)\n" in onto
    hub = (idx / "Pumps-line indexes.md").read_text()
    assert "[[Pumps-line topics|Topics]]" in hub
    assert "[[Pumps-line indexes|indexes]]" in (tmp_path / "v" / "Pumps-line" / "Pumps-line index.md").read_text()
    check = vault.check_vault(tmp_path / "v")
    assert check["ok"], check["problems"]


def test_vault_without_index_pages(export_dir, tmp_path):
    result = vault.write_vault(export_dir, tmp_path / "v", indexes=False)
    assert not (tmp_path / "v" / "Pumps-line" / "_index").exists() and "index_topics" not in result


def _write(path, text):
    path.write_text(text)
    return path


def test_own_text_keeps_each_section_once_and_links_stay_off_headings(export_dir, tmp_path):
    # the indexer's sections span their subtree: "Recovery" (offset 10) holds "Redesign" (offset 40)
    parent_text = "## Recovery\n\nKranz met staff.\n### Redesign\n\nThe Pump changed.\n"
    child_text = "### Redesign\n\nThe Pump changed.\n"
    assert len(parent_text.encode()) == 40 - 10 + len(child_text.encode())
    sections = [
        {"section_id": "p", "path": "D › Recovery", "offset": 10, "length": len(parent_text.encode()),
         "status": "ok", "text": parent_text},
        {"section_id": "c", "path": "D › Recovery › Redesign", "offset": 40, "length": len(child_text.encode()),
         "status": "ok", "text": child_text},
        {"section_id": "n", "path": "D › Notes", "offset": 99, "length": 0, "status": "no_passages", "text": ""},
    ]
    with (export_dir / "sections.jsonl").open("a") as f:
        for x in sections[:2]:
            f.write(json.dumps({**x, "uri": C, "section_id": "x" + x["section_id"],
                                "path": x["path"].replace("D ›", "Line ›")}) + "\n")
    vault.write_vault(export_dir, tmp_path / "v")
    line = (tmp_path / "v" / "Pumps-line" / "Line.md").read_text()
    assert line.count("Kranz met staff.") == 1 and line.count("The Pump changed.") == 1
    vault.own_text(sections)
    assert sections[0]["text"] == "## Recovery\n\nKranz met staff.\n" and sections[1]["text"] == child_text
    stats = __import__("collections").Counter()
    link = _link(A, "c", "Redesign", "Redesign", url="https://example.test/r")
    assert vault.place_links("### Redesign\n\nSee Redesign.\n", [link], None or _Linker(), stats) == \
        "### Redesign\n\nSee [Redesign](https://example.test/r).\n"


class _Linker:
    def render(self, link, text):
        return f"[{text}]({link['target_url']})", "external"


def test_links_are_the_shortest_name_and_resolve_from_any_folder(export_dir, tmp_path):
    vault.write_vault(export_dir, tmp_path / "v")
    root = tmp_path / "v"
    assert vault.check_vault(root)["ok"]
    # the same vault checked from the folder that holds the notes (opening it as the vault) is clean too
    assert vault.check_vault(root / "Pumps-line")["ok"]
    text = (root / "Pumps-line" / "Pump- P40.md").read_text()
    assert "[[Line|Line]]" in text and "Pumps-line/Line" not in text
    # a name two notes share keeps its folder: [[Pumps-line/Electrical|...]]-style only where it is needed
    assert "[[Pump- P40 (2)#Electrical#Wiring|valve]]" in text


def test_checker_accepts_root_qualified_links_and_flags_ambiguous_names(export_dir, tmp_path):
    vault.write_vault(export_dir, tmp_path / "v")
    root = tmp_path / "v"
    note = root / "Pumps-line" / "Pump- P40.md"
    note.write_text(note.read_text().replace("[[Line|Line]]", "[[Pumps-line/Line|Line]]", 1))
    check = vault.check_vault(root)
    assert check["ok"], check["problems"]
    # a second note called Line in another folder: the plain name is now ambiguous
    (root / "Other").mkdir()
    (root / "Other" / "Line.md").write_text("# Line\n")
    problems = vault.check_vault(root)["problems"]
    assert problems and {p["problem"] for p in problems} == {"ambiguous target"}


def test_second_scope_keeps_its_own_names_and_breaks_no_link(export_dir, tmp_path):
    vault.write_vault(export_dir, tmp_path / "v")
    # the same export again under another scope name: its "Line" is "Line (2)", so neither scope's link clashes
    other = tmp_path / "export2"
    import shutil
    shutil.copytree(export_dir, other)
    (other / "plan.json").write_text(json.dumps({"scope": "Pumps-two", "documents": []}))
    vault.write_vault(other, tmp_path / "v")
    root = tmp_path / "v"
    check = vault.check_vault(root)
    assert check["ok"], check["problems"]
    two = [p.read_text() for p in (root / "Pumps-two").glob("*.md") if p.name.startswith("Pump")]
    assert any("[[Line (2)|Line]]" in t for t in two)
    assert "[[Line|Line]]" in (root / "Pumps-line" / "Pump- P40.md").read_text()


def test_related_neighbours_skip_own_document_one_per_document_and_threshold():
    import numpy as np
    from docmem import vault_related

    def u(*v):
        v = np.asarray(v, dtype=np.float32)
        return v / np.linalg.norm(v)

    vecs = {"a1": u(1, 0, 0), "a2": u(0.99, 0.1, 0), "b2": u(0.95, 0.3, 0), "b3": u(0.9, 0.4, 0),
            "c0": u(0, 0, 1)}
    doc_of = {"a1": A, "a2": A, "b2": B, "b3": B, "c0": C}
    near = vault_related.nearest(vecs, doc_of, k=5, min_sim=0.5)
    # a1's closest is a2, its own document: skipped; one section of B only; C is below the threshold
    assert [sid for sid, _ in near["a1"]] == ["b2"]
    assert "c0" not in near
    assert vault_related.nearest(vecs, doc_of, k=0) == {}


def test_vault_related_line_after_each_section_resolves(export_dir, tmp_path):
    related = {"a2": [("b2", 0.81), ("c0", 0.7)], "c0": [("a2", 0.7)]}
    result = vault.write_vault(export_dir, tmp_path / "v", related=related)
    root = tmp_path / "v" / "Pumps-line"
    a = (root / "Pump- P40.md").read_text()
    assert ("## Motor\n\nRated 5.5 kW.\n\nRelated: [[Pump- P40 (2)#Electrical#Wiring|Pump: P40 › Wiring]] (0.81)"
            " · [[Line|Line]] (0.70)") in a
    assert "Related: [[Pump- P40#Motor|Pump: P40 › Motor]] (0.70)" in (root / "Line.md").read_text()
    assert result["related_lines"] == 2 and result["related_links"] == 3
    assert vault.check_vault(tmp_path / "v")["ok"]


# --- review remarks --------------------------------------------------------------------------------------------

class _Rows:
    """A stand-in vector table: counts the rows a query hands back, and honours `id IN (...)` filters."""

    def __init__(self, rows):
        self.rows, self.delivered, self.filter = rows, 0, None

    def count_rows(self):
        return len(self.rows)

    def query(self):
        self.filter = None
        return self

    def where(self, expr):
        import re
        self.filter = set(re.findall(r"'([^']*)'", expr))
        return self

    def limit(self, _n):
        return self

    def select(self, _cols):
        return self

    def to_list(self):
        out = [r for r in self.rows if self.filter is None or str(r["id"]) in self.filter]
        self.delivered += len(out)
        return out


def test_section_vectors_read_only_the_scopes_rows():
    import numpy as np

    from docmem import store, vault_related
    cent = _Rows([{"id": f"s{k}", "vector": np.ones(4, dtype=np.float32)} for k in range(2000)])
    pas = _Rows([{"id": f"p{k}", "vector": np.ones(4, dtype=np.float32)} for k in range(5000)])

    class KB:
        def _vectors(self, name):
            return cent if name == store.SECTION_CENTROIDS else pas

        def edges(self, rels):
            return [("p1", "x1", None, None), ("p2", "x1", None, None), ("p9", "s9999", None, None)]
    out = vault_related.section_vectors(KB(), ["s1", "s2", "x1"])
    assert set(out) == {"s1", "s2", "x1"}
    assert cent.delivered <= 3 and pas.delivered <= 2  # never the whole multi-project table


def test_nearest_in_blocks_equals_the_full_matrix():
    import numpy as np

    from docmem import vault_related
    rng = np.random.default_rng(3)
    vecs = {f"s{k}": (v := rng.normal(size=8).astype(np.float32)) / np.linalg.norm(v) for k in range(60)}
    doc_of = {s: f"d{k % 9}" for k, s in enumerate(sorted(vecs))}
    full = vault_related.nearest(vecs, doc_of, k=3, min_sim=0.1)
    assert vault_related.nearest(vecs, doc_of, k=3, min_sim=0.1, block=7) == full


def test_note_names_take_the_folder_when_files_share_a_name():
    docs = [{"uri": f"https://example.sharepoint.com/sites/p/Shared Documents/{d}/ICD.xlsx", "title": "ICD.xlsx",
             "original_uri": None} for d in ("SYS-A_B0", "SYS-A_B1", "Archive")]
    docs.append({"uri": "file:///x/a.md", "title": "Notes", "original_uri": None})
    docs.append({"uri": "file:///x/b.md", "title": "Notes", "original_uri": None})  # same folder: numbered
    names = vault.note_names(docs)
    assert [names[d["uri"]] for d in docs] == ["SYS-A_B0 - ICD.xlsx", "SYS-A_B1 - ICD.xlsx", "Archive - ICD.xlsx",
                                              "Notes", "Notes (2)"]


def test_vault_folders_are_private(export_dir, tmp_path):
    import os
    import stat
    vault.write_vault(export_dir, tmp_path / "v")
    for d in [tmp_path / "v", *(p for p in (tmp_path / "v").rglob("*") if p.is_dir())]:
        assert stat.S_IMODE(os.stat(d).st_mode) & 0o077 == 0, d


def test_worksheet_notes_hold_the_table_once_unless_raw_rows_are_asked():
    rows = [json.dumps({'worksheet': 'S', 'row': 2, 'cells': [{'column': 'A', 'value': '45 W'}]})]
    out = vault.worksheet_tables("\n".join(rows))
    assert "| 2 | 45 W |" in out and "```json" not in out and out.count("45 W") == 1
    assert "```json" in vault.worksheet_tables("\n".join(rows), raw_rows=True)


def test_ai_generated_vision_sections_are_flagged():
    sec = {"path": "Wiring diagram › AI-generated description", "status": "ok"}
    out = vault.section_block(sec, "Two boxes joined by a bus at 45 W.")
    assert "[!warning]" in out and "not from the source" in out and "45 W" in out


@pytest.mark.parametrize("uri,text,want", [
    ("file:///c/Eng/Archive/Spec.html", "Overview text.", "superseded"),
    ("file:///c/Eng/Old%20versions/Spec.html", "", "superseded"),
    ("file:///c/Eng/Drafts/Spec.html", "", "draft"),
    ("file:///c/Eng/Spec.html", "Revision B · Status: Superseded · Owner: X", "superseded"),
    ("file:///c/Eng/Spec.html", "Document status: Draft", "draft"),
    ("file:///c/Eng/Spec.html", "Revision C · Status: Approved", None),
    ("file:///c/Eng/Spec.html", "The archive of drafts is kept elsewhere.", None),
    ("https://x.sharepoint.com/sites/p/Shared Documents/Archive/ICD.xlsx", "", "superseded"),
])
def test_revision_status_from_folder_or_status_line(uri, text, want):
    doc = {"uri": uri, "title": "Spec", "original_uri": None}
    assert vault.revision_status(doc, [{"text": text, "status": "ok"}]) == want


def test_copies_are_one_document_in_two_formats():
    docs = [{"uri": "file:///c/Thermal/Thermal%20ICD.pdf", "title": "Thermal ICD", "original_uri": None},
            {"uri": "file:///c/Thermal/Thermal%20ICD.html", "title": "Thermal ICD", "original_uri": None},
            {"uri": "file:///c/Other/Thermal%20ICD.html", "title": "Thermal ICD", "original_uri": None},
            {"uri": "file:///c/Eng/Spec.docx", "title": "Spec.docx", "original_uri": None},
            {"uri": "docmem-docx:///c/Eng/Spec.docx", "title": "Spec.docx (PDF extraction)", "original_uri": None}]
    got = vault.same_documents(docs)
    assert got[docs[0]["uri"]] == [docs[1]["uri"]] and got[docs[1]["uri"]] == [docs[0]["uri"]]
    assert docs[2]["uri"] not in got  # another folder: another document
    assert got[docs[3]["uri"]] == [docs[4]["uri"]]


def test_notes_carry_revision_status_and_same_as(export_dir, tmp_path):
    vault.write_vault(export_dir, tmp_path / "v")
    for note in (tmp_path / "v").rglob("*.md"):
        text = note.read_text(encoding="utf-8")
        if text.startswith("---\n"):
            meta = yaml.safe_load(text[4:text.index("\n---\n", 4)])
            assert "revision_status" not in meta or meta["revision_status"] in ("superseded", "draft")


def test_same_documents_need_a_file_format_suffix():
    """`John_F._Kennedy` and `John_F._Kennedy_1960_campaign` share a stem only if `._Kennedy` were a suffix."""
    docs = [{"uri": f"https://en.wikipedia.org/w/index.php?oldid={i}", "title": t,
             "original_uri": f"https://en.wikipedia.org/wiki/{t.replace(' ', '_')}"}
            for i, t in enumerate(["John F. Kennedy", "John F. Kennedy 1960 campaign"])]
    assert vault.same_documents(docs) == {}


def test_a_docx_from_an_opaque_sharing_link_pairs_with_its_pdf_extraction():
    """An opaque sharing link names no file or folder; the extraction's URI names the bridge revision it came from."""
    docx = {"uri": "http://127.0.0.1:8080/w/index.php?oldid=12",
            "title": "SharePoint/example.sharepoint.com/:w:/s/proj/EaBcDeF", "original_uri": None}
    pdf = {"uri": "docmem-docx://127.0.0.1:8080/w/index.php?oldid=12&drive=d1&item=i1&version=3",
           "title": "SharePoint/example.sharepoint.com/:w:/s/proj/EaBcDeF (PDF extraction)", "original_uri": None}
    other = {"uri": "docmem-docx://127.0.0.1:8080/w/index.php?oldid=13&drive=d1&item=i2&version=1",
             "title": "SharePoint/example.sharepoint.com/:w:/s/proj/EzZz (PDF extraction)", "original_uri": None}
    got = vault.same_documents([docx, pdf, other])
    assert got[docx["uri"]] == [pdf["uri"]] and got[pdf["uri"]] == [docx["uri"]]
    assert other["uri"] not in got
