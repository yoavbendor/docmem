"""Tests for Visio .vsdx structure extraction."""
from __future__ import annotations

import io
import json
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import pytest

from docmem.vsdx_extract import (
    VsdxDiagramDoc,
    diagram_sidecar_path,
    extract_vsdx,
    extraction_stats,
    hints_by_page,
    page_hints,
    write_diagram_sidecar,
)

_NS = "http://schemas.microsoft.com/office/visio/2012/main"


def _page_xml(*, shapes: str, connects: str) -> str:
    return f"""<?xml version="1.0" encoding="utf-8"?>
<PageContents xmlns="{_NS}">
  <Shapes>
{shapes}
  </Shapes>
  <Connects>
{connects}
  </Connects>
</PageContents>
"""


def _shape(
    sid: str,
    text: str,
    *,
    name: str | None = None,
    oned: bool = False,
    children: str = "",
    with_geom: bool = True,
) -> str:
    name_attr = f' NameU="{name or f"Shape.{sid}"}"'
    oned_xml = "    <OneD/>\n" if oned else ""
    child_block = f"    <Shapes>\n{children}    </Shapes>\n" if children else ""
    geom_xml = ""
    if with_geom and not oned:
        geom_xml = """      <Cell N="PinX" V="2"/>
      <Cell N="PinY" V="2"/>
      <Cell N="Width" V="2"/>
      <Cell N="Height" V="1"/>
      <Cell N="LocPinX" V="1"/>
      <Cell N="LocPinY" V="0.5"/>
"""
    return f"""    <Shape ID="{sid}" Type="Shape"{name_attr}>
      <Text>{text}</Text>
{geom_xml}{oned_xml}{child_block}    </Shape>
"""


def _connector_shape(
    sid: str,
    begin: tuple[float, float],
    end: tuple[float, float],
    *,
    name: str | None = None,
) -> str:
    bx0, by0 = begin
    bx1, by1 = end
    name_attr = f' NameU="{name or f"Connector.{sid}"}"'
    return f"""    <Shape ID="{sid}" Type="Shape"{name_attr}>
      <OneD/>
      <Cell N="BeginX" V="{bx0}"/>
      <Cell N="BeginY" V="{by0}"/>
      <Cell N="EndX" V="{bx1}"/>
      <Cell N="EndY" V="{by1}"/>
    </Shape>
"""


def build_minimal_vsdx(
    *,
    page_name: str = "Bench Setup",
    extra_page: bool = False,
) -> bytes:
    box_a = _shape("1", "ECU Alpha")
    box_b = _shape("2", "ECU Beta")
    connector = _shape("3", "CAN-FD", oned=True)
    group_inner = _shape("5", "Sensor Pod", children=_shape("6", "Radar"))
    group = _shape("4", "", name="Group.4", children=group_inner)

    page1 = _page_xml(
        shapes="\n".join([box_a, box_b, connector, group]),
        connects="""    <Connect FromSheet="3" FromCell="BeginX" ToSheet="1" ToCell="Connections.X1"/>
    <Connect FromSheet="3" FromCell="EndX" ToSheet="2" ToCell="Connections.X1"/>""",
    )

    pages_xml = f"""<?xml version="1.0" encoding="utf-8"?>
<Pages xmlns="{_NS}">
  <Page ID="0" NameU="Page-1" Name="{page_name}"/>
"""
    if extra_page:
        pages_xml += f'  <Page ID="1" NameU="Page-2" Name="Page 2"/>\n'
    pages_xml += "</Pages>\n"

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("visio/pages/pages.xml", pages_xml)
        zf.writestr("visio/pages/page1.xml", page1)
        if extra_page:
            empty_page = _page_xml(shapes=_shape("10", "Lonely"), connects="")
            zf.writestr("visio/pages/page2.xml", empty_page)
    return buf.getvalue()


@pytest.fixture
def minimal_vsdx(tmp_path: Path) -> Path:
    p = tmp_path / "test_diagram.vsdx"
    p.write_bytes(build_minimal_vsdx())
    return p


def test_extract_vsdx_shapes_and_edge(minimal_vsdx: Path) -> None:
    doc = extract_vsdx(minimal_vsdx)
    assert doc.source == "test_diagram.vsdx"
    assert len(doc.pages) == 1
    page = doc.pages[0]
    assert page.page_name == "Bench Setup"
    assert page.page_num == 1

    texts = {s.text for s in page.shapes if s.text}
    assert "ECU Alpha" in texts
    assert "ECU Beta" in texts
    assert "Sensor Pod" in texts
    assert "Radar" in texts

    assert len(page.edges) == 1
    edge = page.edges[0]
    assert edge.from_id == "1"
    assert edge.to_id == "2"
    assert edge.label == "CAN-FD"
    assert edge.from_text == "ECU Alpha"
    assert edge.to_text == "ECU Beta"


def test_extract_vsdx_unresolved_single_endpoint(tmp_path: Path) -> None:
    page = _page_xml(
        shapes="\n".join([_shape("1", "A"), _shape("2", "B", oned=True)]),
        connects='    <Connect FromSheet="2" FromCell="BeginX" ToSheet="1" ToCell="X"/>',
    )
    p = tmp_path / "partial.vsdx"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("visio/pages/pages.xml", f'<Pages xmlns="{_NS}"><Page Name="P1"/></Pages>')
        zf.writestr("visio/pages/page1.xml", page)
    p.write_bytes(buf.getvalue())

    doc = extract_vsdx(p)
    assert doc.pages[0].edges == []
    assert len(doc.pages[0].unresolved_edges) == 1
    assert doc.pages[0].unresolved_edges[0].reason == "missing_box_endpoint"


def test_page_hints_truncation() -> None:
    doc = VsdxDiagramDoc(
        source="x.vsdx",
        pages=[],
    )
    from docmem.vsdx_extract import VsdxEdge, VsdxPage, VsdxShape

    shapes = [
        VsdxShape(id=str(i), name=f"S{i}", text=f"Label {i}")
        for i in range(300)
    ]
    doc.pages.append(
        VsdxPage(
            page_num=1,
            page_name="Big",
            shapes=shapes,
            edges=[VsdxEdge("c1", "1", "2", label="link")],
        )
    )
    hints = page_hints(doc, 1, max_shapes=50, max_bytes=2000)
    assert len(hints["shapes"]) <= 50
    assert hints.get("shapes_truncated") is True
    assert len(hints["edges"]) == 1


def test_write_and_load_diagram_sidecar(tmp_path: Path, minimal_vsdx: Path) -> None:
    doc = extract_vsdx(minimal_vsdx)
    md = tmp_path / "diagram.md"
    md.write_text("# test\n", encoding="utf-8")
    sidecar = write_diagram_sidecar(md, doc)
    assert sidecar == diagram_sidecar_path(md)
    data = json.loads(sidecar.read_text(encoding="utf-8"))
    assert data["schema_version"] == 2
    assert data["extractor"] == "vsdx_extract"
    assert data["pages"][0]["edge_count"] == 1


def test_hints_by_page(minimal_vsdx: Path) -> None:
    doc = extract_vsdx(minimal_vsdx)
    by_page = hints_by_page(doc)
    assert 1 in by_page
    assert by_page[1]["page_name"] == "Bench Setup"
    assert len(by_page[1]["edges"]) == 1


def test_multi_page_order(tmp_path: Path) -> None:
    p = tmp_path / "multi.vsdx"
    p.write_bytes(build_minimal_vsdx(extra_page=True))
    doc = extract_vsdx(p)
    assert len(doc.pages) == 2
    assert doc.pages[0].page_name == "Bench Setup"
    assert doc.pages[1].page_name == "Page 2"


def test_connect_label_endpoint(tmp_path: Path) -> None:
    """Text shape glued to a connector end is recorded as a text binding."""
    box_a = _shape("10", "ECU Alpha")
    label = _shape("12", "10GbE", with_geom=False)
    connector = _shape("13", "", name="Dynamic connector.13", with_geom=False)
    page = _page_xml(
        shapes="\n".join([box_a, label, connector]),
        connects="""    <Connect FromSheet="13" FromCell="BeginX" ToSheet="10" ToCell="Connections.X1"/>
    <Connect FromSheet="13" FromCell="EndX" ToSheet="12" ToCell="Connections.X1"/>""",
    )
    p = tmp_path / "label_endpoint.vsdx"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("visio/pages/pages.xml", f'<Pages xmlns="{_NS}"><Page Name="P1"/></Pages>')
        zf.writestr("visio/pages/page1.xml", page)
    p.write_bytes(buf.getvalue())

    doc = extract_vsdx(p)
    page_out = doc.pages[0]
    assert any(b.text_id == "12" and b.text == "10GbE" and b.method == "connect" for b in page_out.text_bindings)


def test_label_anchored_resolves_host_box(tmp_path: Path) -> None:
    """Label glued to one connector end resolves to its host box; other end stays explicit."""
    host = _shape("20", "", name="ECU.Host")
    label = _shape(
        "21",
        "CAN FD 1",
    ).replace('<Cell N="PinX" V="2"/>', '<Cell N="PinX" V="2.05"/>').replace(
        '<Cell N="PinY" V="2"/>', '<Cell N="PinY" V="2.05"/>'
    ).replace('<Cell N="Width" V="2"/>', '<Cell N="Width" V="0.2"/>').replace(
        '<Cell N="Height" V="1"/>', '<Cell N="Height" V="0.1"/>'
    )
    peer = _shape("22", "Peer ECU").replace('<Cell N="PinX" V="2"/>', '<Cell N="PinX" V="6"/>')
    connector = _connector_shape("23", (2.05, 2.05), (6.0, 2.0))
    page = _page_xml(
        shapes="\n".join([host, label, peer, connector]),
        connects="""    <Connect FromSheet="23" FromCell="BeginX" ToSheet="21" ToCell="Connections.X1"/>
    <Connect FromSheet="23" FromCell="EndX" ToSheet="22" ToCell="Connections.X1"/>""",
    )
    p = tmp_path / "label_host.vsdx"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("visio/pages/pages.xml", f'<Pages xmlns="{_NS}"><Page Name="P1"/></Pages>')
        zf.writestr("visio/pages/page1.xml", page)
    p.write_bytes(buf.getvalue())

    doc = extract_vsdx(p)
    page_out = doc.pages[0]
    assert len(page_out.edges) == 1
    edge = page_out.edges[0]
    assert edge.to_id == "22"
    assert "CAN FD 1" in edge.label
    assert edge.method in ("label_host", "label_ray", "connect", "snap_bbox")


def test_one_sided_connect_peer_snap(tmp_path: Path) -> None:
    """Open connector end resolves from the known host along the wire."""
    host = _shape("40", "Camera Pod")
    label = _shape("41", "Output").replace('<Cell N="PinX" V="2"/>', '<Cell N="PinX" V="2.05"/>').replace(
        '<Cell N="PinY" V="2"/>', '<Cell N="PinY" V="2.05"/>'
    ).replace('<Cell N="Width" V="2"/>', '<Cell N="Width" V="0.2"/>').replace(
        '<Cell N="Height" V="1"/>', '<Cell N="Height" V="0.08"/>'
    )
    peer = _shape("42", "Splitter ECU").replace('<Cell N="PinX" V="2"/>', '<Cell N="PinX" V="8"/>')
    connector = _connector_shape("43", (2.05, 2.05), (8.0, 5.0))
    page = _page_xml(
        shapes="\n".join([host, label, peer, connector]),
        connects="""    <Connect FromSheet="43" FromCell="BeginX" ToSheet="41" ToCell="Connections.X1"/>""",
    )
    p = tmp_path / "peer_snap.vsdx"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("visio/pages/pages.xml", f'<Pages xmlns="{_NS}"><Page Name="P1"/></Pages>')
        zf.writestr("visio/pages/page1.xml", page)
    p.write_bytes(buf.getvalue())

    doc = extract_vsdx(p)
    page_out = doc.pages[0]
    assert len(page_out.edges) == 1
    edge = page_out.edges[0]
    assert edge.to_id == "42"
    assert "Output" in edge.label
    assert edge.method in ("peer_snap", "label_host", "snap_bbox")


def test_same_host_pin_labels_stay_unresolved(tmp_path: Path) -> None:
    host = _shape("30", "USB Relay")
    in7 = _shape(
        "31",
        "in 7",
        with_geom=True,
    ).replace('<Cell N="Width" V="2"/>', '<Cell N="Width" V="0.15"/>').replace(
        '<Cell N="Height" V="1"/>', '<Cell N="Height" V="0.08"/>'
    )
    in8 = _shape(
        "32",
        "in 8",
        with_geom=True,
    ).replace('<Cell N="PinY" V="2"/>', '<Cell N="PinY" V="2.12"/>').replace(
        '<Cell N="Width" V="2"/>', '<Cell N="Width" V="0.15"/>'
    ).replace('<Cell N="Height" V="1"/>', '<Cell N="Height" V="0.08"/>')
    connector = _connector_shape("33", (2.0, 2.02), (2.0, 2.12))
    page = _page_xml(
        shapes="\n".join([host, in7, in8, connector]),
        connects="""    <Connect FromSheet="33" FromCell="BeginX" ToSheet="31" ToCell="Connections.X1"/>
    <Connect FromSheet="33" FromCell="EndX" ToSheet="32" ToCell="Connections.X1"/>""",
    )
    p = tmp_path / "pin_labels.vsdx"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("visio/pages/pages.xml", f'<Pages xmlns="{_NS}"><Page Name="P1"/></Pages>')
        zf.writestr("visio/pages/page1.xml", page)
    p.write_bytes(buf.getvalue())

    doc = extract_vsdx(p)
    page_out = doc.pages[0]
    assert page_out.edges == []
    assert len(page_out.unresolved_edges) == 1
    assert page_out.unresolved_edges[0].reason == "same_host_pin_labels"


def test_page_hints_keeps_shapes_on_large_page() -> None:
    doc = VsdxDiagramDoc(source="x.vsdx", pages=[])
    from docmem.vsdx_extract import VsdxEdge, VsdxPage, VsdxShape

    shapes = [VsdxShape(id=str(i), name=f"S{i}", text=f"Label {i}") for i in range(300)]
    edges = [
        VsdxEdge(
            f"c{i}",
            str(i),
            str(i + 1),
            label=f"medium-{i}",
            from_text=f"From {i}",
            to_text=f"To {i+1}",
        )
        for i in range(120)
    ]
    doc.pages.append(VsdxPage(page_num=1, page_name="Big", shapes=shapes, edges=edges))
    hints = page_hints(doc, 1, max_shapes=200, max_bytes=8000)
    assert len(hints["shapes"]) > 0
    assert len(hints["edges"]) > 0


def test_extraction_stats_structure(minimal_vsdx: Path) -> None:
    doc = extract_vsdx(minimal_vsdx)
    stats = extraction_stats(doc)
    assert stats["totals"]["edges"] >= 1
    assert "binding_methods" in stats
    assert stats["pages"][0]["edges_with_label"] >= 1


def test_nameless_inner_box_ports_roll_to_labeled_part(tmp_path: Path) -> None:
    """Port labels on a nameless inner box belong to the enclosing labeled part."""
    port = _shape("11", "12V")
    inner = _shape("10", "", name="Inner.10", children=port)
    outer = _shape("9", "ECU Gamma", children=inner)
    peer = _shape("2", "ECU Beta")
    connector = _connector_shape("12", (2.0, 2.0), (5.0, 2.0))
    page = _page_xml(
        shapes="\n".join([outer, peer, connector]),
        connects="""    <Connect FromSheet="12" FromCell="BeginX" ToSheet="10" ToCell="Connections.X1"/>
    <Connect FromSheet="12" FromCell="EndX" ToSheet="2" ToCell="Connections.X1"/>""",
    )
    vsdx = tmp_path / "nested_ports.vsdx"
    pages_xml = f"""<?xml version="1.0" encoding="utf-8"?>
<Pages xmlns="{_NS}">
  <Page ID="0" NameU="Page-1" Name="Bench"/>
</Pages>
"""
    with zipfile.ZipFile(vsdx, "w") as zf:
        zf.writestr("visio/pages/pages.xml", pages_xml)
        zf.writestr("visio/pages/page1.xml", page)

    doc = extract_vsdx(vsdx)
    page_out = doc.pages[0]
    outer_shape = next(s for s in page_out.shapes if s.text.strip() == "ECU Gamma")
    assert "12V" in outer_shape.host_labels
    assert page_out.host_owners.get("10") == "9"
    edge = next(e for e in page_out.edges + page_out.inferred_edges if e.connector_id == "12")
    assert edge.from_text == "ECU Gamma"
    assert edge.to_text == "ECU Beta"


# ---------------------------------------------------------------- small devices, such as the icons of a network drawing


def _sized(sid: str, text: str, x: float, y: float, w: float, h: float, extra: str = "") -> str:
    cells = "".join(f'<Cell N="{n}" V="{v}"/>' for n, v in (("PinX", x), ("PinY", y), ("Width", w), ("Height", h)))
    return f'<Shape ID="{sid}" Type="Shape">{cells}{extra}<Text>{text}</Text></Shape>'


def _network(tmp_path: Path, zone: str = "") -> None:
    """A core box and two device icons, of which each line names its ends; the icons may stand in a zone."""
    at = {"1": (2.0, 5.0), "2": (6.0, 5.0), "3": (6.0, 3.0)}
    shapes = [_sized("1", "Core", *at["1"], 1.5, 1.5), _sized("2", "10.0.0.2", *at["2"], 0.5, 0.4), _sized("3", "10.0.0.3", *at["3"], 0.5, 0.4)]
    if zone:
        mark = '<Section N="User"><Row N="msvStructureType"><Cell N="Value" V="Container"/></Row></Section>' if zone == "container" else ""
        shapes.insert(0, _sized("9", "Zone", 6.0, 4.0, 3.0, 4.0, mark))
    ends = [("10", "1", "2"), ("11", "1", "3")] + ([("12", "2", "3")] if zone != "container" else [])
    connects = "".join(f'<Connect FromSheet="{c}" FromCell="BeginX" ToSheet="{a}" ToCell="PinX"/>'
                       f'<Connect FromSheet="{c}" FromCell="EndX" ToSheet="{b}" ToCell="PinX"/>' for c, a, b in ends)
    page = _page_xml(shapes="\n".join(shapes + [_connector_shape(c, at[a], at[b]) for c, a, b in ends]), connects=connects)
    p = tmp_path / "network.vsdx"
    with zipfile.ZipFile(p, "w") as zf:
        zf.writestr("visio/pages/pages.xml", f'<Pages xmlns="{_NS}"><Page Name="P1"/></Pages>')
        zf.writestr("visio/pages/page1.xml", page)
    edges = extract_vsdx(p).pages[0].edges
    assert all((e.method, e.confidence) == ("connect", "high") for e in edges)
    assert {e.connector_id: (e.from_id, e.to_id) for e in edges} == {c: (a, b) for c, a, b in ends}


@pytest.mark.parametrize("zone", ["", "box", "container"])
def test_a_line_ends_at_the_small_device_it_is_glued_to(tmp_path: Path, zone: str) -> None:
    _network(tmp_path, zone)


def test_a_group_has_its_own_place_and_size() -> None:
    from docmem.vsdx_extract import _shape_bbox

    child = '<Shapes><Shape ID="2"><Cell N="PinX" V="0.1"/><Cell N="PinY" V="0.1"/><Cell N="Width" V="0.2"/><Cell N="Height" V="0.2"/></Shape></Shapes>'
    group = ET.fromstring(f'<Shape ID="1"><Cell N="PinX" V="5"/><Cell N="PinY" V="5"/><Cell N="Width" V="2"/><Cell N="Height" V="2"/>{child}</Shape>')
    assert _shape_bbox(group) == (4.0, 4.0, 6.0, 6.0)
