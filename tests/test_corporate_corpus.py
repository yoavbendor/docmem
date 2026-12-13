"""The wiki pipeline (scan -> index -> scope -> export -> vault) on a corporate-shaped corpus: revisions of one
document in Archive/ and Drafts/, the same file name in several variant folders, one document as PDF and HTML,
a value two documents state differently, a 20-column workbook, ReqIF requirements (tools/corporate_corpus.py).

Each check of tools/corporate_check.py is a test here. The shapes docmem does not handle yet are strict xfails
with the reason, so a fix turns them into a failure that asks for the xfail to be removed."""

import sys
from pathlib import Path

import pytest

pytest.importorskip("nanolance")
pytest.importorskip("openpyxl")
pytest.importorskip("fitz")

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import corporate_check  # noqa: E402


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    return corporate_check.build(tmp_path_factory.mktemp("corporate"))


def _params():
    for name, (check, gap) in corporate_check.CHECKS.items():
        marks = [pytest.mark.xfail(strict=True, reason=gap)] if gap else []
        yield pytest.param(check, id=name.replace(" ", "_"), marks=marks)


@pytest.mark.parametrize("check", list(_params()))
def test_corporate_corpus(run, check):
    ok, detail = check(run)
    assert ok, detail


def test_header_row_is_not_a_data_row_of_quantities():
    """An ICD sheet: the data row holds a hint word ("CAN") and values with units; the header is row 1."""
    from docmem import structured
    rows = [("Signal", "From", "To", "Bus", "Rate", "Supply voltage", "Supply current"),
            ("PumpSpeedCmd", "Pump controller", "Coolant pump", "CAN", "500 kbps", "24 V", "2.5 A"),
            ("PressureFeedback", "Pressure sensor", "Pump controller", "Analog", "4-20 mA", "24 V", "0.02 A")]
    assert structured.header_index(rows) == 0


def test_each_corpus_file_has_exactly_one_note(run):
    """The checks look notes up by file: a lookup that matched several notes (the Engineering/, Archive/ and Drafts/
    specs share a name and a folder name) checked whichever the filesystem listed first."""
    counts = {key: len(corporate_check._note_for(run, key)) for key in run["truth"]["files"]}
    assert all(n == 1 for n in counts.values()), counts
