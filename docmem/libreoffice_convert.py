"""Headless LibreOffice conversion helpers (shared by seed and markitdown)."""
from __future__ import annotations

import os
import shutil
import signal
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path

# Formats converted to PDF before the PyMuPDF figure pipeline runs.
OFFICE_PDF_SUFFIXES = frozenset({".docx", ".pptx", ".vsdx"})


def is_vsdx_path(path: Path) -> bool:
    return path.suffix.lower() == ".vsdx"


def needs_libreoffice_pdf_conversion(path: Path) -> bool:
    return path.suffix.lower() in OFFICE_PDF_SUFFIXES


TIMEOUT = 180  # seconds for one document


@lru_cache(maxsize=1)
def resolve_libreoffice_from_module() -> str | None:
    """Try environment-modules path: module load libreoffice; command -v soffice."""
    shell_snippet = (
        "source /etc/profile >/dev/null 2>&1 || true; "
        "source /etc/profile.d/modules.sh >/dev/null 2>&1 || true; "
        "module load libreoffice >/dev/null 2>&1 || true; "
        "command -v soffice || command -v libreoffice || true"
    )
    proc = subprocess.run(["bash", "-lc", shell_snippet], capture_output=True, text=True)
    candidate = proc.stdout.strip().splitlines()
    if not candidate:
        return None
    cmd_path = candidate[-1].strip()
    if cmd_path and os.access(cmd_path, os.X_OK):
        return cmd_path
    return None


def resolve_libreoffice_cmd(explicit_bin: str | None = None) -> str | None:
    candidates: list[str] = []
    if explicit_bin:
        candidates.append(explicit_bin)
    env_bin = os.getenv("DOCMEM_LIBREOFFICE_BIN")
    if env_bin:
        candidates.append(env_bin)
    candidates.extend(
        [
            "libreoffice",
            "soffice",
            "/usr/bin/libreoffice",
            "/usr/bin/soffice",
            "/usr/lib/libreoffice/program/soffice",
            "/opt/libreoffice/program/soffice",
            "/snap/bin/libreoffice",
        ]
    )
    for cand in candidates:
        if not cand:
            continue
        if Path(cand).is_absolute():
            if os.access(cand, os.X_OK):
                return cand
            continue
        found = shutil.which(cand)
        if found:
            return found
    return resolve_libreoffice_from_module()


@lru_cache(maxsize=1)
def _profile() -> tempfile.TemporaryDirectory[str]:
    """Settings of our own, for this process: with the user's, nothing is converted while their LibreOffice is open."""
    return tempfile.TemporaryDirectory(prefix="docmem_lo_profile_")


def _run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True) as proc:
        try:
            out, err = proc.communicate(timeout=TIMEOUT)
        except BaseException as e:
            os.killpg(proc.pid, signal.SIGKILL)  # soffice is a script: the program is its child
            if isinstance(e, subprocess.TimeoutExpired):
                raise RuntimeError(f"LibreOffice did not finish in {TIMEOUT} seconds") from e
            raise
    return subprocess.CompletedProcess(cmd, proc.returncode, out, err)


def convert_with_libreoffice(
    *,
    libreoffice: str,
    input_path: Path,
    outdir: Path,
    convert_to: str,
    expected_suffix: str,
) -> Path:
    cmd = [
        libreoffice,
        f"-env:UserInstallation={Path(_profile().name).as_uri()}",
        "--headless",
        "--convert-to",
        convert_to,
        "--outdir",
        str(outdir),
        str(input_path),
    ]
    proc = _run(cmd)
    if proc.returncode != 0:
        raise RuntimeError(
            "LibreOffice conversion failed.\n"
            f"Command: {' '.join(cmd)}\n"
            f"stderr: {proc.stderr.strip() or '<empty>'}\n"
            f"stdout: {proc.stdout.strip() or '<empty>'}"
        )
    preferred = outdir / f"{input_path.stem}{expected_suffix}"
    if preferred.exists():
        return preferred
    produced = sorted(outdir.glob(f"*{expected_suffix}"))
    if produced:
        return produced[0]
    raise RuntimeError(
        "LibreOffice reported success but expected converted file was not produced.\n"
        f"Expected suffix: {expected_suffix}\n"
        f"Output directory: {outdir}"
    )


def prepare_pdf_input(
    input_path: Path,
    *,
    libreoffice_bin: str | None = None,
) -> tuple[Path, tempfile.TemporaryDirectory[str] | None]:
    """Return a PDF path for *input_path*, converting via LibreOffice when needed."""
    if input_path.suffix.lower() == ".pdf":
        return input_path, None

    libreoffice = resolve_libreoffice_cmd(libreoffice_bin)
    if not libreoffice:
        raise RuntimeError(
            f"LibreOffice, which converts {input_path.suffix} files, was not found: put it on the PATH "
            "or name its program in DOCMEM_LIBREOFFICE_BIN"
        )

    tmpdir = tempfile.TemporaryDirectory(prefix="sas_lo_pdf_")
    outdir = Path(tmpdir.name)
    pdf_path = convert_with_libreoffice(
        libreoffice=libreoffice,
        input_path=input_path,
        outdir=outdir,
        convert_to="pdf",
        expected_suffix=".pdf",
    )
    return pdf_path, tmpdir
