"""Rasterize a Visio page to PNG via LibreOffice → PDF → PyMuPDF."""
from __future__ import annotations

from pathlib import Path

from docmem.libreoffice_convert import prepare_pdf_input


def rasterize_vsdx_page_png(
    vsdx_path: Path,
    dest: Path,
    *,
    page_index: int = 0,
    dpi: int = 150,
    libreoffice_bin: str | None = None,
    reuse_existing: bool = True,
) -> Path:
    """Convert ``.vsdx`` to a single-page PNG using the project LibreOffice path."""
    vsdx = vsdx_path.expanduser().resolve()
    dest = dest.expanduser().resolve()
    if reuse_existing and dest.is_file():
        return dest
    if not vsdx.is_file():
        raise FileNotFoundError(vsdx)

    try:
        import pymupdf
    except ImportError as exc:
        raise RuntimeError(
            "PyMuPDF is required for VSDX page rasterization"
        ) from exc

    pdf, tmp = prepare_pdf_input(vsdx, libreoffice_bin=libreoffice_bin)
    try:
        with pymupdf.open(pdf) as doc:
            if page_index < 0 or page_index >= doc.page_count:
                raise ValueError(f"page_index {page_index} out of range (pages={doc.page_count})")
            page = doc[page_index]
            pix = page.get_pixmap(dpi=dpi)
            dest.parent.mkdir(parents=True, exist_ok=True)
            pix.save(str(dest))
        return dest
    finally:
        if tmp is not None:
            tmp.cleanup()


def resolve_vsdx_page_png(
    vsdx_path: Path,
    *,
    png: Path | None = None,
    out_dir: Path | None = None,
    page_index: int = 0,
    dpi: int = 150,
    libreoffice_bin: str | None = None,
) -> Path:
    """Return an existing PNG or rasterize into ``out_dir``."""
    if png is not None and png.is_file():
        return png.expanduser().resolve()

    vsdx = vsdx_path.expanduser().resolve()
    work = (out_dir or vsdx.parent).expanduser().resolve()
    stem = vsdx.stem.replace(" ", "_")
    suffix = f"_page{page_index + 1}" if page_index else "_page1"
    dpi_tag = f"_{dpi}dpi" if dpi != 150 else ""
    dest = work / f"{stem}{suffix}{dpi_tag}.png"

    candidates = [
        dest,
        work / f"{stem}{suffix}.png",
        work / f"{stem}_page1.png",
    ]
    for c in candidates:
        if c.is_file():
            return c.resolve()

    return rasterize_vsdx_page_png(
        vsdx,
        dest,
        page_index=page_index,
        dpi=dpi,
        libreoffice_bin=libreoffice_bin,
        reuse_existing=False,
    )
