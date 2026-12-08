"""The ReqIF 1.2 reader (docmem.reqif): one section per requirement, headed by its ID."""
import io
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from docmem import readers, scan, sources  # noqa: E402
from docmem.reqif import reqif_markdown  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "reqif"
POLARION = FIXTURES / "polarion_like.reqif"
DOORS = FIXTURES / "doors_like.reqif"


def _render(path: Path) -> str:
    return reqif_markdown(path.read_bytes(), path)


def _lines(md: str) -> list[str]:
    return md.splitlines()


def test_reader_is_registered_with_suffixes():
    r = readers.get("reqif")
    assert r is not None and r.name == "reqif-md/1"
    assert set(r.suffixes) == {".reqif", ".reqifz"}


def test_polarion_requirement_headed_by_its_id_with_text_after():
    md = _render(POLARION)
    lines = _lines(md)
    assert lines[0] == "# Pump system requirements"
    assert "## System Requirements" in lines
    i = lines.index("### PRJ-101 Flow rate")
    body = "\n".join(lines[i + 1:i + 20])
    assert "The pump shall deliver at least **40 m3/h** at 6 bar" in body
    assert "- water at 20 C" in body and "- inlet pressure of 1 bar" in body
    assert "| Duty | Flow |" in body and "| Peak | 48 m3/h |" in body


def test_polarion_enum_rendered_by_long_name_and_relations_both_ways():
    md = _render(POLARION)
    assert "- **Status:** Approved" in md
    assert "- **← relates to:** PRJ-102 Motor rating" in md
    assert "- **← verifies:** PRJ-103 Flow test" in md
    assert "- **relates to →** PRJ-101 Flow rate" in md
    assert "- **verifies →** PRJ-101 Flow rate" in md
    assert "EV-STATUS" not in md


def test_polarion_child_requirement_is_one_level_deeper():
    lines = _lines(_render(POLARION))
    assert "#### PRJ-103 Flow test" in lines
    assert lines.index("#### PRJ-103 Flow test") > lines.index("### PRJ-101 Flow rate")


def test_unplaced_objects_go_under_their_own_section_at_level_three():
    lines = _lines(_render(POLARION))
    i = lines.index("## Unplaced requirements")
    assert lines[i + 2] == "### PRJ-999 Orphan requirement"
    assert "Not placed in any document." in lines[i + 3:]
    assert not any(ln.startswith("### PRJ-101") for ln in lines[i:])


def test_doors_hierarchy_depth_maps_to_heading_levels():
    lines = _lines(_render(DOORS))
    assert lines[0] == "# Module Power Supply"
    assert "## Module Power Supply" in lines
    assert "### 1 Power" in lines
    assert "#### 2 Supply" in lines
    assert "##### 3 Input voltage" in lines
    assert "The supply shall accept **400 V** three phase input." in lines
    assert not any(ln.startswith("## Unplaced") for ln in lines)


def test_reqifz_bundle_renders_every_reqif_member_in_name_order(tmp_path):
    bundle = tmp_path / "bundle.reqifz"
    with zipfile.ZipFile(bundle, "w") as z:
        z.writestr("polarion_like.reqif", POLARION.read_bytes())
        z.writestr("doors_like.reqif", DOORS.read_bytes())
        z.writestr("attachments/img.png", b"\x89PNG dummy")
    md = reqif_markdown(bundle.read_bytes(), bundle)
    lines = _lines(md)
    assert "### PRJ-101 Flow rate" in lines and "##### 3 Input voltage" in lines
    assert lines.index("# Module Power Supply") < lines.index("# Pump system requirements")
    assert "img.png" not in md


def test_render_is_deterministic():
    for f in (POLARION, DOORS):
        assert _render(f) == _render(f)
    assert _render(POLARION).endswith("\n") and not _render(POLARION).endswith("\n\n")
    assert "\r" not in _render(POLARION)


def test_malformed_xml_raises_value_error(tmp_path):
    bad = tmp_path / "broken.reqif"
    bad.write_bytes(b"<REQ-IF><CORE-CONTENT>")
    with pytest.raises(ValueError, match="not well-formed"):
        reqif_markdown(bad.read_bytes(), bad)


def test_non_reqif_xml_raises_value_error(tmp_path):
    other = tmp_path / "other.reqif"
    other.write_bytes(b"<html><body>hi</body></html>")
    with pytest.raises(ValueError, match="not a ReqIF document"):
        reqif_markdown(other.read_bytes(), other)


@pytest.mark.parametrize("fixture", [POLARION, DOORS], ids=["polarion", "doors"])
def test_scan_passages_carry_the_requirement_id_and_read_back(fixture):
    r = readers.get("reqif")
    recs = list(scan.scan_file(fixture, 40, 80, reader=r))
    doc_sha = recs[0]["sha256"]
    passages = [x for x in recs if x["type"] == "passage"]
    assert passages
    for p in passages:
        text, status = sources.read_span(p["uri"], p["offset"], p["length"], p["sha256"], extractor=r.name,
                                         doc_sha256=doc_sha)
        assert status == "ok" and text == p["text"]
    if fixture == POLARION:
        assert any("PRJ-101" in " ".join(p["path"]) for p in passages)
    else:
        assert any("3 Input voltage" in " ".join(p["path"]) for p in passages)
