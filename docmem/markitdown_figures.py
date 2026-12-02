"""Vision descriptions for PDF figures, embedded in page-aligned markdown."""
from __future__ import annotations

import base64
import hashlib
import json
import logging
import mimetypes
import os
import shutil
import tempfile
from contextlib import nullcontext
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Literal

log = logging.getLogger("docmem.markitdown_figures")

FigureLinkStyle = Literal["markdown", "obsidian", "both"]
VisionBackend = Literal["anthropic", "openai"]

FIGURE_VISION_PROMPT = """You describe figures from engineering PDFs for a technical corpus
(automotive ECU, network architecture, hardware, requirements).

First classify the figure:
- **technical_diagram** — block diagrams, schematics, network topology, switch/ECU connectivity,
  labeled boxes/lines, architecture tables rendered as graphics
- **photo_or_other** — photographs, faces, product photos, lab instruments, evaluation boards,
  logos, decorative images, screenshots of tools

Respond in markdown only (no JSON, no code fences wrapping the whole answer).

## If technical_diagram

### Figure type
technical_diagram

### Title / context
Heading, section title, or caption visible on/near the figure.

### Components
Bulleted list of every named item (ECU, switch, SoC, sensor, port, module) and its role.

### Containment / grouping
What is inside what — board boundaries, dashed regions, nested boxes.

### Connections
Use a markdown table or bullets: **From** → **To** | speed/medium | protocol/VLAN |
port names (e.g. P1(M), SW3-p6) | master/slave | notes.
Include every labeled link (100M, 1G, 2.5G, 10G, PCIe, etc.) you can read.

### Attributes
VLAN IDs, IP addresses, speeds, roles, legend entries, interface types.

### Legend / notation
Explain line colors, dashed vs solid, arrow directions, symbols.

### Uncertainties
List anything unclear. Do not invent connections or labels not visible.

## If photo_or_other

### Figure type
photo_or_other

### Description
Detailed description of what is shown (people, hardware, lab setup, enclosure, instruments).

### Technical details visible
Readable labels, model numbers, connectors, equipment names.

Rules: Copy labels exactly. Prefer tables for connectivity. Be exhaustive on diagrams."""

FIGURE_VISION_GROUNDED_PROMPT = FIGURE_VISION_PROMPT + """

## Grounded Visio hints (when provided in the user message)

You may receive a JSON block of shapes and edges extracted from Visio XML.
- Treat hint **labels and edge endpoints** as authoritative for spelling and connectivity.
- Use the **image** for layout, containment, line styles, colors, speeds, VLANs, and legend.
- Merge hints with what you see; resolve conflicts in favor of the image for visual attributes
  and in favor of hints for exact component names when the image is ambiguous.
- Do **not** invent connections or labels absent from both hints and image.
- Still output the same markdown schema above (Components, Connections table, etc.)."""

_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tif", ".tiff"}


@dataclass(frozen=True)
class FigureDescribeOptions:
    dpi: int = 150
    diagram_pages_only: bool = True
    describe_all_pages: bool = False
    page_filter: Any | None = None  # DrawingPageFilter
    max_page_text_chars: int = 2_500
    max_tokens: int = 8_000
    cache_dir: Path | None = None
    pages: tuple[int, ...] | None = None  # 1-based source page numbers
    images_dir: Path | None = None  # absolute directory for saved page PNGs
    markdown_path: Path | None = None  # output .md path (for relative image links)
    save_page_images: bool = True
    link_style: FigureLinkStyle = "obsidian"
    vision_backend: VisionBackend = "anthropic"
    asset_stem: str | None = None  # original input stem for saved figure PNG names
    diagram_hints_by_page: dict[int, dict[str, Any]] | None = None
    grounded_vision: bool = False


def resolve_figure_images_dir(
    *,
    source_path: Path,
    markdown_path: Path | None = None,
    explicit_dir: Path | None = None,
) -> Path:
    """Return the directory where page figure PNGs should be written."""
    if explicit_dir is not None:
        return explicit_dir.expanduser().resolve()
    if markdown_path is not None:
        md = markdown_path.expanduser().resolve()
        return md.parent / f"{md.stem}_figures"
    src = source_path.expanduser().resolve()
    return src.parent / f"{src.stem}_figures"


def resolve_markdown_path_for_links(
    *,
    source_path: Path,
    markdown_path: Path | None = None,
) -> Path:
    """Markdown file path used to compute relative image links."""
    if markdown_path is not None:
        return markdown_path.expanduser().resolve()
    src = source_path.expanduser().resolve()
    return src.with_suffix(".md")


def pdf_page_image_filename(source_stem: str, page_num: int) -> str:
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in source_stem)
    return f"{safe}_page_{page_num:04d}.png"


def markdown_relative_path(markdown_path: Path, asset_path: Path) -> str:
    rel = os.path.relpath(
        asset_path.expanduser().resolve(),
        markdown_path.expanduser().resolve().parent,
    )
    return rel.replace("\\", "/")


def make_figure_image_reference(
    *,
    rel_path: str,
    alt: str,
    link_style: FigureLinkStyle = "obsidian",
) -> str:
    """Build Obsidian-style and/or standard markdown image references."""
    obsidian = f"![[{rel_path}|{alt}]]"
    markdown = f"![{alt}]({rel_path})"
    if link_style == "obsidian":
        return obsidian
    if link_style == "markdown":
        return markdown
    return f"{obsidian}\n\n{markdown}"


def format_document_source_header(
    source_path: Path,
    *,
    link_style: FigureLinkStyle = "obsidian",
    conversion_meta: Any | None = None,
) -> str:
    """Markdown block linking back to the original input file."""
    src = source_path.expanduser().resolve()
    abs_path = str(src)
    file_uri = src.as_uri()
    name = src.name
    obsidian = f"![[{abs_path}|{name}]]"
    markdown = f"[{name}]({file_uri})"
    if link_style == "obsidian":
        link_block = f"**Source document:** {obsidian}"
    elif link_style == "markdown":
        link_block = f"**Source document:** {markdown}"
    else:
        link_block = f"**Source document:** {obsidian}\n\n{markdown}"
    header = (
        f"{link_block}\n\n"
        f"**Absolute path:** `{abs_path}`\n"
    )
    if conversion_meta is not None:
        from docmem.conversion_provenance import format_conversion_header_block

        header += "\n" + format_conversion_header_block(conversion_meta) + "\n"
    return header + "\n---"


def prepend_source_header(
    markdown: str,
    source_path: Path,
    *,
    link_style: FigureLinkStyle = "obsidian",
    conversion_meta: Any | None = None,
) -> str:
    """Prepend a source-document header to *markdown*."""
    header = format_document_source_header(
        source_path,
        link_style=link_style,
        conversion_meta=conversion_meta,
    )
    body = markdown.lstrip("\n")
    if not body:
        return header + "\n"
    return f"{header}\n\n{body}"


def _page_text_excerpt(page: Any, *, limit: int) -> str:
    text = (page.get_text("text") or "").strip()
    if len(text) <= limit:
        return text
    return text[: limit - 3] + "..."


def _image_media_type(path: Path) -> str:
    mt, _ = mimetypes.guess_type(str(path))
    return mt or "image/png"


def _cache_path(cache_dir: Path, key: str) -> Path:
    return cache_dir / f"{key}.md"


def _figure_user_text(
    *,
    page_num: int | None,
    page_excerpt: str,
    diagram_hints: dict[str, Any] | None = None,
) -> str:
    user_parts: list[str] = []
    if page_num is not None:
        user_parts.append(f"Source document page: {page_num}")
    if page_excerpt.strip():
        user_parts.append(
            "Nearby page text (for context; the figure may extend beyond this excerpt):\n"
            f"{page_excerpt.strip()}"
        )
    if diagram_hints:
        hints_json = json.dumps(diagram_hints, ensure_ascii=False, indent=2)
        user_parts.append(
            "Structured diagram hints extracted from Visio XML (authoritative for IDs and "
            "labels; use the image for layout, speeds, colors, grouping, and anything not "
            "in hints):\n"
            f"{hints_json}"
        )
    user_parts.append("Describe the attached figure.")
    return "\n\n".join(user_parts)


def _cache_key_material(
    *,
    image_path: Path,
    model: str,
    prompt: str,
    page_num: int | None,
    diagram_hints: dict[str, Any] | None,
) -> bytes:
    data = image_path.read_bytes()
    parts = [
        data,
        model.encode(),
        prompt.encode(),
        str(page_num).encode(),
    ]
    if diagram_hints is not None:
        parts.append(
            hashlib.sha256(
                json.dumps(diagram_hints, sort_keys=True, ensure_ascii=False).encode()
            ).digest()
        )
    return b"".join(parts)


def _read_figure_cache(
    *,
    image_path: Path,
    model: str,
    prompt: str,
    page_num: int | None,
    cache_dir: Path | None,
    diagram_hints: dict[str, Any] | None = None,
) -> str | None:
    if cache_dir is None:
        return None
    cache_key = hashlib.sha256(
        _cache_key_material(
            image_path=image_path,
            model=model,
            prompt=prompt,
            page_num=page_num,
            diagram_hints=diagram_hints,
        )
    ).hexdigest()[:32]
    cached = _cache_path(cache_dir, cache_key)
    if cached.is_file():
        log.info("figure cache hit page=%s %s", page_num, cached.name)
        return cached.read_text(encoding="utf-8")
    return None


def _write_figure_cache(
    *,
    image_path: Path,
    model: str,
    prompt: str,
    page_num: int | None,
    cache_dir: Path | None,
    text: str,
    diagram_hints: dict[str, Any] | None = None,
) -> None:
    if cache_dir is None:
        return
    cache_key = hashlib.sha256(
        _cache_key_material(
            image_path=image_path,
            model=model,
            prompt=prompt,
            page_num=page_num,
            diagram_hints=diagram_hints,
        )
    ).hexdigest()[:32]
    cache_dir.mkdir(parents=True, exist_ok=True)
    _cache_path(cache_dir, cache_key).write_text(text, encoding="utf-8")


def describe_figure_image(
    image_path: Path,
    *,
    model: str,
    page_num: int | None,
    page_excerpt: str,
    prompt: str,
    max_tokens: int,
    cache_dir: Path | None,
    chat: Any | None = None,
    openai_client: Any | None = None,
    vision_backend: VisionBackend = "anthropic",
    diagram_hints: dict[str, Any] | None = None,
) -> str:
    """Describe a figure via Anthropic vision (default) or OpenAI chat."""
    cached = _read_figure_cache(
        image_path=image_path,
        model=model,
        prompt=prompt,
        page_num=page_num,
        cache_dir=cache_dir,
        diagram_hints=diagram_hints,
    )
    if cached is not None:
        return cached

    user_text = _figure_user_text(
        page_num=page_num,
        page_excerpt=page_excerpt,
        diagram_hints=diagram_hints,
    )
    backend = vision_backend
    if backend == "anthropic":
        if chat is None:
            raise RuntimeError(
                "Anthropic vision backend requires a Chat client (/v1/messages)."
            )
        out = chat.complete_with_image(
            prompt,
            user_text,
            image_path,
            max_tokens=max_tokens,
        ).strip()
    else:
        if openai_client is None:
            raise RuntimeError(
                "OpenAI vision backend requires an OpenAI client (/v1/chat/completions)."
            )
        out = _describe_image_with_openai(
            openai_client,
            model,
            image_path,
            user_text=user_text,
            prompt=prompt,
            max_tokens=max_tokens,
        ).strip()

    if not out:
        out = "_[Vision model returned an empty figure description]_"
    _write_figure_cache(
        image_path=image_path,
        model=model,
        prompt=prompt,
        page_num=page_num,
        cache_dir=cache_dir,
        text=out,
        diagram_hints=diagram_hints,
    )
    return out


def _describe_image_with_openai(
    client: Any,
    model: str,
    image_path: Path,
    *,
    user_text: str,
    prompt: str,
    max_tokens: int,
) -> str:
    b64 = base64.b64encode(image_path.read_bytes()).decode("ascii")
    uri = f"data:{_image_media_type(image_path)};base64,{b64}"
    response = client.chat.completions.create(
        model=model,
        max_tokens=max_tokens,
        messages=[
            {"role": "system", "content": prompt},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": user_text},
                    {"type": "image_url", "image_url": {"url": uri}},
                ],
            },
        ],
    )
    return (response.choices[0].message.content or "").strip()


def _describe_image_with_vision(
    client: Any,
    model: str,
    image_path: Path,
    *,
    page_num: int | None,
    page_excerpt: str,
    prompt: str,
    max_tokens: int,
    cache_dir: Path | None,
) -> str:
    """Legacy OpenAI-only entry point; prefer :func:`describe_figure_image`."""
    return describe_figure_image(
        image_path,
        model=model,
        page_num=page_num,
        page_excerpt=page_excerpt,
        prompt=prompt,
        max_tokens=max_tokens,
        cache_dir=cache_dir,
        openai_client=client,
        vision_backend="openai",
    )


def format_figure_markdown_block(
    *,
    page_num: int | None = None,
    source_name: str | None = None,
    description: str,
    image_reference: str | None = None,
) -> str:
    label = f"page {page_num}" if page_num is not None else (source_name or "figure")
    parts = [f"\n\n### Visual content — {label} (vision)\n"]
    if image_reference:
        parts.append(f"\n{image_reference.strip()}\n")
    parts.append(f"\n{description.strip()}\n")
    return "".join(parts)


def _iter_pdf_page_indices(
    page_count: int, pages: tuple[int, ...] | None
) -> Iterable[int]:
    if not pages:
        yield from range(page_count)
        return
    for p in pages:
        idx = p - 1
        if 0 <= idx < page_count:
            yield idx


def convert_pdf_to_markdown_with_figures(
    pdf_path: Path,
    *,
    model: str,
    options: FigureDescribeOptions | None = None,
    prompt: str = FIGURE_VISION_PROMPT,
    chat: Any | None = None,
    openai_client: Any | None = None,
    client: Any | None = None,
) -> str:
    """Build page-aligned text, detected tables and vision blocks."""
    import pymupdf

    from docmem.pdf_drawings_only import (
        DrawingPageFilter,
        measure_page_drawing_stats,
        render_pdf_page_png,
    )

    opts = options or FigureDescribeOptions()
    page_filter = opts.page_filter
    if page_filter is None and opts.diagram_pages_only:
        page_filter = DrawingPageFilter.diagram_pages_default(dpi=float(opts.dpi))

    effective_prompt = prompt
    if opts.grounded_vision and prompt == FIGURE_VISION_PROMPT:
        effective_prompt = FIGURE_VISION_GROUNDED_PROMPT
    hints_by_page = opts.diagram_hints_by_page or {}

    images_dir: Path | None = None
    md_for_links = resolve_markdown_path_for_links(
        source_path=pdf_path,
        markdown_path=opts.markdown_path,
    )
    if opts.save_page_images:
        images_dir = resolve_figure_images_dir(
            source_path=pdf_path,
            markdown_path=opts.markdown_path,
            explicit_dir=opts.images_dir,
        )
        images_dir.mkdir(parents=True, exist_ok=True)

    source_stem = opts.asset_stem or pdf_path.stem
    doc = pymupdf.open(pdf_path)
    sections: list[str] = []
    try:
        if images_dir is not None:
            tmpdir = images_dir
            tmp_ctx: Any = nullcontext()
        else:
            tmp_ctx = tempfile.TemporaryDirectory(prefix="sas_figure_png_")
            tmpdir = Path(tmp_ctx.name)
        with tmp_ctx:
            for pno in _iter_pdf_page_indices(doc.page_count, opts.pages):
                page_num = pno + 1
                page = doc[pno]
                excerpt = _page_text_excerpt(page, limit=opts.max_page_text_chars)
                body = (page.get_text("text") or "").strip() or "_[No extractable text on this page]_"

                section_parts = [f"## Page {page_num}\n", body]
                # PDF annotations carry hyperlink destinations that text extraction loses.
                urls = [link.get("uri") for link in page.get_links() if link.get("uri")]
                if urls:
                    section_parts.append("### Document links\n\n" + "\n".join(
                        f"- <{url}>" for url in urls))
                for table_num, table in enumerate(page.find_tables().tables, start=1):
                    section_parts.append(
                        f"### Detected table {table_num} — page {page_num}\n\n"
                        f"{table.to_markdown(fill_empty=False).strip()}"
                    )

                stats = measure_page_drawing_stats(page)
                should_describe = opts.describe_all_pages
                if not should_describe and page_filter is not None:
                    should_describe = page_filter.matches(stats)
                elif not should_describe:
                    should_describe = stats.get("paths", 0) > 0 or stats.get("images", 0) > 0

                if should_describe:
                    if images_dir is not None:
                        png_path = images_dir / pdf_page_image_filename(source_stem, page_num)
                    else:
                        png_path = tmpdir / f"page_{page_num:04d}.png"
                    render_pdf_page_png(doc, pno, png_path, dpi=opts.dpi)
                    log.info("Vision description for %s page %s", pdf_path.name, page_num)
                    page_hints = hints_by_page.get(page_num) if opts.grounded_vision else None
                    description = describe_figure_image(
                        png_path,
                        model=model,
                        page_num=page_num,
                        page_excerpt=excerpt,
                        prompt=effective_prompt,
                        max_tokens=opts.max_tokens,
                        cache_dir=opts.cache_dir,
                        chat=chat,
                        openai_client=openai_client or client,
                        vision_backend=opts.vision_backend,
                        diagram_hints=page_hints,
                    )
                    image_reference = None
                    if images_dir is not None:
                        rel = markdown_relative_path(md_for_links, png_path)
                        image_reference = make_figure_image_reference(
                            rel_path=rel,
                            alt=f"Page {page_num} figure",
                            link_style=opts.link_style,
                        )
                    section_parts.append(
                        format_figure_markdown_block(
                            page_num=page_num,
                            description=description,
                            image_reference=image_reference,
                        )
                    )

                sections.append("\n\n".join(section_parts))
    finally:
        doc.close()

    return "\n\n---\n\n".join(sections).strip() + "\n"


def convert_vsdx_to_markdown_with_figures(
    vsdx_path: Path,
    pdf_path: Path,
    *,
    doc: Any,
    model: str,
    options: FigureDescribeOptions | None = None,
    prompt: str = FIGURE_VISION_PROMPT,
    chat: Any | None = None,
    openai_client: Any | None = None,
    client: Any | None = None,
) -> str:
    """Build page-aligned markdown from LibreOffice PDF + Visio XML sidecar hints."""
    import pymupdf

    from docmem.vsdx_extract import hints_by_page

    opts = options or FigureDescribeOptions()
    grounded_opts = FigureDescribeOptions(
        dpi=opts.dpi,
        diagram_pages_only=opts.diagram_pages_only,
        describe_all_pages=opts.describe_all_pages,
        page_filter=opts.page_filter,
        max_page_text_chars=opts.max_page_text_chars,
        max_tokens=opts.max_tokens,
        cache_dir=opts.cache_dir,
        pages=opts.pages,
        images_dir=opts.images_dir,
        markdown_path=opts.markdown_path,
        save_page_images=opts.save_page_images,
        link_style=opts.link_style,
        vision_backend=opts.vision_backend,
        asset_stem=opts.asset_stem or vsdx_path.stem,
        diagram_hints_by_page=hints_by_page(doc),
        grounded_vision=True,
    )

    pdf_doc = pymupdf.open(pdf_path)
    try:
        if len(doc.pages) != pdf_doc.page_count:
            log.warning(
                "Visio page count (%s) != PDF page count (%s) for %s",
                len(doc.pages),
                pdf_doc.page_count,
                vsdx_path.name,
            )
    finally:
        pdf_doc.close()

    return convert_pdf_to_markdown_with_figures(
        pdf_path,
        model=model,
        options=grounded_opts,
        prompt=prompt,
        chat=chat,
        openai_client=openai_client,
        client=client,
    )


def convert_image_to_markdown_with_figure(
    image_path: Path,
    *,
    model: str,
    prompt: str = FIGURE_VISION_PROMPT,
    max_tokens: int = 8_000,
    cache_dir: Path | None = None,
    images_dir: Path | None = None,
    markdown_path: Path | None = None,
    save_page_images: bool = True,
    link_style: FigureLinkStyle = "obsidian",
    chat: Any | None = None,
    openai_client: Any | None = None,
    client: Any | None = None,
    vision_backend: VisionBackend = "anthropic",
) -> str:
    """Describe a standalone image file as markdown."""
    image_path = image_path.expanduser().resolve()
    vision_path = image_path
    image_reference = None
    md_for_links = resolve_markdown_path_for_links(
        source_path=image_path,
        markdown_path=markdown_path,
    )
    if save_page_images:
        out_dir = resolve_figure_images_dir(
            source_path=image_path,
            markdown_path=markdown_path,
            explicit_dir=images_dir,
        )
        out_dir.mkdir(parents=True, exist_ok=True)
        dest = out_dir / image_path.name
        if dest.resolve() != image_path:
            shutil.copy2(image_path, dest)
        vision_path = dest
        rel = markdown_relative_path(md_for_links, dest)
        image_reference = make_figure_image_reference(
            rel_path=rel,
            alt=image_path.stem.replace("_", " "),
            link_style=link_style,
        )

    description = describe_figure_image(
        vision_path,
        model=model,
        page_num=None,
        page_excerpt="",
        prompt=prompt,
        max_tokens=max_tokens,
        cache_dir=cache_dir,
        chat=chat,
        openai_client=openai_client or client,
        vision_backend=vision_backend,
    )
    title = image_path.stem.replace("_", " ")
    return (
        f"# {title}\n\n"
        f"{format_figure_markdown_block(source_name=image_path.name, description=description, image_reference=image_reference).lstrip()}"
    )


def is_figure_image_path(path: Path) -> bool:
    return path.suffix.lower() in _IMAGE_SUFFIXES


def is_pdf_path(path: Path) -> bool:
    return path.suffix.lower() == ".pdf"


def is_vsdx_path(path: Path) -> bool:
    return path.suffix.lower() == ".vsdx"
