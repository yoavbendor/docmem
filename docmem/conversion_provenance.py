"""Machine-readable provenance for markdown document conversions."""
from __future__ import annotations

import json
import os
import re
import subprocess
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

CONVERSION_MODEL_RE = re.compile(
    r"^\*\*Conversion model:\*\*\s*(.+?)\s*$",
    re.MULTILINE | re.IGNORECASE,
)
CONVERTED_AT_RE = re.compile(
    r"^\*\*Converted at:\*\*\s*(.+?)\s*$",
    re.MULTILINE | re.IGNORECASE,
)
VISION_BACKEND_RE = re.compile(
    r"^\*\*Vision backend:\*\*\s*(.+?)\s*$",
    re.MULTILINE | re.IGNORECASE,
)
CONVERTER_RE = re.compile(
    r"^\*\*Converter:\*\*\s*(.+?)\s*$",
    re.MULTILINE | re.IGNORECASE,
)


@dataclass(frozen=True)
class ConversionMeta:
    converter: str
    converter_version: str | None
    vision_used: bool
    vision_model: str | None
    vision_backend: str | None
    figure_dpi: int | None
    vision_max_tokens: int | None
    describe_drawings: bool
    converted_at: str
    diagram_sidecar: bool = False
    diagram_extractor: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ConversionMeta:
        return cls(
            converter=str(data.get("converter", "markitdown_vision")),
            converter_version=data.get("converter_version"),
            vision_used=bool(data.get("vision_used", False)),
            vision_model=data.get("vision_model"),
            vision_backend=data.get("vision_backend"),
            figure_dpi=data.get("figure_dpi"),
            vision_max_tokens=data.get("vision_max_tokens"),
            describe_drawings=bool(data.get("describe_drawings", False)),
            converted_at=str(data.get("converted_at", "")),
            diagram_sidecar=bool(data.get("diagram_sidecar", False)),
            diagram_extractor=data.get("diagram_extractor"),
        )


def resolve_converter_version() -> str | None:
    """Best-effort tool version (git sha or package)."""
    here = Path(__file__).resolve().parent.parent
    try:
        proc = subprocess.run(
            ["git", "-C", str(here), "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        pass
    try:
        from importlib.metadata import version

        return version("docmem")
    except Exception:
        return None


def build_conversion_meta(
    *,
    vision_used: bool = False,
    vision_model: str | None = None,
    vision_backend: str | None = None,
    figure_dpi: int | None = None,
    vision_max_tokens: int | None = None,
    describe_drawings: bool = False,
    converted_at: str | None = None,
    converter: str = "markitdown_vision",
    converter_version: str | None = None,
    diagram_sidecar: bool = False,
    diagram_extractor: str | None = None,
) -> ConversionMeta:
    if converted_at is None:
        converted_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    if converter_version is None:
        converter_version = resolve_converter_version()
    if vision_used and vision_model is None:
        vision_model = os.getenv("SAS_MARKITDOWN_VISION_MODEL")
    return ConversionMeta(
        converter=converter,
        converter_version=converter_version,
        vision_used=vision_used,
        vision_model=vision_model,
        vision_backend=vision_backend,
        figure_dpi=figure_dpi,
        vision_max_tokens=vision_max_tokens,
        describe_drawings=describe_drawings,
        converted_at=converted_at,
        diagram_sidecar=diagram_sidecar,
        diagram_extractor=diagram_extractor,
    )


def format_conversion_model_line(meta: ConversionMeta) -> str:
    if meta.vision_used and meta.vision_model:
        dpi = f", dpi={meta.figure_dpi}" if meta.figure_dpi else ""
        return f"**Conversion model:** {meta.vision_model} (vision{dpi})"
    if meta.vision_model:
        return f"**Conversion model:** {meta.vision_model}"
    return "**Conversion model:** markitdown (no vision)"


def format_conversion_header_lines(meta: ConversionMeta) -> list[str]:
    lines = [
        f"**Converter:** {meta.converter}"
        + (f" ({meta.converter_version})" if meta.converter_version else ""),
        format_conversion_model_line(meta),
    ]
    if meta.vision_backend:
        lines.append(f"**Vision backend:** {meta.vision_backend}")
    if meta.diagram_sidecar:
        extractor = meta.diagram_extractor or "vsdx_extract"
        lines.append(f"**Diagram sidecar:** {extractor}")
    lines.append(f"**Converted at:** {meta.converted_at}")
    return lines


def format_conversion_header_block(meta: ConversionMeta) -> str:
    return "\n".join(format_conversion_header_lines(meta))


def extract_conversion_header_block(text: str) -> str | None:
    """Return the conversion provenance lines if present."""
    lines: list[str] = []
    for pat in (CONVERTER_RE, CONVERSION_MODEL_RE, VISION_BACKEND_RE, CONVERTED_AT_RE):
        m = pat.search(text)
        if m:
            lines.append(m.group(0).strip())
    if not lines:
        return None
    # Preserve canonical order
    ordered: list[str] = []
    for pat in (CONVERTER_RE, CONVERSION_MODEL_RE, VISION_BACKEND_RE, CONVERTED_AT_RE):
        m = pat.search(text)
        if m:
            ordered.append(m.group(0).strip())
    return "\n".join(ordered)


def has_conversion_provenance(text: str) -> bool:
    return CONVERSION_MODEL_RE.search(text) is not None and CONVERTED_AT_RE.search(text) is not None


def parse_conversion_meta_from_markdown(text: str) -> ConversionMeta | None:
    if not has_conversion_provenance(text):
        return None
    conv_m = CONVERTER_RE.search(text)
    model_m = CONVERSION_MODEL_RE.search(text)
    backend_m = VISION_BACKEND_RE.search(text)
    at_m = CONVERTED_AT_RE.search(text)
    converter = "markitdown_vision"
    converter_version = None
    if conv_m:
        raw = conv_m.group(1).strip()
        if " (" in raw and raw.endswith(")"):
            converter, ver = raw.rsplit(" (", 1)
            converter_version = ver[:-1]
        else:
            converter = raw
    model_line = model_m.group(1).strip() if model_m else ""
    vision_used = "(vision" in model_line.lower()
    vision_model = None
    figure_dpi = None
    if model_line and model_line != "markitdown (no vision)":
        vision_model = model_line.split(" (", 1)[0].strip()
        dpi_m = re.search(r"dpi=(\d+)", model_line)
        if dpi_m:
            figure_dpi = int(dpi_m.group(1))
    return ConversionMeta(
        converter=converter,
        converter_version=converter_version,
        vision_used=vision_used,
        vision_model=vision_model,
        vision_backend=backend_m.group(1).strip() if backend_m else None,
        figure_dpi=figure_dpi,
        vision_max_tokens=None,
        describe_drawings=vision_used,
        converted_at=at_m.group(1).strip() if at_m else "",
    )


def conv_meta_sidecar_path(md_path: Path) -> Path:
    return md_path.with_suffix(".conv-meta.json")


def write_conv_meta_sidecar(md_path: Path, meta: ConversionMeta) -> Path:
    sidecar = conv_meta_sidecar_path(md_path)
    sidecar.write_text(
        json.dumps(meta.to_dict(), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return sidecar


def load_conv_meta_sidecar(md_path: Path) -> ConversionMeta | None:
    sidecar = conv_meta_sidecar_path(md_path)
    if not sidecar.is_file():
        return None
    try:
        return ConversionMeta.from_dict(json.loads(sidecar.read_text(encoding="utf-8")))
    except (json.JSONDecodeError, OSError, TypeError):
        return None


def merge_conversion_header_into_markdown(
    text: str,
    meta: ConversionMeta,
    *,
    replace_existing: bool = True,
) -> str:
    """Insert or replace conversion provenance lines after the source header."""
    block = format_conversion_header_block(meta)
    if replace_existing:
        for pat in (CONVERTER_RE, CONVERSION_MODEL_RE, VISION_BACKEND_RE, CONVERTED_AT_RE):
            text = pat.sub("", text)
        text = re.sub(r"\n{3,}", "\n\n", text)
    if has_conversion_provenance(text) and not replace_existing:
        return text
    abs_m = re.search(r"(\*\*Absolute path:\*\*[^\n]+\n)", text)
    if abs_m:
        insert_at = abs_m.end()
        return text[:insert_at] + "\n" + block + "\n" + text[insert_at:].lstrip("\n")
    if text.startswith("**Source document:**"):
        first_blank = text.find("\n\n")
        if first_blank >= 0:
            return text[: first_blank + 2] + block + "\n\n" + text[first_blank + 2 :]
    return block + "\n\n" + text
