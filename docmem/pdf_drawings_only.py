"""Build a PDF with vector drawings and in-diagram text only (prose stripped).

Uses PyMuPDF ``page.get_drawings()`` to replay line art onto blank pages, then
re-inserts text spans (and raster images) whose bounding boxes fall inside
``page.cluster_drawings()`` regions. Prose paragraphs outside those regions are
omitted.

Example::

    python -m docmem.pdf_drawings_only \\
        docs/System_Network_Arch.pdf \\
        -o out/drawings_only.pdf \\
        --png-dir out/drawings_png \\
        --preview out/drawings_only_preview.pdf

One pass opens the source PDF once per page: filter art/text, write the slim PDF,
then rasterize each kept page to ``{png-dir}/{stem}_pageNNN.png`` (source page
number). Pages with no vector art are skipped unless ``--keep-empty-pages`` is set.
"""
from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

import pymupdf


def _rgb_from_span_color(color: int) -> tuple[float, float, float]:
    if color < 0:
        return (0.0, 0.0, 0.0)
    return (
        ((color >> 16) & 255) / 255.0,
        ((color >> 8) & 255) / 255.0,
        (color & 255) / 255.0,
    )


def _rect_intersects_any(rect: pymupdf.Rect, regions: list[pymupdf.Rect]) -> bool:
    if rect.is_empty or not regions:
        return False
    for r in regions:
        if rect.intersects(r):
            return True
    return False


def _span_center(span: dict) -> pymupdf.Point:
    bbox = pymupdf.Rect(span["bbox"])
    return pymupdf.Point((bbox.x0 + bbox.x1) / 2, (bbox.y0 + bbox.y1) / 2)


def _point_in_any(point: pymupdf.Point, regions: list[pymupdf.Rect]) -> bool:
    for region in regions:
        if region.contains(point):
            return True
    return False


def _diagram_regions(
    page: pymupdf.Page,
    *,
    drawings: list[dict],
    margin: float,
    x_tolerance: float,
    y_tolerance: float,
) -> list[pymupdf.Rect]:
    """Cluster vector paths into diagram bounding boxes."""
    clusters = page.cluster_drawings(
        drawings=drawings,
        x_tolerance=x_tolerance,
        y_tolerance=y_tolerance,
        final_filter=True,
    )
    regions: list[pymupdf.Rect] = []
    for rect in clusters:
        r = pymupdf.Rect(rect)
        if r.width < 1 or r.height < 1:
            continue
        regions.append(r + (-margin, -margin, margin, margin))

    if not regions and drawings:
        # Fallback: union of all non-clip path bboxes.
        union: pymupdf.Rect | None = None
        for path in drawings:
            if str(path.get("type", "")).startswith("clip"):
                continue
            pr = path.get("rect")
            if pr is None:
                continue
            r = pymupdf.Rect(pr)
            if r.is_empty:
                continue
            union = r if union is None else union | r
        if union is not None and not union.is_empty:
            regions.append(union + (-margin, -margin, margin, margin))

    return regions


def _is_prose_block(block: dict, page_rect: pymupdf.Rect, prose_width_ratio: float) -> bool:
    """Heuristic: full-width multi-line paragraphs are body copy, not diagram labels."""
    if block.get("type") != 0:
        return False
    bbox = pymupdf.Rect(block["bbox"])
    if bbox.width < page_rect.width * prose_width_ratio:
        return False
    lines = block.get("lines") or []
    if len(lines) < 2:
        return False
    chars = sum(len(span.get("text", "")) for line in lines for span in line.get("spans", []))
    return chars > 80


def _replay_path(shape: pymupdf.Shape, path: dict) -> None:
    if not path.get("items"):
        return
    for item in path.get("items") or []:
        if not item:
            continue
        op = item[0]
        if op == "l":
            shape.draw_line(item[1], item[2])
        elif op == "re":
            shape.draw_rect(item[1])
        elif op == "qu":
            shape.draw_quad(item[1])
        elif op == "c":
            shape.draw_bezier(item[1], item[2], item[3], item[4])
        else:
            raise ValueError(f"unhandled drawing op {op!r}")

    line_cap = path.get("lineCap")
    cap_val = max(line_cap) if line_cap else None
    stroke_opacity = path.get("stroke_opacity")
    fill_opacity = path.get("fill_opacity")
    finish_kw: dict = {
        "even_odd": path.get("even_odd", True),
        "stroke_opacity": 1 if stroke_opacity is None else stroke_opacity,
        "fill_opacity": 1 if fill_opacity is None else fill_opacity,
    }
    if path.get("closePath") is not None:
        finish_kw["closePath"] = path["closePath"]
    if path.get("lineJoin") is not None:
        finish_kw["lineJoin"] = path["lineJoin"]
    if cap_val is not None:
        finish_kw["lineCap"] = cap_val
    if path.get("fill") is not None:
        finish_kw["fill"] = path["fill"]
    if path.get("color") is not None:
        finish_kw["color"] = path["color"]
    if path.get("width") is not None:
        finish_kw["width"] = path["width"]
    if path.get("dashes") is not None:
        finish_kw["dashes"] = path["dashes"]
    shape.finish(**finish_kw)


def _path_line_length_pts(path: dict) -> float:
    """Sum segment lengths for a vector path (lines, rect perimeters, beziers)."""
    total = 0.0
    for item in path.get("items") or []:
        if not item:
            continue
        op = item[0]
        if op == "l":
            total += abs(item[1] - item[2])
        elif op == "re":
            r = pymupdf.Rect(item[1])
            total += 2.0 * (abs(r.width) + abs(r.height))
        elif op == "c":
            pts = [item[1], item[2], item[3], item[4]]
            for a, b in zip(pts, pts[1:], strict=False):
                total += abs(a - b)
    return total


def _page_line_length_pts(
    drawings: list[dict],
    *,
    exclude_frames: bool,
    max_band_height_pts: float,
    min_band_width_pts: float,
    min_aspect: float,
    max_hairline_pts: float,
    min_hairline_span_pts: float,
) -> float:
    """Total line length on a page, ignoring clips and optional decorative frames."""
    total = 0.0
    for path in drawings:
        if str(path.get("type", "")).startswith("clip"):
            continue
        if exclude_frames and _is_decorative_frame_or_rule(
            path,
            max_band_height_pts=max_band_height_pts,
            min_band_width_pts=min_band_width_pts,
            min_aspect=min_aspect,
            max_hairline_pts=max_hairline_pts,
            min_hairline_span_pts=min_hairline_span_pts,
        ):
            continue
        total += _path_line_length_pts(path)
    return total


def _path_bbox_area(path: dict) -> float:
    rect = path.get("rect")
    if rect is None:
        return 0.0
    r = pymupdf.Rect(rect)
    if r.is_empty:
        return 0.0
    return abs(r.get_area())


def _px_area_to_pdf_points(area_px: float, dpi: float) -> float:
    """Convert a pixel² threshold to PDF point² (72 pt per inch)."""
    if area_px <= 0 or dpi <= 0:
        return 0.0
    scale = dpi / 72.0
    return area_px / (scale * scale)


def _px_to_pdf_points(px: float, dpi: float) -> float:
    if px <= 0 or dpi <= 0:
        return 0.0
    return px / (dpi / 72.0)


def _is_decorative_frame_or_rule(
    path: dict,
    *,
    max_band_height_pts: float,
    min_band_width_pts: float,
    min_aspect: float,
    max_hairline_pts: float,
    min_hairline_span_pts: float,
) -> bool:
    """Section-title boxes, table rules, and hairlines — not architecture diagrams."""
    rect = path.get("rect")
    if rect is None:
        return False
    r = pymupdf.Rect(rect)
    if r.is_empty:
        return True
    w, h = abs(r.width), abs(r.height)
    if h <= max_hairline_pts and w >= min_hairline_span_pts:
        return True
    if w <= max_hairline_pts and h >= min_hairline_span_pts:
        return True
    short_side = min(w, h)
    long_side = max(w, h)
    if short_side <= max_band_height_pts and long_side >= min_band_width_pts:
        if long_side / max(short_side, 0.1) >= min_aspect:
            return True
    return False


def _image_areas_on_page(
    src_page: pymupdf.Page, min_area_pts: float
) -> tuple[float, int, int, float]:
    """Return (total_area_pts, kept_count, skipped_small_count, max_single_image_area_pts)."""
    total = 0.0
    kept = 0
    skipped = 0
    max_single = 0.0
    for entry in src_page.get_images(full=True):
        xref = int(entry[0])
        try:
            rects = src_page.get_image_rects(xref)
        except Exception:
            continue
        for rect in rects:
            bbox = pymupdf.Rect(rect)
            area = abs(bbox.get_area())
            if min_area_pts > 0 and area < min_area_pts:
                skipped += 1
                continue
            total += area
            max_single = max(max_single, area)
            kept += 1
    return total, kept, skipped, max_single


def _page_qualifies(
    stats: dict[str, int],
    *,
    page_metric: str,
    min_page_art_area_pts: float,
    min_page_line_length_pts: float,
    min_page_raster_area_pts: float,
    min_kept_paths: int,
    skip_without_art: bool,
) -> bool:
    if skip_without_art and stats["paths"] == 0 and stats["images"] == 0:
        return False
    if min_kept_paths > 0 and stats["paths"] < min_kept_paths:
        return False

    line_len = float(stats.get("line_length_pts", 0))
    art_area = float(stats.get("art_area_pts", 0))
    max_img = float(stats.get("max_image_area_pts", 0))

    line_ok = min_page_line_length_pts <= 0 or line_len >= min_page_line_length_pts
    area_ok = min_page_art_area_pts <= 0 or art_area >= min_page_art_area_pts
    raster_ok = min_page_raster_area_pts <= 0 or max_img >= min_page_raster_area_pts

    if page_metric == "line-length":
        return line_ok or raster_ok
    if page_metric == "area":
        return area_ok
    if page_metric == "either":
        return line_ok or area_ok or raster_ok
    if page_metric == "both":
        return (line_ok or raster_ok) and area_ok
    return line_ok or area_ok or raster_ok


def _filter_paths(
    paths: list[dict],
    *,
    min_area_pts: float,
    exclude_frames: bool,
    max_band_height_pts: float,
    min_band_width_pts: float,
    min_aspect: float,
    max_hairline_pts: float,
    min_hairline_span_pts: float,
) -> tuple[list[dict], int, int]:
    """Return (kept, skipped_small, skipped_frames)."""
    kept: list[dict] = []
    skipped_small = 0
    skipped_frames = 0
    for path in paths:
        if exclude_frames and _is_decorative_frame_or_rule(
            path,
            max_band_height_pts=max_band_height_pts,
            min_band_width_pts=min_band_width_pts,
            min_aspect=min_aspect,
            max_hairline_pts=max_hairline_pts,
            min_hairline_span_pts=min_hairline_span_pts,
        ):
            skipped_frames += 1
            continue
        if min_area_pts > 0 and _path_bbox_area(path) < min_area_pts:
            skipped_small += 1
            continue
        kept.append(path)
    return kept, skipped_small, skipped_frames


def _paths_for_regions(
    drawings: list[dict],
    regions: list[pymupdf.Rect],
    *,
    include_all_when_no_regions: bool,
) -> list[dict]:
    usable = [p for p in drawings if not str(p.get("type", "")).startswith("clip")]
    if not regions:
        return usable if include_all_when_no_regions else []
    out: list[dict] = []
    for path in usable:
        rect = path.get("rect")
        if rect is None:
            continue
        if _rect_intersects_any(pymupdf.Rect(rect), regions):
            out.append(path)
    return out


def _page_art_regions(
    src_page: pymupdf.Page,
    drawings: list[dict],
    *,
    margin: float,
) -> list[pymupdf.Rect]:
    """Union of all path and image bboxes — for diagram-heavy spec pages."""
    union: pymupdf.Rect | None = None
    for path in drawings:
        if str(path.get("type", "")).startswith("clip"):
            continue
        rect = path.get("rect")
        if rect is None:
            continue
        r = pymupdf.Rect(rect)
        if r.is_empty:
            continue
        union = r if union is None else union | r
    for info in src_page.get_image_info(hashes=True):
        r = pymupdf.Rect(info["bbox"])
        if r.is_empty:
            continue
        union = r if union is None else union | r
    if union is None or union.is_empty:
        return []
    return [union + (-margin, -margin, margin, margin)]


def _insert_page_images(
    src_page: pymupdf.Page,
    out_page: pymupdf.Page,
    src_doc: pymupdf.Document,
    regions: list[pymupdf.Rect],
    *,
    all_images: bool,
    min_area_pts: float = 0.0,
) -> tuple[int, int]:
    """Return (inserted_count, skipped_small_count)."""
    count = 0
    skipped = 0
    for entry in src_page.get_images(full=True):
        xref = int(entry[0])
        try:
            rects = src_page.get_image_rects(xref)
        except Exception:
            continue
        for rect in rects:
            bbox = pymupdf.Rect(rect)
            if min_area_pts > 0 and abs(bbox.get_area()) < min_area_pts:
                skipped += 1
                continue
            if not all_images and regions and not _rect_intersects_any(bbox, regions):
                continue
            try:
                extracted = src_doc.extract_image(xref)
                out_page.insert_image(bbox, stream=extracted["image"])
                count += 1
            except Exception:
                continue
    return count, skipped


def _copy_page_drawings_and_labels(
    src_page: pymupdf.Page,
    out_page: pymupdf.Page,
    src_doc: pymupdf.Document,
    *,
    mode: str,
    margin: float,
    x_tolerance: float,
    y_tolerance: float,
    prose_width_ratio: float,
    include_images: bool,
    min_area_pts: float = 0.0,
    exclude_frames: bool = True,
    max_band_height_pts: float = 18.0,
    min_band_width_pts: float = 80.0,
    frame_min_aspect: float = 5.0,
    max_hairline_pts: float = 1.5,
    min_hairline_span_pts: float = 40.0,
) -> dict[str, int]:
    """Return counts: paths, text_spans, images, paths_skipped_small, images_skipped_small."""
    stats: dict[str, int] = {
        "paths": 0,
        "text_spans": 0,
        "images": 0,
        "paths_skipped_small": 0,
        "paths_skipped_frames": 0,
        "images_skipped_small": 0,
        "art_area_pts": 0,
        "line_length_pts": 0,
        "max_image_area_pts": 0,
    }
    drawings = src_page.get_drawings()
    stats["line_length_pts"] = int(
        _page_line_length_pts(
            drawings,
            exclude_frames=exclude_frames,
            max_band_height_pts=max_band_height_pts,
            min_band_width_pts=min_band_width_pts,
            min_aspect=frame_min_aspect,
            max_hairline_pts=max_hairline_pts,
            min_hairline_span_pts=min_hairline_span_pts,
        )
    )
    if mode == "page-art":
        regions = _page_art_regions(src_page, drawings, margin=margin)
        paths = [
            p for p in drawings if not str(p.get("type", "")).startswith("clip")
        ]
    else:
        regions = _diagram_regions(
            src_page,
            drawings=drawings,
            margin=margin,
            x_tolerance=x_tolerance,
            y_tolerance=y_tolerance,
        )
        paths = _paths_for_regions(
            drawings,
            regions,
            include_all_when_no_regions=not regions,
        )

    paths, skipped_small, skipped_frames = _filter_paths(
        paths,
        min_area_pts=min_area_pts,
        exclude_frames=exclude_frames,
        max_band_height_pts=max_band_height_pts,
        min_band_width_pts=min_band_width_pts,
        min_aspect=frame_min_aspect,
        max_hairline_pts=max_hairline_pts,
        min_hairline_span_pts=min_hairline_span_pts,
    )
    stats["paths_skipped_small"] = skipped_small
    stats["paths_skipped_frames"] = skipped_frames
    path_area = sum(_path_bbox_area(p) for p in paths)
    img_area, img_kept, img_skip, max_img_area = _image_areas_on_page(
        src_page, min_area_pts
    )
    stats["images_skipped_small"] += img_skip
    stats["art_area_pts"] = int(path_area + img_area)
    stats["max_image_area_pts"] = int(max_img_area)

    shape = out_page.new_shape()
    for path in paths:
        _replay_path(shape, path)
        stats["paths"] += 1
    shape.commit()

    blocks = src_page.get_text("dict", flags=pymupdf.TEXTFLAGS_TEXT)["blocks"]
    for block in blocks:
        if _is_prose_block(block, src_page.rect, prose_width_ratio):
            continue
        for line in block.get("lines") or []:
            for span in line.get("spans") or []:
                if not span.get("text", "").strip():
                    continue
                if mode != "page-art" and regions:
                    if not _rect_intersects_any(
                        pymupdf.Rect(span["bbox"]), regions
                    ) and not _point_in_any(_span_center(span), regions):
                        continue
                origin = span.get("origin") or span["bbox"][:2]
                point = pymupdf.Point(origin[0], origin[1])
                out_page.insert_text(
                    point,
                    span["text"],
                    fontsize=max(span.get("size", 11), 4),
                    fontname="helv",
                    color=_rgb_from_span_color(int(span.get("color", 0))),
                )
                stats["text_spans"] += 1

    if include_images:
        img_count, img_skipped = _insert_page_images(
            src_page,
            out_page,
            src_doc,
            regions,
            all_images=(mode == "page-art"),
            min_area_pts=min_area_pts,
        )
        stats["images"] = img_count
        stats["images_skipped_small"] = img_skipped

    return stats


def measure_page_drawing_stats(
    src_page: pymupdf.Page,
    *,
    mode: str = "page-art",
    margin: float = 8.0,
    x_tolerance: float = 5.0,
    y_tolerance: float = 5.0,
    min_area_pts: float = 0.0,
    exclude_frames: bool = True,
    max_band_height_pts: float = 18.0,
    min_band_width_pts: float = 80.0,
    frame_min_aspect: float = 5.0,
    max_hairline_pts: float = 1.5,
    min_hairline_span_pts: float = 40.0,
) -> dict[str, int]:
    """Measure vector/image signals on a page without building an output page."""
    stats: dict[str, int] = {
        "paths": 0,
        "images": 0,
        "paths_skipped_small": 0,
        "paths_skipped_frames": 0,
        "images_skipped_small": 0,
        "art_area_pts": 0,
        "line_length_pts": 0,
        "max_image_area_pts": 0,
    }
    drawings = src_page.get_drawings()
    stats["line_length_pts"] = int(
        _page_line_length_pts(
            drawings,
            exclude_frames=exclude_frames,
            max_band_height_pts=max_band_height_pts,
            min_band_width_pts=min_band_width_pts,
            min_aspect=frame_min_aspect,
            max_hairline_pts=max_hairline_pts,
            min_hairline_span_pts=min_hairline_span_pts,
        )
    )
    if mode == "page-art":
        paths = [
            p for p in drawings if not str(p.get("type", "")).startswith("clip")
        ]
    else:
        regions = _diagram_regions(
            src_page,
            drawings=drawings,
            margin=margin,
            x_tolerance=x_tolerance,
            y_tolerance=y_tolerance,
        )
        paths = _paths_for_regions(
            drawings,
            regions,
            include_all_when_no_regions=not regions,
        )

    paths, skipped_small, skipped_frames = _filter_paths(
        paths,
        min_area_pts=min_area_pts,
        exclude_frames=exclude_frames,
        max_band_height_pts=max_band_height_pts,
        min_band_width_pts=min_band_width_pts,
        min_aspect=frame_min_aspect,
        max_hairline_pts=max_hairline_pts,
        min_hairline_span_pts=min_hairline_span_pts,
    )
    stats["paths"] = len(paths)
    stats["paths_skipped_small"] = skipped_small
    stats["paths_skipped_frames"] = skipped_frames
    path_area = sum(_path_bbox_area(p) for p in paths)
    img_area, img_kept, img_skip, max_img_area = _image_areas_on_page(
        src_page, min_area_pts
    )
    stats["images"] = img_kept
    stats["images_skipped_small"] = img_skip
    stats["art_area_pts"] = int(path_area + img_area)
    stats["max_image_area_pts"] = int(max_img_area)
    return stats


@dataclass(frozen=True)
class DrawingPageFilter:
    """Criteria for treating a PDF page as figure/diagram content."""

    page_metric: str = "line-length"
    min_page_line_length_pts: float = 0.0
    min_page_raster_area_pts: float = 0.0
    min_page_art_area_pts: float = 0.0
    min_kept_paths: int = 0
    skip_without_art: bool = False

    @classmethod
    def diagram_pages_default(cls, *, dpi: float = 150.0) -> DrawingPageFilter:
        return cls(
            page_metric="line-length",
            min_page_line_length_pts=_px_to_pdf_points(2_000.0, dpi),
            min_page_raster_area_pts=_px_area_to_pdf_points(400_000.0, dpi),
            min_kept_paths=1,
            skip_without_art=True,
        )

    def matches(self, stats: dict[str, int]) -> bool:
        return _page_qualifies(
            stats,
            page_metric=self.page_metric,
            min_page_art_area_pts=self.min_page_art_area_pts,
            min_page_line_length_pts=self.min_page_line_length_pts,
            min_page_raster_area_pts=self.min_page_raster_area_pts,
            min_kept_paths=self.min_kept_paths,
            skip_without_art=self.skip_without_art,
        )


def render_pdf_page_png(
    doc: pymupdf.Document,
    page_index: int,
    dest: Path,
    *,
    dpi: int = 150,
) -> Path:
    """Rasterize one PDF page to PNG."""
    page = doc[page_index]
    zoom = dpi / 72.0
    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
    dest.parent.mkdir(parents=True, exist_ok=True)
    pix.save(dest)
    return dest


def extract_drawings_only_pdf(
    input_pdf: Path,
    output_pdf: Path,
    *,
    pages: list[int] | None = None,
    mode: str = "page-art",
    margin: float = 8.0,
    x_tolerance: float = 5.0,
    y_tolerance: float = 5.0,
    prose_width_ratio: float = 0.72,
    include_images: bool = True,
    keep_empty_pages: bool = False,
    min_area_pts: float = 0.0,
    min_page_art_area_pts: float = 0.0,
    min_page_line_length_pts: float = 0.0,
    min_page_raster_area_pts: float = 0.0,
    page_metric: str = "line-length",
    min_kept_paths: int = 0,
    skip_without_art: bool = False,
    exclude_frames: bool = True,
    max_band_height_pts: float = 18.0,
    min_band_width_pts: float = 80.0,
    frame_min_aspect: float = 5.0,
    max_hairline_pts: float = 1.5,
    min_hairline_span_pts: float = 40.0,
) -> tuple[list[dict[str, int | str]], list[int]]:
    """Write diagram-only PDF.

    Returns per-page stats (1-based page numbers) and source page numbers
    actually written to the output PDF (same order as output pages).
    """
    src = pymupdf.open(input_pdf)
    out = pymupdf.open()
    page_indices = pages if pages is not None else list(range(src.page_count))
    report: list[dict[str, int | str]] = []
    written_source_pages: list[int] = []

    try:
        for pno in page_indices:
            if pno < 0 or pno >= src.page_count:
                raise ValueError(f"page {pno + 1} out of range (document has {src.page_count} pages)")
            src_page = src[pno]
            rect = src_page.rect
            out_page = out.new_page(width=rect.width, height=rect.height)
            stats = _copy_page_drawings_and_labels(
                src_page,
                out_page,
                src,
                mode=mode,
                margin=margin,
                x_tolerance=x_tolerance,
                y_tolerance=y_tolerance,
                prose_width_ratio=prose_width_ratio,
                include_images=include_images,
                min_area_pts=min_area_pts,
                exclude_frames=exclude_frames,
                max_band_height_pts=max_band_height_pts,
                min_band_width_pts=min_band_width_pts,
                frame_min_aspect=frame_min_aspect,
                max_hairline_pts=max_hairline_pts,
                min_hairline_span_pts=min_hairline_span_pts,
            )
            stats["page"] = pno + 1
            included = _page_qualifies(
                stats,
                page_metric=page_metric,
                min_page_art_area_pts=min_page_art_area_pts,
                min_page_line_length_pts=min_page_line_length_pts,
                min_page_raster_area_pts=min_page_raster_area_pts,
                min_kept_paths=min_kept_paths,
                skip_without_art=skip_without_art,
            )
            stats["included"] = int(included)
            if not included and not keep_empty_pages:
                out.delete_page(-1)
            elif included:
                written_source_pages.append(pno + 1)
            report.append(stats)
        output_pdf.parent.mkdir(parents=True, exist_ok=True)
        if out.page_count == 0:
            if output_pdf.exists():
                output_pdf.unlink()
        else:
            out.save(output_pdf, garbage=3, deflate=True)
    finally:
        out.close()
        src.close()

    return report, written_source_pages


def _write_preview(input_pdf: Path, preview_path: Path, dpi: int) -> None:
    """Rasterize output PDF to a multi-page preview PDF for quick viewing."""
    doc = pymupdf.open(input_pdf)
    try:
        out = pymupdf.open()
        zoom = dpi / 72.0
        mat = pymupdf.Matrix(zoom, zoom)
        for page in doc:
            pix = page.get_pixmap(matrix=mat, alpha=False)
            pr = out.new_page(width=pix.width, height=pix.height)
            pr.insert_image(pr.rect, pixmap=pix)
        preview_path.parent.mkdir(parents=True, exist_ok=True)
        out.save(preview_path, garbage=3, deflate=True)
        out.close()
    finally:
        doc.close()


def _write_page_pngs(
    filtered_pdf: Path,
    png_dir: Path,
    *,
    name_stem: str,
    source_pages: list[int],
    dpi: int,
) -> list[Path]:
    """Rasterize each page of the filtered PDF; filenames use **source** page numbers."""
    png_dir.mkdir(parents=True, exist_ok=True)
    doc = pymupdf.open(filtered_pdf)
    written: list[Path] = []
    try:
        zoom = dpi / 72.0
        mat = pymupdf.Matrix(zoom, zoom)
        if len(source_pages) != doc.page_count:
            raise ValueError(
                f"page map length {len(source_pages)} != filtered PDF pages {doc.page_count}"
            )
        for out_idx, src_page in enumerate(source_pages):
            pix = doc[out_idx].get_pixmap(matrix=mat, alpha=False)
            path = png_dir / f"{name_stem}_page{src_page:03d}.png"
            pix.save(path)
            written.append(path)
    finally:
        doc.close()
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Extract vector drawings and in-diagram text from a PDF into a new PDF "
            "(prose outside diagram clusters removed)."
        ),
    )
    parser.add_argument("input", type=Path, help="Source PDF")
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        required=True,
        help="Output PDF (vector replay + diagram text)",
    )
    parser.add_argument(
        "--pages",
        default=None,
        help="Comma-separated 1-based page numbers (default: all pages)",
    )
    parser.add_argument(
        "--png-dir",
        type=Path,
        default=None,
        help=(
            "Also write one PNG per kept page, named "
            "{stem}_pageNNN.png with NNN = source PDF page number"
        ),
    )
    parser.add_argument(
        "--png-dpi",
        type=int,
        default=150,
        help="DPI for --png-dir exports (default 150)",
    )
    parser.add_argument(
        "--png-stem",
        default=None,
        help="Base name for PNG files (default: output PDF stem)",
    )
    parser.add_argument(
        "--preview",
        type=Path,
        default=None,
        help="Optional rasterized preview PDF path for viewing in any viewer",
    )
    parser.add_argument("--preview-dpi", type=int, default=150)
    parser.add_argument(
        "--mode",
        choices=("page-art", "cluster"),
        default="page-art",
        help=(
            "page-art: all vectors + images on page, drop wide prose blocks (best for dense schematics); "
            "cluster: only art inside cluster_drawings() regions"
        ),
    )
    parser.add_argument("--margin", type=float, default=8.0, help="Expand diagram clusters (pt)")
    parser.add_argument("--x-tolerance", type=float, default=5.0)
    parser.add_argument("--y-tolerance", type=float, default=5.0)
    parser.add_argument(
        "--prose-width-ratio",
        type=float,
        default=0.72,
        help="Drop text blocks wider than this fraction of page width with long copy",
    )
    parser.add_argument("--no-images", action="store_true", help="Skip embedded images in clusters")
    parser.add_argument(
        "--min-graphic-area-px",
        type=float,
        default=0.0,
        help=(
            "Skip vector paths and images whose bounding box is smaller than this "
            "area in square pixels (e.g. 400 drops tiny table highlight boxes). "
            "0 = no filter. Converted to PDF points via --min-graphic-area-dpi."
        ),
    )
    parser.add_argument(
        "--min-graphic-area",
        type=float,
        default=0.0,
        help="Same as --min-graphic-area-px but area is in square PDF points (72 pt = 1 inch)",
    )
    parser.add_argument(
        "--min-graphic-area-dpi",
        type=float,
        default=150.0,
        help="DPI used to convert --min-graphic-area-px to PDF points (default 150)",
    )
    parser.add_argument(
        "--page-metric",
        choices=("line-length", "area", "either", "both"),
        default="line-length",
        help=(
            "How to decide if a page is a diagram page: line-length (sum of route/line "
            "segments, best for dense schematics), area (bbox area), either, both"
        ),
    )
    parser.add_argument(
        "--min-page-line-length-px",
        type=float,
        default=0.0,
        help=(
            "Skip pages whose total vector line length (excluding section frames) is "
            "below this threshold in pixels. Diagram pages have long interconnects."
        ),
    )
    parser.add_argument(
        "--min-page-line-length",
        type=float,
        default=0.0,
        help="Like --min-page-line-length-px but in PDF points",
    )
    parser.add_argument(
        "--min-page-raster-area-px",
        type=float,
        default=0.0,
        help=(
            "Also keep pages with a single large embedded image above this area (px²), "
            "for rasterized topology figures"
        ),
    )
    parser.add_argument(
        "--min-page-raster-area",
        type=float,
        default=0.0,
        help="Like --min-page-raster-area-px but in square PDF points",
    )
    parser.add_argument(
        "--min-page-art-area-px",
        type=float,
        default=0.0,
        help=(
            "Skip pages when kept vector+image bbox area is below this (square pixels). "
            "Legacy metric; prefer --min-page-line-length-px for dense schematics."
        ),
    )
    parser.add_argument(
        "--min-page-art-area",
        type=float,
        default=0.0,
        help="Like --min-page-art-area-px but in square PDF points",
    )
    parser.add_argument(
        "--min-kept-paths",
        type=int,
        default=0,
        help="Skip pages with fewer than N vector paths after --min-graphic-area filtering",
    )
    parser.add_argument(
        "--skip-text-only-pages",
        action="store_true",
        help="Skip pages with no vector paths and no images after small-art filtering",
    )
    parser.add_argument(
        "--diagram-pages-only",
        action="store_true",
        help=(
            "Shortcut: --page-metric line-length --min-page-line-length-px 2000 "
            "--min-page-raster-area-px 400000 --exclude section frames (not area)"
        ),
    )
    parser.add_argument(
        "--keep-section-frames",
        action="store_true",
        help=(
            "Keep thin boxes/bands around section titles and table rules "
            "(default: drop them as decorative frames)"
        ),
    )
    parser.add_argument(
        "--max-frame-height-px",
        type=float,
        default=35.0,
        help=(
            "Drop filled/stroke boxes whose shorter side is below this height in px "
            "and longer side is wide (section title bands; default 35)"
        ),
    )
    parser.add_argument(
        "--max-frame-height",
        type=float,
        default=0.0,
        help="Like --max-frame-height-px but in PDF points (overrides px if set)",
    )
    parser.add_argument(
        "--keep-empty-pages",
        action="store_true",
        help="Keep blank pages when a source page has no diagram content",
    )
    args = parser.parse_args(argv)

    src_path = args.input.expanduser().resolve()
    if not src_path.is_file():
        parser.error(f"input not found: {src_path}")

    pages: list[int] | None = None
    if args.pages:
        pages = [int(p.strip()) - 1 for p in args.pages.split(",") if p.strip()]

    out_path = args.output.expanduser().resolve()
    if args.min_graphic_area_px > 0 and args.min_graphic_area > 0:
        parser.error("use only one of --min-graphic-area-px or --min-graphic-area")
    dpi = args.min_graphic_area_dpi
    if args.min_graphic_area_px > 0:
        min_area_pts = _px_area_to_pdf_points(args.min_graphic_area_px, dpi)
    else:
        min_area_pts = max(0.0, args.min_graphic_area)

    min_page_art_area_px = args.min_page_art_area_px
    min_page_line_length_px = args.min_page_line_length_px
    min_page_raster_area_px = args.min_page_raster_area_px
    page_metric = args.page_metric
    min_kept_paths = args.min_kept_paths
    skip_without_art = args.skip_text_only_pages
    if args.diagram_pages_only:
        page_metric = "line-length"
        if min_page_line_length_px <= 0:
            min_page_line_length_px = 2_000.0
        if min_page_raster_area_px <= 0:
            min_page_raster_area_px = 400_000.0
        min_page_art_area_px = 0.0
        if min_kept_paths <= 0:
            min_kept_paths = 1
        skip_without_art = True

    exclude_frames = not args.keep_section_frames
    if args.max_frame_height > 0:
        max_band_height_pts = args.max_frame_height
    else:
        max_band_height_pts = _px_to_pdf_points(args.max_frame_height_px, dpi)

    if args.min_page_art_area_px > 0 and args.min_page_art_area > 0:
        parser.error("use only one of --min-page-art-area-px or --min-page-art-area")
    if args.min_page_line_length_px > 0 and args.min_page_line_length > 0:
        parser.error("use only one of --min-page-line-length-px or --min-page-line-length")
    if args.min_page_raster_area_px > 0 and args.min_page_raster_area > 0:
        parser.error("use only one of --min-page-raster-area-px or --min-page-raster-area")

    if min_page_art_area_px > 0:
        min_page_art_area_pts = _px_area_to_pdf_points(min_page_art_area_px, dpi)
    else:
        min_page_art_area_pts = max(0.0, args.min_page_art_area)
    if min_page_line_length_px > 0:
        min_page_line_length_pts = _px_to_pdf_points(min_page_line_length_px, dpi)
    else:
        min_page_line_length_pts = max(0.0, args.min_page_line_length)
    if min_page_raster_area_px > 0:
        min_page_raster_area_pts = _px_area_to_pdf_points(min_page_raster_area_px, dpi)
    else:
        min_page_raster_area_pts = max(0.0, args.min_page_raster_area)

    if min_area_pts > 0 and (
        min_page_line_length_pts <= 0
        and min_page_art_area_pts <= 0
        and not skip_without_art
    ):
        print(
            "Note: --min-graphic-area-px only removes small shapes per page. "
            "Add --diagram-pages-only or --min-page-line-length-px to drop table pages.",
            file=sys.stderr,
        )

    report, written_source_pages = extract_drawings_only_pdf(
        src_path,
        out_path,
        pages=pages,
        mode=args.mode,
        margin=args.margin,
        x_tolerance=args.x_tolerance,
        y_tolerance=args.y_tolerance,
        prose_width_ratio=args.prose_width_ratio,
        include_images=not args.no_images,
        keep_empty_pages=args.keep_empty_pages,
        min_area_pts=min_area_pts,
        min_page_art_area_pts=min_page_art_area_pts,
        min_page_line_length_pts=min_page_line_length_pts,
        min_page_raster_area_pts=min_page_raster_area_pts,
        page_metric=page_metric,
        min_kept_paths=min_kept_paths,
        skip_without_art=skip_without_art,
        exclude_frames=exclude_frames,
        max_band_height_pts=max_band_height_pts,
    )

    included_rows = [r for r in report if r.get("included")]
    skipped_pages = len(report) - len(included_rows)
    if not written_source_pages:
        print(
            "No pages matched filters; output PDF was not written.",
            file=sys.stderr,
        )
        return 1
    print(
        f"Wrote {out_path} ({len(written_source_pages)} pages included, "
        f"{skipped_pages} source pages skipped)",
        file=sys.stderr,
    )
    for row in included_rows:
        skip = ""
        if (
            row.get("paths_skipped_small")
            or row.get("paths_skipped_frames")
            or row.get("images_skipped_small")
        ):
            skip = (
                f" skipped_small=paths:{row.get('paths_skipped_small', 0)}"
                f" frames:{row.get('paths_skipped_frames', 0)}"
                f" imgs:{row.get('images_skipped_small', 0)}"
            )
        print(
            f"  page {row['page']}: paths={row['paths']} "
            f"text_spans={row['text_spans']} images={row['images']} "
            f"line_len_pts={row.get('line_length_pts', 0)} "
            f"max_img_pts={row.get('max_image_area_pts', 0)}{skip}",
            file=sys.stderr,
        )
    if min_area_pts > 0:
        if args.min_graphic_area_px > 0:
            print(
                f"Min graphic bbox area: {min_area_pts:.1f} pt² "
                f"(={args.min_graphic_area_px} px² @ {args.min_graphic_area_dpi} DPI)",
                file=sys.stderr,
            )
        else:
            print(
                f"Min graphic bbox area: {min_area_pts:.1f} pt²",
                file=sys.stderr,
            )

    if args.png_dir and written_source_pages:
        png_dir = args.png_dir.expanduser().resolve()
        stem = args.png_stem or out_path.stem
        png_paths = _write_page_pngs(
            out_path,
            png_dir,
            name_stem=stem,
            source_pages=written_source_pages,
            dpi=args.png_dpi,
        )
        print(f"Wrote {len(png_paths)} PNGs under {png_dir}", file=sys.stderr)
        for path in png_paths:
            print(f"  {path.name}", file=sys.stderr)

    if args.preview:
        preview_path = args.preview.expanduser().resolve()
        _write_preview(out_path, preview_path, args.preview_dpi)
        print(f"Wrote preview {preview_path} @ {args.preview_dpi} DPI", file=sys.stderr)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
