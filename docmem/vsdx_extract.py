"""Extract compact diagram structure from Visio ``.vsdx`` files (stdlib OPC/XML only)."""
from __future__ import annotations

import io
import json
import logging
import math
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal
from xml.etree import ElementTree as ET

import html

def _plain_label(raw: str) -> str:
    if not raw:
        return ""
    s = html.unescape(raw)
    s = re.sub(r"<br\s*/?>", "\n", s, flags=re.I)
    s = re.sub(r"<[^>]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()

log = logging.getLogger("docmem.vsdx_extract")

SCHEMA_VERSION = 2
EXTRACTOR_NAME = "vsdx_extract"
DEFAULT_HINTS_MAX_BYTES = 8_000
DEFAULT_HINTS_MAX_SHAPES = 200
DEFAULT_HINTS_MAX_EDGES = 120

# Geometry / classification thresholds (Visio page units).
SNAP_CP_DIST = 0.12
SNAP_BOX_DIST = 0.15
SNAP_BOX_MARGIN_RATIO = 2.0
CONTAIN_RATIO = 0.80
LABEL_MAX_CHARS = 35
LABEL_MAX_AREA = 0.35
PART_MIN_SIDE = 0.2  # a shape with text that is smaller than this in one direction is a pin label
BOX_MIN_AREA = 0.40
PEER_SNAP_EXTENT_MULT = 4.0
SEGMENT_SNAP_PEER_MULT = 4.0
LABEL_NEAREST_MULT = 1.25

EndpointKind = Literal["box", "label", "connector", "unknown"]
BindingMethod = Literal[
    "connect", "contain", "snap_cp", "snap_bbox", "label_host", "label_ray", "peer_snap", "connector_text"
]
Confidence = Literal["high", "medium", "low"]


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _shape_text(shape: ET.Element) -> str:
    text_el = _find_child(shape, "Text")
    if text_el is None:
        return ""
    parts: list[str] = []
    if text_el.text:
        parts.append(text_el.text)
    for child in text_el:
        if child.text:
            parts.append(child.text)
        if child.tail:
            parts.append(child.tail)
    return _plain_label("".join(parts))


def _find_child(parent: ET.Element, local_name: str) -> ET.Element | None:
    for child in parent:
        if _local(child.tag) == local_name:
            return child
    return None


def _find_children(parent: ET.Element, local_name: str) -> list[ET.Element]:
    return [c for c in parent if _local(c.tag) == local_name]


def _shape_cells(shape: ET.Element) -> dict[str, str]:
    """The cells of the shape itself. Those of the shapes in a group are not the group's."""
    out: dict[str, str] = {}
    todo = [shape]
    while todo:
        for c in todo.pop():
            if _local(c.tag) == "Cell" and c.get("N"):
                out[c.get("N")] = c.get("V")
            elif _local(c.tag) != "Shapes":
                todo.append(c)
    return out


def _shape_bbox(shape: ET.Element) -> tuple[float, float, float, float] | None:
    c = _shape_cells(shape)
    try:
        pinx, piny = float(c["PinX"]), float(c["PinY"])
        w, h = float(c.get("Width", 0)), float(c.get("Height", 0))
        locx = float(c.get("LocPinX", w / 2))
        locy = float(c.get("LocPinY", h / 2))
        x0, y0 = pinx - locx, piny - locy
        return x0, y0, x0 + w, y0 + h
    except (KeyError, TypeError, ValueError):
        return None


def _bbox_area(bbox: tuple[float, float, float, float]) -> float:
    return max(0.0, bbox[2] - bbox[0]) * max(0.0, bbox[3] - bbox[1])


def _shape_segment(shape: ET.Element) -> tuple[float, float, float, float] | None:
    c = _shape_cells(shape)
    try:
        return (
            float(c["BeginX"]),
            float(c["BeginY"]),
            float(c["EndX"]),
            float(c["EndY"]),
        )
    except (KeyError, TypeError, ValueError):
        return None


def _connection_points(shape: ET.Element) -> list[tuple[float, float]]:
    c = _shape_cells(shape)
    try:
        pinx, piny = float(c["PinX"]), float(c["PinY"])
        locx = float(c.get("LocPinX", 0))
        locy = float(c.get("LocPinY", 0))
        ox, oy = pinx - locx, piny - locy
    except (KeyError, TypeError, ValueError):
        return []
    pts: list[tuple[float, float]] = []
    for sec in shape.iter():
        if _local(sec.tag) != "Section" or sec.get("N") != "Connection":
            continue
        for row in sec:
            if _local(row.tag) != "Row":
                continue
            x = y = None
            for cell in row:
                if _local(cell.tag) != "Cell":
                    continue
                if cell.get("N") == "X":
                    x = float(cell.get("V", 0))
                if cell.get("N") == "Y":
                    y = float(cell.get("V", 0))
            if x is not None and y is not None:
                pts.append((ox + x, oy + y))
    return pts


def _dist_point_rect(px: float, py: float, rect: tuple[float, float, float, float]) -> float:
    x0, y0, x1, y1 = rect
    dx = max(x0 - px, 0.0, px - x1)
    dy = max(y0 - py, 0.0, py - y1)
    return math.hypot(dx, dy)


def _overlap_ratio(
    inner: tuple[float, float, float, float],
    outer: tuple[float, float, float, float],
) -> float:
    ix0 = max(inner[0], outer[0])
    iy0 = max(inner[1], outer[1])
    ix1 = min(inner[2], outer[2])
    iy1 = min(inner[3], outer[3])
    if ix1 <= ix0 or iy1 <= iy0:
        return 0.0
    inner_area = max(0.0, inner[2] - inner[0]) * max(0.0, inner[3] - inner[1])
    if inner_area <= 0:
        return 0.0
    return (ix1 - ix0) * (iy1 - iy0) / inner_area


@dataclass
class _ShapeGeom:
    id: str
    element: ET.Element
    text: str
    name: str
    bbox: tuple[float, float, float, float] | None
    area: float
    connection_points: list[tuple[float, float]]
    segment: tuple[float, float, float, float] | None
    is_connector: bool
    is_group: bool
    is_area: bool = False  # a zone or container drawn around parts: no end of a connection to one of them

    @property
    def kind(self) -> EndpointKind:
        if self.is_connector:
            return "connector"
        t = self.text.strip()
        if not t:
            # Untexted rectangles are usually component boxes in Visio exports.
            if self.bbox is not None and self.area > 0:
                return "box"
            return "unknown"
        if self.is_group or self.area >= BOX_MIN_AREA:
            return "box"
        # Component names without size cells (minimal fixtures / some exports).
        if len(t) > 20:
            return "box"
        if len(t) <= LABEL_MAX_CHARS and self.area < LABEL_MAX_AREA:
            return "label"
        return "box"


@dataclass
class VsdxShape:
    id: str
    name: str
    text: str
    master: str | None = None
    is_group: bool = False
    parent_id: str | None = None
    host_labels: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "id": self.id,
            "name": self.name,
            "text": self.text,
        }
        if self.master:
            d["master"] = self.master
        if self.is_group:
            d["is_group"] = True
        if self.parent_id:
            d["parent_id"] = self.parent_id
        if self.host_labels:
            d["host_labels"] = self.host_labels
        return d


@dataclass
class VsdxEdge:
    connector_id: str
    from_id: str
    to_id: str
    label: str = ""
    from_text: str = ""
    to_text: str = ""
    method: str = "connect"
    confidence: Confidence = "high"
    inferred: bool = False

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "connector_id": self.connector_id,
            "from_id": self.from_id,
            "to_id": self.to_id,
            "label": self.label,
            "from_text": self.from_text,
            "to_text": self.to_text,
            "method": self.method,
            "confidence": self.confidence,
        }
        if self.inferred:
            d["inferred"] = True
        return d


@dataclass
class VsdxUnresolvedEdge:
    connector_id: str
    reason: str
    endpoint_ids: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "connector_id": self.connector_id,
            "reason": self.reason,
        }
        if self.endpoint_ids:
            d["endpoint_ids"] = self.endpoint_ids
        return d


@dataclass
class VsdxTextBinding:
    text_id: str
    text: str
    bound_to: str
    method: BindingMethod
    confidence: Confidence

    def to_dict(self) -> dict[str, Any]:
        return {
            "text_id": self.text_id,
            "text": self.text,
            "bound_to": self.bound_to,
            "method": self.method,
            "confidence": self.confidence,
        }


@dataclass
class VsdxPage:
    page_num: int
    page_name: str
    shapes: list[VsdxShape] = field(default_factory=list)
    edges: list[VsdxEdge] = field(default_factory=list)
    inferred_edges: list[VsdxEdge] = field(default_factory=list)
    unresolved_edges: list[VsdxUnresolvedEdge] = field(default_factory=list)
    text_bindings: list[VsdxTextBinding] = field(default_factory=list)
    host_owners: dict[str, str] = field(default_factory=dict)
    file: str = ""  # its name in the zip
    empty: bool = False  # it has no shapes at all; ``shapes`` leaves out those without text

    @property
    def shape_count(self) -> int:
        return len(self.shapes)

    @property
    def edge_count(self) -> int:
        return len(self.edges)

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "page_num": self.page_num,
            "page_name": self.page_name,
            "shape_count": self.shape_count,
            "edge_count": self.edge_count,
            "inferred_edge_count": len(self.inferred_edges),
            "shapes": [s.to_dict() for s in self.shapes],
            "edges": [e.to_dict() for e in self.edges],
            "inferred_edges": [e.to_dict() for e in self.inferred_edges],
            "unresolved_edges": [u.to_dict() for u in self.unresolved_edges],
            "text_bindings": [b.to_dict() for b in self.text_bindings],
        }
        if self.host_owners:
            out["host_owners"] = dict(self.host_owners)
        return out


@dataclass
class VsdxDiagramDoc:
    source: str
    pages: list[VsdxPage] = field(default_factory=list)
    schema_version: int = SCHEMA_VERSION
    extractor: str = EXTRACTOR_NAME

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "source": self.source,
            "extractor": self.extractor,
            "pages": [p.to_dict() for p in self.pages],
        }


def diagram_sidecar_path(md_path: Path) -> Path:
    return md_path.with_name(f"{md_path.stem}.docmem-diagram.json")


def write_diagram_sidecar(md_path: Path, doc: VsdxDiagramDoc) -> Path:
    sidecar = diagram_sidecar_path(md_path)
    sidecar.write_text(
        json.dumps(doc.to_dict(), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return sidecar


def load_diagram_sidecar(md_path: Path) -> VsdxDiagramDoc | None:
    sidecar = diagram_sidecar_path(md_path)
    if not sidecar.is_file():
        return None
    try:
        data = json.loads(sidecar.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    pages = []
    for p in data.get("pages", []):
        pages.append(
            VsdxPage(
                page_num=int(p["page_num"]),
                page_name=str(p.get("page_name", "")),
                shapes=[
                    VsdxShape(
                        id=str(s["id"]),
                        name=str(s.get("name", "")),
                        text=str(s.get("text", "")),
                        master=s.get("master"),
                        is_group=bool(s.get("is_group", False)),
                        parent_id=s.get("parent_id"),
                        host_labels=list(s.get("host_labels", [])),
                    )
                    for s in p.get("shapes", [])
                ],
                edges=[
                    VsdxEdge(
                        connector_id=str(e["connector_id"]),
                        from_id=str(e["from_id"]),
                        to_id=str(e["to_id"]),
                        label=str(e.get("label", "")),
                        from_text=str(e.get("from_text", "")),
                        to_text=str(e.get("to_text", "")),
                        method=str(e.get("method", "connect")),
                        confidence=e.get("confidence", "high"),  # type: ignore[arg-type]
                        inferred=bool(e.get("inferred", False)),
                    )
                    for e in p.get("edges", [])
                ],
                inferred_edges=[
                    VsdxEdge(
                        connector_id=str(e["connector_id"]),
                        from_id=str(e["from_id"]),
                        to_id=str(e["to_id"]),
                        label=str(e.get("label", "")),
                        from_text=str(e.get("from_text", "")),
                        to_text=str(e.get("to_text", "")),
                        method=str(e.get("method", "snap_bbox")),
                        confidence=e.get("confidence", "medium"),  # type: ignore[arg-type]
                        inferred=True,
                    )
                    for e in p.get("inferred_edges", [])
                ],
                unresolved_edges=[
                    VsdxUnresolvedEdge(
                        connector_id=str(u["connector_id"]),
                        reason=str(u.get("reason", "")),
                        endpoint_ids=[str(x) for x in u.get("endpoint_ids", [])],
                    )
                    for u in p.get("unresolved_edges", [])
                ],
                text_bindings=[
                    VsdxTextBinding(
                        text_id=str(b["text_id"]),
                        text=str(b["text"]),
                        bound_to=str(b["bound_to"]),
                        method=b.get("method", "connect"),  # type: ignore[arg-type]
                        confidence=b.get("confidence", "high"),  # type: ignore[arg-type]
                    )
                    for b in p.get("text_bindings", [])
                ],
                host_owners={str(k): str(v) for k, v in (p.get("host_owners") or {}).items()},
            )
        )
    return VsdxDiagramDoc(
        source=str(data.get("source", "")),
        pages=pages,
        schema_version=int(data.get("schema_version", SCHEMA_VERSION)),
        extractor=str(data.get("extractor", EXTRACTOR_NAME)),
    )


def _page_sort_key(name: str) -> tuple[int, str]:
    m = re.search(r"page(\d+)\.xml$", name, re.I)
    if m:
        return (int(m.group(1)), name)
    return (0, name)


def _read_page_names(zf: zipfile.ZipFile) -> dict[int, str]:
    names: dict[int, str] = {}
    try:
        raw = zf.read("visio/pages/pages.xml")
    except KeyError:
        return names
    root = ET.fromstring(raw)
    for idx, page_el in enumerate(_find_children(root, "Page"), start=1):
        display = page_el.get("Name") or page_el.get("NameU") or f"Page {idx}"
        names[idx] = display
    return names


def _collect_shapes(
    shapes_parent: ET.Element,
    *,
    parent_id: str | None,
    out: list[VsdxShape],
) -> None:
    for shape in _find_children(shapes_parent, "Shape"):
        sid = shape.get("ID")
        if not sid:
            continue
        child_shapes = _find_child(shape, "Shapes")
        is_group = child_shapes is not None and bool(_find_children(child_shapes, "Shape"))
        text = _shape_text(shape)
        master = shape.get("Master")
        name = shape.get("NameU") or shape.get("Name") or ""
        if text or is_group:
            out.append(
                VsdxShape(
                    id=sid,
                    name=name,
                    text=text,
                    master=master,
                    is_group=is_group,
                    parent_id=parent_id,
                )
            )
        if child_shapes is not None:
            _collect_shapes(child_shapes, parent_id=sid, out=out)


def _shape_index(shapes_el: ET.Element | None) -> dict[str, ET.Element]:
    index: dict[str, ET.Element] = {}
    if shapes_el is None:
        return index
    for shape in shapes_el.iter():
        if _local(shape.tag) != "Shape":
            continue
        sid = shape.get("ID")
        if sid:
            index[sid] = shape
    return index


def _is_connector_shape(shape: ET.Element, from_sheet_ids: set[str]) -> bool:
    """True for real 1D connectors, not component shapes that appear as Connect FromSheet."""
    sid = shape.get("ID")
    if not sid or sid not in from_sheet_ids:
        return False
    if _find_child(shape, "OneD") is not None:
        return True
    name = (shape.get("NameU") or shape.get("Name") or "").lower()
    if "connector" in name:
        return True
    child_shapes = _find_child(shape, "Shapes")
    if child_shapes is not None and bool(_find_children(child_shapes, "Shape")):
        return False
    if _shape_text(shape).strip():
        return False
    return _shape_segment(shape) is not None


def _filter_connector_ids(
    shapes_el: ET.Element | None,
    from_sheet_ids: set[str],
) -> set[str]:
    by_id = _shape_index(shapes_el)
    return {
        sid
        for sid in from_sheet_ids
        if sid in by_id and _is_connector_shape(by_id[sid], from_sheet_ids)
    }


def _build_geom_index(
    shapes_el: ET.Element | None,
    connector_ids: set[str],
) -> dict[str, _ShapeGeom]:
    index: dict[str, _ShapeGeom] = {}
    if shapes_el is None:
        return index
    for shape in shapes_el.iter():
        if _local(shape.tag) != "Shape":
            continue
        sid = shape.get("ID")
        if not sid:
            continue
        bbox = _shape_bbox(shape)
        child_shapes = _find_child(shape, "Shapes")
        is_group = child_shapes is not None and bool(_find_children(child_shapes, "Shape"))
        index[sid] = _ShapeGeom(
            id=sid,
            element=shape,
            text=_shape_text(shape),
            name=shape.get("NameU") or shape.get("Name") or "",
            bbox=bbox,
            area=_bbox_area(bbox) if bbox else 0.0,
            connection_points=_connection_points(shape),
            segment=_shape_segment(shape),
            is_connector=sid in connector_ids,
            is_group=is_group,
        )
    return index


def _build_parent_map(shapes_el: ET.Element | None) -> dict[str, str | None]:
    """Map shape id -> parent shape id from Visio XML nesting."""
    parent_map: dict[str, str | None] = {}

    def walk(parent: ET.Element, parent_id: str | None) -> None:
        for shape in _find_children(parent, "Shape"):
            sid = shape.get("ID")
            if not sid:
                continue
            parent_map[sid] = parent_id
            child_shapes = _find_child(shape, "Shapes")
            if child_shapes is not None:
                walk(child_shapes, sid)

    if shapes_el is not None:
        walk(shapes_el, None)
    return parent_map


def _is_component_label(text: str, geom: _ShapeGeom) -> bool:
    """True when shape text is a part/component title, not a port label."""
    t = text.strip()
    if not t:
        return False
    if geom.is_group:
        return True
    if len(t) > 24:
        return True
    if re.search(r"\b(AS|ITM|CAM|CAB)\d+", t, re.I):
        return True
    return False


def _labeled_owner_id(
    sid: str,
    geom_index: dict[str, _ShapeGeom],
    parent_map: dict[str, str | None],
) -> str | None:
    """First ancestor (or self) with a component title (not a short port label)."""
    cur: str | None = sid
    seen: set[str] = set()
    while cur and cur not in seen:
        seen.add(cur)
        g = geom_index.get(cur)
        if g is not None and g.text.strip() and g.kind == "box" and _is_component_label(g.text, g):
            return cur
        cur = parent_map.get(cur)
    return None


def _spatial_owner_box(
    host_id: str,
    geom_index: dict[str, _ShapeGeom],
) -> str | None:
    """Smallest labeled box whose bbox contains the host center (nameless inner box)."""
    host = geom_index.get(host_id)
    if host is None or host.bbox is None:
        return None
    hx = (host.bbox[0] + host.bbox[2]) / 2.0
    hy = (host.bbox[1] + host.bbox[3]) / 2.0
    candidates: list[tuple[float, str]] = []
    for g in geom_index.values():
        if g.id == host_id or not g.text.strip() or g.bbox is None:
            continue
        if g.kind != "box":
            continue
        if _dist_point_rect(hx, hy, g.bbox) > 0.0:
            continue
        candidates.append((g.area, g.id))
    if not candidates:
        return None
    candidates.sort()
    return candidates[0][1]


def _owner_shape_id(
    sid: str,
    geom_index: dict[str, _ShapeGeom],
    parent_map: dict[str, str | None],
) -> str:
    owner = _labeled_owner_id(sid, geom_index, parent_map)
    if owner:
        return owner
    shape = geom_index.get(sid)
    if shape is not None and shape.text.strip():
        return sid
    return _spatial_owner_box(sid, geom_index) or sid


def _display_label(
    geom_index: dict[str, _ShapeGeom],
    sid: str,
    *,
    parent_map: dict[str, str | None] | None = None,
) -> str:
    owner = sid
    if parent_map is not None:
        owner = _owner_shape_id(sid, geom_index, parent_map)
    g = geom_index.get(owner)
    if g is None:
        return sid
    return g.text.strip() or g.name or sid


def _join_labels(parts: list[str]) -> str:
    seen: list[str] = []
    for p in parts:
        p = p.strip()
        if p and p not in seen:
            seen.append(p)
    return " | ".join(seen)


def _side_from_cell(from_cell: str) -> str | None:
    cell = from_cell.lower()
    if "begin" in cell:
        return "begin"
    if "end" in cell:
        return "end"
    return None


def _page_snap_tolerances(geom_index: dict[str, _ShapeGeom]) -> tuple[float, float]:
    """Scale snap distances to typical box size on the page."""
    sides: list[float] = []
    for g in geom_index.values():
        if g.kind == "box" and g.bbox is not None:
            w = g.bbox[2] - g.bbox[0]
            h = g.bbox[3] - g.bbox[1]
            sides.append(max(w, h))
    if not sides:
        return SNAP_CP_DIST, SNAP_BOX_DIST
    sides.sort()
    median = sides[len(sides) // 2]
    return max(SNAP_CP_DIST, median * 0.08), max(SNAP_BOX_DIST, median * 0.75)


def _pick_box_target(
    target_ids: list[str],
    geom_index: dict[str, _ShapeGeom],
) -> str | None:
    candidates: list[tuple[float, float, str]] = []
    for tid in target_ids:
        g = geom_index.get(tid)
        if g is None or g.is_connector:
            continue
        if g.kind == "box":
            candidates.append((2.0, g.area, tid))
        elif g.kind == "unknown" and g.bbox is not None:
            candidates.append((1.0, g.area, tid))
    if not candidates:
        return None
    candidates.sort(reverse=True)
    return candidates[0][2]


def _pick_label_texts(
    target_ids: list[str],
    geom_index: dict[str, _ShapeGeom],
) -> list[str]:
    labels: list[str] = []
    for tid in target_ids:
        g = geom_index.get(tid)
        if g is None:
            continue
        if g.kind == "label" and g.text.strip():
            labels.append(g.text.strip())
    return labels


def _snap_point_to_box(
    px: float,
    py: float,
    geom_index: dict[str, _ShapeGeom],
    *,
    exclude_ids: set[str] | None = None,
    snap_cp_dist: float = SNAP_CP_DIST,
    snap_box_dist: float = SNAP_BOX_DIST,
) -> tuple[str | None, str, Confidence]:
    exclude = exclude_ids or set()
    cp_hits: list[tuple[float, str]] = []
    for sid, g in geom_index.items():
        if sid in exclude or g.kind != "box":
            continue
        for cpx, cpy in g.connection_points:
            d = math.hypot(px - cpx, py - cpy)
            if d <= snap_cp_dist:
                cp_hits.append((d, sid))
    if cp_hits:
        cp_hits.sort()
        best_dist, best_id = cp_hits[0]
        if len(cp_hits) == 1 or (len(cp_hits) > 1 and cp_hits[1][0] > best_dist * SNAP_BOX_MARGIN_RATIO):
            return best_id, "snap_cp", "high"
        return cp_hits[0][1], "snap_cp", "medium"

    box_hits: list[tuple[float, str]] = []
    for sid, g in geom_index.items():
        if sid in exclude or g.kind != "box" or g.bbox is None:
            continue
        d = _dist_point_rect(px, py, g.bbox)
        inside = d == 0.0
        if inside or d <= snap_box_dist:
            box_hits.append((d, sid))
    box_hits.sort()
    if not box_hits:
        return None, "snap_bbox", "low"
    if len(box_hits) == 1:
        return box_hits[0][1], "snap_bbox", "medium"
    if box_hits[1][0] >= box_hits[0][0] * SNAP_BOX_MARGIN_RATIO:
        return box_hits[0][1], "snap_bbox", "medium"
    return box_hits[0][1], "snap_bbox", "low"


def _shape_center(g: _ShapeGeom) -> tuple[float, float] | None:
    if g.bbox is None:
        return None
    return ((g.bbox[0] + g.bbox[2]) / 2, (g.bbox[1] + g.bbox[3]) / 2)


def _host_boxes_for_label(
    label: _ShapeGeom,
    geom_index: dict[str, _ShapeGeom],
) -> list[tuple[float, str]]:
    if label.bbox is None:
        return []
    hosts: list[tuple[float, str]] = []
    for g in geom_index.values():
        if g.kind != "box" or g.bbox is None or g.id == label.id or g.is_area:
            continue
        ratio = _overlap_ratio(label.bbox, g.bbox)
        if ratio >= CONTAIN_RATIO:
            hosts.append((ratio, g.id))
    hosts.sort(reverse=True)
    return hosts


def _pick_label_host(
    hosts: list[tuple[float, str]],
    geom_index: dict[str, _ShapeGeom],
    *,
    prefer_far_from: tuple[float, float] | None = None,
) -> str | None:
    if not hosts:
        return None
    if len(hosts) == 1:
        return hosts[0][1]
    if prefer_far_from is not None:
        px, py = prefer_far_from
        ranked: list[tuple[float, str]] = []
        for _ratio, hid in hosts:
            center = _shape_center(geom_index[hid])
            if center is None:
                continue
            ranked.append((math.hypot(center[0] - px, center[1] - py), hid))
        if ranked:
            ranked.sort(reverse=True)
            return ranked[0][1]
    by_area = sorted(
        (geom_index[hid].area, hid) for _ratio, hid in hosts if hid in geom_index
    )
    return by_area[0][1] if by_area else hosts[0][1]


def _snap_along_ray(
    px: float,
    py: float,
    dir_x: float,
    dir_y: float,
    geom_index: dict[str, _ShapeGeom],
    *,
    exclude_ids: set[str],
    snap_cp_dist: float,
    snap_box_dist: float,
    ray_extent_mult: float = 3.0,
) -> tuple[str | None, str, Confidence]:
    mag = math.hypot(dir_x, dir_y)
    if mag < 1e-9:
        return _snap_point_to_box(
            px,
            py,
            geom_index,
            exclude_ids=exclude_ids,
            snap_cp_dist=snap_cp_dist,
            snap_box_dist=snap_box_dist,
        )
    ux, uy = dir_x / mag, dir_y / mag
    ray_dist = snap_box_dist * ray_extent_mult
    steps = [
        0.0,
        snap_box_dist * 0.15,
        snap_box_dist * 0.35,
        snap_box_dist * 0.7,
        snap_box_dist,
        snap_box_dist * 1.5,
        snap_box_dist * 2.0,
        ray_dist,
    ]
    hits: list[tuple[float, float, str]] = []
    for step in steps:
        spx, spy = px + ux * step, py + uy * step
        for g in geom_index.values():
            if g.id in exclude_ids or g.kind != "box" or g.bbox is None:
                continue
            d = _dist_point_rect(spx, spy, g.bbox)
            if d == 0.0 or d <= snap_box_dist:
                hits.append((step, d, g.id))
    if not hits:
        return None, "label_ray", "low"
    hits.sort(key=lambda item: (item[0], item[1]))
    best_step, best_dist, best_id = hits[0]
    same_step = [h for h in hits if abs(h[0] - best_step) < 1e-9]
    if len(same_step) == 1:
        conf: Confidence = "high" if best_dist == 0.0 else "medium"
        return best_id, "label_ray", conf
    return best_id, "label_ray", "low"


@dataclass
class _ResolvedSide:
    box_id: str | None
    method: str
    confidence: Confidence
    label_texts: list[str]


def _mark_areas(connects_el: ET.Element | None, geom_index: dict[str, _ShapeGeom], connector_ids: set[str]) -> None:
    """Mark the zones: Visio's own containers, and boxes in which a connector joins two shapes as large as parts."""
    for g in geom_index.values():
        for section in _find_children(g.element, "Section"):
            if section.get("N") == "User":
                g.is_area |= any(row.get("N") == "msvStructureType" and _shape_cells(row).get("Value") == "Container"
                                 for row in _find_children(section, "Row"))
    ends: dict[str, set[str]] = {}
    for c in _find_children(connects_el, "Connect") if connects_el is not None else ():
        if c.get("FromSheet") in connector_ids and c.get("ToSheet") in geom_index:
            ends.setdefault(c.get("FromSheet"), set()).add(c.get("ToSheet"))

    def hosts(sid: str) -> set[str]:
        g = geom_index[sid]
        if g.bbox is None or min(g.bbox[2] - g.bbox[0], g.bbox[3] - g.bbox[1]) < PART_MIN_SIDE:
            return set()
        return {h for _ratio, h in _host_boxes_for_label(g, geom_index)}

    for sids in ends.values():
        if len(sids) == 2 and all(geom_index[s].text.strip() for s in sids):
            for h in set.intersection(*map(hosts, sids)) - sids:
                geom_index[h].is_area = True


def _near_a_box(label: _ShapeGeom, geom_index: dict[str, _ShapeGeom], exclude_ids: set[str], dist: float) -> bool:
    """Whether a box touches the label's own box or lies within ``dist`` of it."""
    x0, y0, x1, y1 = label.bbox
    return any(g.kind == "box" and not g.is_area and g.bbox is not None and g.id not in exclude_ids
               and g.bbox[0] - dist <= x1 and x0 <= g.bbox[2] + dist and g.bbox[1] - dist <= y1 and y0 <= g.bbox[3] + dist
               for g in geom_index.values())


def _resolve_connector_side(
    target_ids: list[str],
    geom_index: dict[str, _ShapeGeom],
    *,
    segment_pt: tuple[float, float],
    other_pt: tuple[float, float],
    exclude_ids: set[str],
    snap_cp_dist: float,
    snap_box_dist: float,
) -> _ResolvedSide:
    """Resolve one connector end: explicit box, label host, ray from label, then segment snap."""
    label_texts = _pick_label_texts(target_ids, geom_index)
    exclude = set(exclude_ids)

    box_id = _pick_box_target(target_ids, geom_index)
    if box_id:
        return _ResolvedSide(box_id, "connect", "high", label_texts)

    label_targets = [
        geom_index[tid]
        for tid in target_ids
        if tid in geom_index and geom_index[tid].kind == "label"
    ]
    for label in label_targets:
        exclude.add(label.id)
        host = _pick_label_host(
            _host_boxes_for_label(label, geom_index),
            geom_index,
            prefer_far_from=other_pt,
        )
        if host:
            return _ResolvedSide(host, "label_host", "high", label_texts)

    # A small shape with text and no box near it is no pin label but a part of its own, such as a device icon.
    for label in label_targets:
        if label.bbox is not None and not _near_a_box(label, geom_index, exclude, SNAP_BOX_DIST):
            return _ResolvedSide(label.id, "connect", "high", [])

    for label in label_targets:
        center = _shape_center(label)
        if center is None:
            continue
        lx, ly = center
        for dir_x, dir_y in (
            (other_pt[0] - lx, other_pt[1] - ly),
            (segment_pt[0] - lx, segment_pt[1] - ly),
        ):
            snap, _method, conf = _snap_along_ray(
                lx,
                ly,
                dir_x,
                dir_y,
                geom_index,
                exclude_ids=exclude,
                snap_cp_dist=snap_cp_dist,
                snap_box_dist=snap_box_dist,
            )
            if snap:
                return _ResolvedSide(snap, "label_ray", conf, label_texts)

    snap, method, conf = _snap_point_to_box(
        segment_pt[0],
        segment_pt[1],
        geom_index,
        exclude_ids=exclude_ids,
        snap_cp_dist=snap_cp_dist,
        snap_box_dist=snap_box_dist * (2.0 if label_targets else 1.0),
    )
    return _ResolvedSide(snap, method, conf, label_texts)


def _peer_snap_toward(
    from_box_id: str,
    toward_pt: tuple[float, float],
    geom_index: dict[str, _ShapeGeom],
    *,
    exclude_ids: set[str],
    snap_box_dist: float,
    extent_mult: float = PEER_SNAP_EXTENT_MULT,
) -> tuple[str | None, Confidence]:
    """From a resolved host box, walk along the connector toward the open end."""
    host = geom_index.get(from_box_id)
    if host is None:
        return None, "low"
    origin = _shape_center(host)
    if origin is None:
        return None, "low"
    ox, oy = origin
    tx, ty = toward_pt
    dx, dy = tx - ox, ty - oy
    mag = math.hypot(dx, dy)
    if mag < 1e-9:
        return None, "low"
    ux, uy = dx / mag, dy / mag
    tol = snap_box_dist * extent_mult
    best: tuple[float, str] | None = None
    for step in (0.15, 0.35, 0.55, 0.75, 1.0, 1.25, 1.5, 2.0, 2.5, 3.0, 3.5, extent_mult):
        for px, py in (
            (ox + ux * step * snap_box_dist, oy + uy * step * snap_box_dist),
            (ox + ux * step * mag * 0.35, oy + uy * step * mag * 0.35),
            (tx, ty),
        ):
            for g in geom_index.values():
                if g.id in exclude_ids or g.id == from_box_id:
                    continue
                if g.kind != "box" or g.bbox is None:
                    continue
                d = _dist_point_rect(px, py, g.bbox)
                if d == 0.0 or d <= tol:
                    if best is None or d < best[0]:
                        best = (d, g.id)
    if best is None:
        return None, "low"
    if best[0] == 0.0:
        return best[1], "high"
    if best[0] <= snap_box_dist:
        return best[1], "medium"
    return best[1], "low"


def _resolve_peer_endpoint(
    known_box_id: str,
    segment_pt: tuple[float, float],
    geom_index: dict[str, _ShapeGeom],
    *,
    exclude_ids: set[str],
    snap_cp_dist: float,
    snap_box_dist: float,
) -> tuple[str | None, str, Confidence]:
    """Resolve the open connector end once the opposite side is known."""
    exclude = set(exclude_ids) | {known_box_id}
    snap, conf = _peer_snap_toward(
        known_box_id,
        segment_pt,
        geom_index,
        exclude_ids=exclude,
        snap_box_dist=snap_box_dist,
    )
    if snap:
        return snap, "peer_snap", conf

    snap, _method, conf = _snap_point_to_box(
        segment_pt[0],
        segment_pt[1],
        geom_index,
        exclude_ids=exclude,
        snap_cp_dist=snap_cp_dist,
        snap_box_dist=snap_box_dist * SEGMENT_SNAP_PEER_MULT,
    )
    if snap:
        return snap, "snap_bbox", conf
    return None, "snap_bbox", "low"


def _resolve_label_nearest_box(
    label: _ShapeGeom,
    geom_index: dict[str, _ShapeGeom],
    *,
    exclude_ids: set[str],
    snap_box_dist: float,
) -> tuple[str | None, Confidence]:
    center = _shape_center(label)
    if center is None:
        return None, "low"
    snap, _method, conf = _snap_point_to_box(
        center[0],
        center[1],
        geom_index,
        exclude_ids=exclude_ids | {label.id},
        snap_box_dist=snap_box_dist * LABEL_NEAREST_MULT,
    )
    return snap, conf


def _fill_missing_peer_end(
    begin_box: str | None,
    end_box: str | None,
    begin_side: _ResolvedSide,
    end_side: _ResolvedSide,
    begin_targets: list[str],
    end_targets: list[str],
    geom_index: dict[str, _ShapeGeom],
    *,
    connector_id: str,
    segment: tuple[float, float, float, float],
    snap_cp_dist: float,
    snap_box_dist: float,
) -> tuple[str | None, str | None, list[str], Confidence]:
    """When one connector end is known, infer the open end along the wire."""
    bx0, by0, bx1, by1 = segment
    methods: list[str] = []
    conf: Confidence = "high"
    for side in (begin_side, end_side):
        if side.method not in ("connect",):
            methods.append(side.method)
            conf = _lower_confidence(conf, side.confidence)

    if begin_box and not end_box:
        snap, method, c = _resolve_peer_endpoint(
            begin_box,
            (bx1, by1),
            geom_index,
            exclude_ids={connector_id},
            snap_cp_dist=snap_cp_dist,
            snap_box_dist=snap_box_dist,
        )
        if snap:
            end_box = snap
            methods.append(method)
            conf = _lower_confidence(conf, c)
    elif end_box and not begin_box:
        snap, method, c = _resolve_peer_endpoint(
            end_box,
            (bx0, by0),
            geom_index,
            exclude_ids={connector_id},
            snap_cp_dist=snap_cp_dist,
            snap_box_dist=snap_box_dist,
        )
        if snap:
            begin_box = snap
            methods.append(method)
            conf = _lower_confidence(conf, c)

    if begin_box is None and end_box is None:
        begin_labels = [
            geom_index[tid]
            for tid in begin_targets
            if tid in geom_index and geom_index[tid].kind == "label"
        ]
        end_labels = [
            geom_index[tid]
            for tid in end_targets
            if tid in geom_index and geom_index[tid].kind == "label"
        ]
        if begin_labels and end_labels:
            b_snap, b_conf = _resolve_label_nearest_box(
                begin_labels[0],
                geom_index,
                exclude_ids={connector_id},
                snap_box_dist=snap_box_dist,
            )
            e_snap, e_conf = _resolve_label_nearest_box(
                end_labels[0],
                geom_index,
                exclude_ids={connector_id, begin_labels[0].id},
                snap_box_dist=snap_box_dist,
            )
            if b_snap and e_snap:
                begin_box, end_box = b_snap, e_snap
                methods.append("label_nearest")
                conf = _lower_confidence(b_conf, e_conf)

    return begin_box, end_box, methods, conf


def _parse_connect_edges(
    connects_el: ET.Element | None,
    geom_index: dict[str, _ShapeGeom],
    *,
    parent_map: dict[str, str | None] | None = None,
    connector_ids: set[str] | None = None,
    snap_cp_dist: float = SNAP_CP_DIST,
    snap_box_dist: float = SNAP_BOX_DIST,
) -> tuple[list[VsdxEdge], list[VsdxTextBinding], list[VsdxUnresolvedEdge]]:
    if connects_el is None:
        return [], [], []

    allowed_connectors = connector_ids or {
        sid for sid, g in geom_index.items() if g.is_connector
    }

    by_connector: dict[str, list[tuple[str, str, str]]] = {}
    for conn in _find_children(connects_el, "Connect"):
        from_sheet = conn.get("FromSheet")
        to_sheet = conn.get("ToSheet")
        from_cell = conn.get("FromCell") or ""
        if not from_sheet or not to_sheet or from_sheet not in allowed_connectors:
            continue
        side = _side_from_cell(from_cell) or "unknown"
        by_connector.setdefault(from_sheet, []).append((side, to_sheet, from_cell))

    edges: list[VsdxEdge] = []
    bindings: list[VsdxTextBinding] = []
    unresolved: list[VsdxUnresolvedEdge] = []

    for connector_id, rows in by_connector.items():
        begin_targets: list[str] = []
        end_targets: list[str] = []
        for side, to_sheet, _fc in rows:
            if side == "begin":
                begin_targets.append(to_sheet)
            elif side == "end":
                end_targets.append(to_sheet)
            else:
                begin_targets.append(to_sheet)

        conn_geom = geom_index.get(connector_id)
        label_parts = _pick_label_texts(begin_targets, geom_index) + _pick_label_texts(
            end_targets, geom_index
        )
        if conn_geom and conn_geom.text.strip():
            label_parts.insert(0, conn_geom.text.strip())

        begin_box: str | None = None
        end_box: str | None = None
        snap_methods: list[str] = []
        snap_conf: Confidence = "high"
        if conn_geom and conn_geom.segment is not None:
            bx0, by0, bx1, by1 = conn_geom.segment
            begin_side = _resolve_connector_side(
                begin_targets,
                geom_index,
                segment_pt=(bx0, by0),
                other_pt=(bx1, by1),
                exclude_ids={connector_id},
                snap_cp_dist=snap_cp_dist,
                snap_box_dist=snap_box_dist,
            )
            end_side = _resolve_connector_side(
                end_targets,
                geom_index,
                segment_pt=(bx1, by1),
                other_pt=(bx0, by0),
                exclude_ids={connector_id},
                snap_cp_dist=snap_cp_dist,
                snap_box_dist=snap_box_dist,
            )
            begin_box = begin_side.box_id
            end_box = end_side.box_id
            begin_box, end_box, peer_methods, peer_conf = _fill_missing_peer_end(
                begin_box,
                end_box,
                begin_side,
                end_side,
                begin_targets,
                end_targets,
                geom_index,
                connector_id=connector_id,
                segment=(bx0, by0, bx1, by1),
                snap_cp_dist=snap_cp_dist,
                snap_box_dist=snap_box_dist,
            )
            snap_methods.extend(peer_methods)
            snap_conf = _lower_confidence(snap_conf, peer_conf)
        else:
            begin_box = _pick_box_target(begin_targets, geom_index)
            end_box = _pick_box_target(end_targets, geom_index)

        for tid in begin_targets + end_targets:
            g = geom_index.get(tid)
            if g and g.kind == "label" and g.text.strip():
                bindings.append(
                    VsdxTextBinding(
                        text_id=tid,
                        text=g.text.strip(),
                        bound_to=f"connector:{connector_id}",
                        method="connect",
                        confidence="high",
                    )
                )

        if begin_box is None or end_box is None:
            unresolved.append(
                VsdxUnresolvedEdge(
                    connector_id=connector_id,
                    reason="missing_box_endpoint",
                    endpoint_ids=sorted(set(begin_targets + end_targets)),
                )
            )
            continue

        if begin_box == end_box:
            begin_labels = [
                t
                for t in begin_targets
                if geom_index.get(t) is not None and geom_index[t].kind == "label"
            ]
            end_labels = [
                t
                for t in end_targets
                if geom_index.get(t) is not None and geom_index[t].kind == "label"
            ]
            unresolved.append(
                VsdxUnresolvedEdge(
                    connector_id=connector_id,
                    reason="same_host_pin_labels"
                    if begin_labels and end_labels
                    else "same_box_both_ends",
                    endpoint_ids=[begin_box],
                )
            )
            continue

        edges.append(
            VsdxEdge(
                connector_id=connector_id,
                from_id=begin_box,
                to_id=end_box,
                label=_join_labels(label_parts),
                from_text=_display_label(geom_index, begin_box, parent_map=parent_map),
                to_text=_display_label(geom_index, end_box, parent_map=parent_map),
                method=snap_methods[-1] if snap_methods else "connect",
                confidence=snap_conf,
                inferred=bool(snap_methods),
            )
        )

    return edges, bindings, unresolved


def _infer_dangling_edges(
    geom_index: dict[str, _ShapeGeom],
    connects_el: ET.Element | None,
    existing_edges: list[VsdxEdge],
    unresolved: list[VsdxUnresolvedEdge],
    *,
    parent_map: dict[str, str | None] | None = None,
    connector_ids: set[str] | None = None,
    snap_cp_dist: float = SNAP_CP_DIST,
    snap_box_dist: float = SNAP_BOX_DIST,
) -> tuple[list[VsdxEdge], list[VsdxUnresolvedEdge]]:
    if connects_el is None:
        return [], unresolved

    allowed_connectors = connector_ids or {
        sid for sid, g in geom_index.items() if g.is_connector
    }

    by_connector: dict[str, list[tuple[str, str, str]]] = {}
    for conn in _find_children(connects_el, "Connect"):
        fs, ts, fc = conn.get("FromSheet"), conn.get("ToSheet"), conn.get("FromCell") or ""
        if fs and ts and fs in allowed_connectors:
            by_connector.setdefault(fs, []).append((_side_from_cell(fc) or "unknown", ts, fc))

    resolved_ids = {e.connector_id for e in existing_edges}
    pending = [u for u in unresolved if u.connector_id not in resolved_ids]
    still_unresolved: list[VsdxUnresolvedEdge] = []
    inferred: list[VsdxEdge] = []

    for item in pending:
        connector_id = item.connector_id
        conn_geom = geom_index.get(connector_id)
        if conn_geom is None or conn_geom.segment is None:
            still_unresolved.append(item)
            continue
        bx0, by0, bx1, by1 = conn_geom.segment
        rows = by_connector.get(connector_id, [])
        begin_targets = [t for s, t, _ in rows if s == "begin"]
        end_targets = [t for s, t, _ in rows if s == "end"]
        label_parts = _pick_label_texts(begin_targets + end_targets, geom_index)
        if conn_geom.text.strip():
            label_parts.insert(0, conn_geom.text.strip())

        begin_side = _resolve_connector_side(
            begin_targets,
            geom_index,
            segment_pt=(bx0, by0),
            other_pt=(bx1, by1),
            exclude_ids={connector_id},
            snap_cp_dist=snap_cp_dist,
            snap_box_dist=snap_box_dist,
        )
        end_side = _resolve_connector_side(
            end_targets,
            geom_index,
            segment_pt=(bx1, by1),
            other_pt=(bx0, by0),
            exclude_ids={connector_id},
            snap_cp_dist=snap_cp_dist,
            snap_box_dist=snap_box_dist,
        )
        begin_id = begin_side.box_id
        end_id = end_side.box_id
        begin_id, end_id, methods, conf = _fill_missing_peer_end(
            begin_id,
            end_id,
            begin_side,
            end_side,
            begin_targets,
            end_targets,
            geom_index,
            connector_id=connector_id,
            segment=(bx0, by0, bx1, by1),
            snap_cp_dist=snap_cp_dist,
            snap_box_dist=snap_box_dist,
        )

        if begin_id and end_id and begin_id != end_id:
            inferred.append(
                VsdxEdge(
                    connector_id=connector_id,
                    from_id=begin_id,
                    to_id=end_id,
                    label=_join_labels(label_parts),
                    from_text=_display_label(geom_index, begin_id, parent_map=parent_map),
                    to_text=_display_label(geom_index, end_id, parent_map=parent_map),
                    method=methods[0] if methods else "snap_bbox",
                    confidence=conf,
                    inferred=True,
                )
            )
        else:
            still_unresolved.append(item)
    for sid, g in geom_index.items():
        if not g.is_connector or g.segment is None:
            continue
        if sid in by_connector or sid in resolved_ids:
            continue
        bx0, by0, bx1, by1 = g.segment
        b_snap, b_m, b_c = _snap_point_to_box(
            bx0,
            by0,
            geom_index,
            exclude_ids={sid},
            snap_cp_dist=snap_cp_dist,
            snap_box_dist=snap_box_dist,
        )
        e_snap, e_m, e_c = _snap_point_to_box(
            bx1,
            by1,
            geom_index,
            exclude_ids={sid},
            snap_cp_dist=snap_cp_dist,
            snap_box_dist=snap_box_dist,
        )
        if b_snap and e_snap and b_snap != e_snap:
            inferred.append(
                VsdxEdge(
                    connector_id=sid,
                    from_id=b_snap,
                    to_id=e_snap,
                    label=g.text.strip(),
                    from_text=_display_label(geom_index, b_snap, parent_map=parent_map),
                    to_text=_display_label(geom_index, e_snap, parent_map=parent_map),
                    method="geom_both_ends",
                    confidence=_lower_confidence(b_c, e_c),
                    inferred=True,
                )
            )

    deduped = _dedupe_inferred(inferred)
    return deduped, still_unresolved


def _lower_confidence(a: Confidence, b: Confidence) -> Confidence:
    order = {"high": 3, "medium": 2, "low": 1}
    return a if order[a] <= order[b] else b


def _dedupe_inferred(edges: list[VsdxEdge]) -> list[VsdxEdge]:
    seen: set[tuple[str, str, str, str]] = set()
    out: list[VsdxEdge] = []
    for e in edges:
        key = (e.connector_id, e.from_id, e.to_id, e.label)
        if key in seen:
            continue
        seen.add(key)
        out.append(e)
    return out


def _bind_contained_text(
    geom_index: dict[str, _ShapeGeom],
    bindings: list[VsdxTextBinding],
) -> list[VsdxTextBinding]:
    bound_text_ids = {b.text_id for b in bindings}
    boxes = [g for g in geom_index.values() if g.kind == "box" and g.bbox is not None]
    extra: list[VsdxTextBinding] = []

    for g in geom_index.values():
        if g.kind != "label" or not g.text.strip() or g.bbox is None:
            continue
        if g.id in bound_text_ids:
            continue
        hosts: list[tuple[float, str]] = []
        for host in boxes:
            if host.id == g.id or host.bbox is None:
                continue
            ratio = _overlap_ratio(g.bbox, host.bbox)
            if ratio >= CONTAIN_RATIO:
                hosts.append((ratio, host.id))
        hosts.sort(reverse=True)
        if len(hosts) == 1:
            extra.append(
                VsdxTextBinding(
                    text_id=g.id,
                    text=g.text.strip(),
                    bound_to=f"shape:{hosts[0][1]}",
                    method="contain",
                    confidence="high",
                )
            )
        elif len(hosts) > 1:
            extra.append(
                VsdxTextBinding(
                    text_id=g.id,
                    text=g.text.strip(),
                    bound_to=f"shape:{hosts[0][1]}",
                    method="contain",
                    confidence="low",
                )
            )
    return bindings + extra


def _apply_host_labels(
    shapes: list[VsdxShape],
    bindings: list[VsdxTextBinding],
) -> None:
    by_host: dict[str, list[str]] = {}
    for b in bindings:
        if not b.bound_to.startswith("shape:"):
            continue
        host_id = b.bound_to.split(":", 1)[1]
        by_host.setdefault(host_id, []).append(b.text)
    for shape in shapes:
        labels = by_host.get(shape.id, [])
        deduped: list[str] = []
        for label in labels:
            if label not in deduped:
                deduped.append(label)
        shape.host_labels = deduped


def _supplement_binding_host_shapes(
    shapes: list[VsdxShape],
    geom_index: dict[str, _ShapeGeom],
    bindings: list[VsdxTextBinding],
    edges: list[VsdxEdge],
    parent_map: dict[str, str | None],
) -> None:
    """Add nameless inner boxes that host port labels but were skipped by _collect_shapes."""
    known = {s.id for s in shapes}
    needed: set[str] = set()
    for binding in bindings:
        if binding.bound_to.startswith("shape:"):
            needed.add(binding.bound_to.split(":", 1)[1])
    for edge in edges:
        needed.add(edge.from_id)
        needed.add(edge.to_id)
    for sid in needed:
        if sid in known:
            continue
        geom = geom_index.get(sid)
        if geom is None or geom.kind != "box":
            continue
        shapes.append(
            VsdxShape(
                id=sid,
                name=geom.name,
                text=geom.text,
                parent_id=parent_map.get(sid),
            )
        )
        known.add(sid)


def _rollup_host_labels(
    shapes: list[VsdxShape],
    bindings: list[VsdxTextBinding],
    geom_index: dict[str, _ShapeGeom],
    parent_map: dict[str, str | None],
) -> dict[str, str]:
    """Roll port labels from nameless inner boxes onto the owning labeled part."""
    by_id = {s.id: s for s in shapes}
    by_host: dict[str, list[str]] = {}
    for binding in bindings:
        if not binding.bound_to.startswith("shape:"):
            continue
        host_id = binding.bound_to.split(":", 1)[1]
        by_host.setdefault(host_id, []).append(binding.text)

    host_owners: dict[str, str] = {}
    for host_id, labels in by_host.items():
        owner_id = _owner_shape_id(host_id, geom_index, parent_map)
        host_owners[host_id] = owner_id
        if owner_id == host_id:
            continue
        owner = by_id.get(owner_id)
        if owner is None:
            continue
        for label in labels:
            if label and label not in owner.host_labels:
                owner.host_labels.append(label)
        inner = by_id.get(host_id)
        inner_geom = geom_index.get(host_id)
        if inner is not None and (inner_geom is None or not _is_component_label(inner.text, inner_geom)):
            inner.host_labels = []

    for shape in shapes:
        owner_id = _owner_shape_id(shape.id, geom_index, parent_map)
        if owner_id == shape.id:
            continue
        host_owners.setdefault(shape.id, owner_id)
        owner = by_id.get(owner_id)
        if owner is None:
            continue
        geom = geom_index.get(shape.id)
        for label in shape.host_labels:
            if label and label not in owner.host_labels:
                owner.host_labels.append(label)
        text = shape.text.strip()
        if text and geom is not None and not _is_component_label(text, geom):
            if text not in owner.host_labels:
                owner.host_labels.append(text)
        if geom is not None and not _is_component_label(shape.text, geom):
            shape.host_labels = []
    return host_owners


def _parse_page_xml(page_xml: bytes, *, page_num: int, page_name: str) -> VsdxPage:
    root = ET.fromstring(page_xml)
    shapes_el = _find_child(root, "Shapes")
    connects_el = _find_child(root, "Connects")

    connector_ids: set[str] = set()
    if connects_el is not None:
        for conn in _find_children(connects_el, "Connect"):
            fs = conn.get("FromSheet")
            if fs:
                connector_ids.add(fs)
    connector_ids = _filter_connector_ids(shapes_el, connector_ids)

    geom_index = _build_geom_index(shapes_el, connector_ids)
    _mark_areas(connects_el, geom_index, connector_ids)
    parent_map = _build_parent_map(shapes_el)
    snap_cp_dist, snap_box_dist = _page_snap_tolerances(geom_index)

    all_shapes: list[VsdxShape] = []
    if shapes_el is not None:
        _collect_shapes(shapes_el, parent_id=None, out=all_shapes)

    edges, bindings, unresolved = _parse_connect_edges(
        connects_el,
        geom_index,
        parent_map=parent_map,
        connector_ids=connector_ids,
        snap_cp_dist=snap_cp_dist,
        snap_box_dist=snap_box_dist,
    )
    inferred, unresolved = _infer_dangling_edges(
        geom_index,
        connects_el,
        edges,
        unresolved,
        parent_map=parent_map,
        connector_ids=connector_ids,
        snap_cp_dist=snap_cp_dist,
        snap_box_dist=snap_box_dist,
    )
    bindings = _bind_contained_text(geom_index, bindings)
    all_edge_rows = edges + inferred
    _supplement_binding_host_shapes(
        all_shapes, geom_index, bindings, all_edge_rows, parent_map
    )
    _apply_host_labels(all_shapes, bindings)
    host_owners = _rollup_host_labels(all_shapes, bindings, geom_index, parent_map)

    return VsdxPage(
        page_num=page_num,
        page_name=page_name,
        shapes=all_shapes,
        edges=edges,
        inferred_edges=inferred,
        unresolved_edges=unresolved,
        text_bindings=bindings,
        host_owners=host_owners,
        empty=shapes_el is None or not _find_children(shapes_el, "Shape"),
    )


def page_list(zf: zipfile.ZipFile) -> list[tuple[str, str, bool]]:
    """(page file, page name, whether it is a background) in the order of the drawing, by the relationships of pages.xml:
    the files are not always numbered in page order. Empty when the file does not say."""
    try:
        pages, rels = (ET.fromstring(zf.read(f"visio/pages/{n}")) for n in ("pages.xml", "_rels/pages.xml.rels"))
    except KeyError:
        return []
    files = {r.get("Id"): f"visio/pages/{r.get('Target', '').rsplit('/', 1)[-1]}" for r in rels}
    out = []
    for page in _find_children(pages, "Page"):
        rel = _find_child(page, "Rel")
        name = page.get("Name") or page.get("NameU") or ""
        file = files.get(next((v for k, v in rel.attrib.items() if _local(k) == "id"), None)) if rel is not None else None
        out.append((file or "", name, page.get("Background", "0").lower() in ("1", "true")))
    return out


def extract_vsdx(path: Path, raw: bytes | None = None) -> VsdxDiagramDoc:
    """Parse a ``.vsdx`` zip (its bytes ``raw``, when already read) and return structured diagram data per page."""
    src = path.expanduser().resolve()
    pages: list[VsdxPage] = []
    with zipfile.ZipFile(src if raw is None else io.BytesIO(raw), "r") as zf:
        page_names, by_file = _read_page_names(zf), {file: name for file, name, _ in page_list(zf)}
        page_files = sorted(
            (n for n in zf.namelist() if re.match(r"visio/pages/page\d+\.xml$", n, re.I)),
            key=_page_sort_key,
        )
        if not page_files:
            raise ValueError(f"No visio/pages/page*.xml found in {src.name}")

        for idx, page_file in enumerate(page_files, start=1):
            page_name = by_file.get(page_file) or page_names.get(idx, f"Page {idx}")
            page = _parse_page_xml(zf.read(page_file), page_num=idx, page_name=page_name)
            page.file = page_file
            pages.append(page)

    return VsdxDiagramDoc(source=src.name, pages=pages)


@dataclass(frozen=True)
class OverlayGeom:
    """Lightweight geometry for raster coverage overlays."""

    id: str
    text: str
    bbox: tuple[float, float, float, float] | None
    segment: tuple[float, float, float, float] | None
    is_connector: bool


@dataclass
class PageOverlay:
    page_num: int
    page_name: str
    bounds: tuple[float, float, float, float]
    shapes: list[OverlayGeom]


def page_overlay_geometry(vsdx_path: Path, *, page_num: int = 1) -> PageOverlay:
    """BBox/segment geometry for one page (Visio coordinates, Y-up)."""
    src = vsdx_path.expanduser().resolve()
    with zipfile.ZipFile(src, "r") as zf:
        page_names = _read_page_names(zf)
        page_files = sorted(
            (n for n in zf.namelist() if re.match(r"visio/pages/page\d+\.xml$", n, re.I)),
            key=_page_sort_key,
        )
        if not page_files or page_num < 1 or page_num > len(page_files):
            raise ValueError(f"page {page_num} not found in {src.name}")
        page_xml = zf.read(page_files[page_num - 1])
        page_name = page_names.get(page_num, f"Page {page_num}")

    root = ET.fromstring(page_xml)
    shapes_el = _find_child(root, "Shapes")
    connects_el = _find_child(root, "Connects")
    connector_ids: set[str] = set()
    if connects_el is not None:
        for conn in _find_children(connects_el, "Connect"):
            fs = conn.get("FromSheet")
            if fs:
                connector_ids.add(fs)
    connector_ids = _filter_connector_ids(shapes_el, connector_ids)
    geom_index = _build_geom_index(shapes_el, connector_ids)

    xmin = ymin = float("inf")
    xmax = ymax = float("-inf")
    overlays: list[OverlayGeom] = []

    def _grow(x: float, y: float) -> None:
        nonlocal xmin, ymin, xmax, ymax
        xmin = min(xmin, x)
        ymin = min(ymin, y)
        xmax = max(xmax, x)
        ymax = max(ymax, y)

    for g in geom_index.values():
        overlays.append(
            OverlayGeom(
                id=g.id,
                text=g.text.strip(),
                bbox=g.bbox,
                segment=g.segment,
                is_connector=g.is_connector,
            )
        )
        if g.bbox is not None:
            _grow(g.bbox[0], g.bbox[1])
            _grow(g.bbox[2], g.bbox[3])
        if g.segment is not None:
            _grow(g.segment[0], g.segment[1])
            _grow(g.segment[2], g.segment[3])

    if not overlays or xmin == float("inf"):
        bounds = (0.0, 0.0, 11.0, 8.5)
    else:
        pad_x = max(0.2, (xmax - xmin) * 0.02)
        pad_y = max(0.2, (ymax - ymin) * 0.02)
        bounds = (xmin - pad_x, ymin - pad_y, xmax + pad_x, ymax + pad_y)

    return PageOverlay(
        page_num=page_num,
        page_name=page_name,
        bounds=bounds,
        shapes=overlays,
    )


def _compact_edge_dict(edge: VsdxEdge) -> dict[str, str]:
    d: dict[str, str] = {
        "from": edge.from_text or edge.from_id,
        "to": edge.to_text or edge.to_id,
    }
    if edge.label:
        d["label"] = edge.label
    if edge.inferred:
        d["inferred"] = "1"
    return d


def _fit_list_budget(items: list[Any], budget: int) -> tuple[list[Any], bool]:
    out = list(items)
    truncated = False
    if budget <= 0:
        return [], bool(items)
    encoded = json.dumps(out, ensure_ascii=False, separators=(",", ":"))
    while len(encoded) > budget and out:
        step = max(1, len(out) // 10)
        out = out[:-step]
        truncated = True
        encoded = json.dumps(out, ensure_ascii=False, separators=(",", ":"))
    return out, truncated


def page_hints(
    doc: VsdxDiagramDoc,
    page_num: int,
    *,
    max_bytes: int = DEFAULT_HINTS_MAX_BYTES,
    max_shapes: int = DEFAULT_HINTS_MAX_SHAPES,
    max_edges: int = DEFAULT_HINTS_MAX_EDGES,
) -> dict[str, Any]:
    """Compact per-page slice for vision LLM prompts (bounded size)."""
    page = next((p for p in doc.pages if p.page_num == page_num), None)
    if page is None:
        return {"page_num": page_num, "page_name": "", "shapes": [], "edges": []}

    shapes_out = [
        s.to_dict()
        for s in page.shapes
        if s.text.strip() or s.is_group or s.host_labels
    ]
    if len(shapes_out) > max_shapes:
        shapes_out = shapes_out[:max_shapes]
        truncated_shapes = True
    else:
        truncated_shapes = False

    all_edges = page.edges + page.inferred_edges
    edges_full = [_compact_edge_dict(e) for e in all_edges[:max_edges]]
    if len(all_edges) > max_edges:
        edges_truncated = True
    else:
        edges_truncated = False

    meta_reserve = 220
    content_budget = max(400, max_bytes - meta_reserve)
    shape_budget = int(content_budget * 0.55)
    edge_budget = content_budget - shape_budget
    shapes_out, truncated_shapes = _fit_list_budget(shapes_out, shape_budget)
    edges_out, edge_fit_truncated = _fit_list_budget(edges_full, edge_budget)
    edges_truncated = edges_truncated or edge_fit_truncated

    hints: dict[str, Any] = {
        "page_num": page.page_num,
        "page_name": page.page_name,
        "shape_count": page.shape_count,
        "edge_count": len(page.edges),
        "inferred_edge_count": len(page.inferred_edges),
        "shapes": shapes_out,
        "edges": edges_out,
        "unresolved_count": len(page.unresolved_edges),
    }
    if truncated_shapes:
        hints["shapes_truncated"] = True
    if edges_truncated:
        hints["edges_truncated"] = True

    encoded = json.dumps(hints, ensure_ascii=False, separators=(",", ":"))
    while len(encoded) > max_bytes and len(hints["edges"]) > 1:
        hints["edges"] = hints["edges"][:-5]
        hints["edges_truncated"] = True
        encoded = json.dumps(hints, ensure_ascii=False, separators=(",", ":"))
    while len(encoded) > max_bytes and len(hints["shapes"]) > 1:
        hints["shapes"] = hints["shapes"][:-10]
        hints["shapes_truncated"] = True
        encoded = json.dumps(hints, ensure_ascii=False, separators=(",", ":"))
    while len(encoded) > max_bytes and hints["edges"]:
        hints["edges"] = hints["edges"][:-1]
        hints["edges_truncated"] = True
        encoded = json.dumps(hints, ensure_ascii=False, separators=(",", ":"))
    while len(encoded) > max_bytes and hints["shapes"]:
        hints["shapes"] = hints["shapes"][:-1]
        hints["shapes_truncated"] = True
        encoded = json.dumps(hints, ensure_ascii=False, separators=(",", ":"))

    return hints


def hints_by_page(
    doc: VsdxDiagramDoc,
    *,
    max_bytes: int = DEFAULT_HINTS_MAX_BYTES,
    max_shapes: int = DEFAULT_HINTS_MAX_SHAPES,
) -> dict[int, dict[str, Any]]:
    return {
        p.page_num: page_hints(doc, p.page_num, max_bytes=max_bytes, max_shapes=max_shapes)
        for p in doc.pages
    }


def extraction_stats(doc: VsdxDiagramDoc) -> dict[str, Any]:
    """Summarize extraction quality for dev / regression on reference diagrams."""
    pages_out: list[dict[str, Any]] = []
    totals = {
        "shapes": 0,
        "edges": 0,
        "inferred_edges": 0,
        "unresolved_edges": 0,
        "text_bindings": 0,
        "edges_with_label": 0,
        "inferred_edges_with_label": 0,
    }
    binding_methods: dict[str, int] = {}
    confidence_counts: dict[str, int] = {}

    for page in doc.pages:
        edges_with_label = sum(1 for e in page.edges if e.label.strip())
        inferred_with_label = sum(1 for e in page.inferred_edges if e.label.strip())
        page_methods: dict[str, int] = {}
        for b in page.text_bindings:
            binding_methods[b.method] = binding_methods.get(b.method, 0) + 1
            page_methods[b.method] = page_methods.get(b.method, 0) + 1
        for e in page.edges + page.inferred_edges:
            confidence_counts[e.confidence] = confidence_counts.get(e.confidence, 0) + 1

        pages_out.append(
            {
                "page_num": page.page_num,
                "page_name": page.page_name,
                "shapes": page.shape_count,
                "edges": len(page.edges),
                "inferred_edges": len(page.inferred_edges),
                "unresolved_edges": len(page.unresolved_edges),
                "text_bindings": len(page.text_bindings),
                "edges_with_label": edges_with_label,
                "inferred_edges_with_label": inferred_with_label,
                "binding_methods": page_methods,
            }
        )
        totals["shapes"] += page.shape_count
        totals["edges"] += len(page.edges)
        totals["inferred_edges"] += len(page.inferred_edges)
        totals["unresolved_edges"] += len(page.unresolved_edges)
        totals["text_bindings"] += len(page.text_bindings)
        totals["edges_with_label"] += edges_with_label
        totals["inferred_edges_with_label"] += inferred_with_label

    hints_sizes = [len(json.dumps(page_hints(doc, p.page_num))) for p in doc.pages]

    return {
        "source": doc.source,
        "schema_version": doc.schema_version,
        "pages": pages_out,
        "totals": totals,
        "binding_methods": binding_methods,
        "edge_confidence": confidence_counts,
        "hints_json_bytes": hints_sizes,
    }
