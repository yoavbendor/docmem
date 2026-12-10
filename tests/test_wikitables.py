"""wikiplain/3: wiki tables kept as rows ("Header: value; ..."), value templates rendered as wikiplain/2; the older
extractors unchanged. Found by the Apollo product-line eval: the crewed-flight table (launch vehicle, CSM and LM
serials per flight) was dropped by wikiplain/2, so no search could find it."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from docmem.extract import RENDERERS  # noqa: E402

WIKI = """Lead.

== Crewed flights ==
Before the table.
{| class="wikitable sticky-header"
|+ Crewed missions
|-
! Mission !! width=60px|{{Abbr|LV|Launch Vehicle}} !! Crew
|-
| [[Apollo 8]] || SA-503 || [[Frank Borman]] <br />[[Jim Lovell|James Lovell]]
|-
| style="background:#eee" | [[Apollo 17]] || SA-512 ||
[[Eugene Cernan]]
|}
After the table.
{|
| plain || cells
|}
"""


def test_rows_become_header_value_lines_and_links_survive():
    md, links = RENDERERS["wikiplain/3"]("Flights", WIKI)
    lines = md.split("\n")
    assert "Crewed missions" in lines
    assert "Mission: Apollo 8; LV: SA-503; Crew: Frank Borman, James Lovell" in lines
    assert "Mission: Apollo 17; LV: SA-512; Crew: Eugene Cernan" in lines
    assert "plain; cells" in lines
    assert md.index("Before the table.") < md.index("Apollo 8") < md.index("After the table.")
    anchors = {(l["anchor"], l["target"]) for l in links if l["kind"] == "wiki"}
    assert ("James Lovell", "Jim Lovell") in anchors and ("Apollo 17", "Apollo 17") in anchors
    md_bytes = md.encode()
    for l in links:
        if l["kind"] == "wiki":
            assert md_bytes[l["offset"] : l["offset"] + l["length"]].decode() == l["anchor"]


def test_older_extractors_still_drop_tables():
    for ex in ("wikiplain/1", "wikiplain/2"):
        md, _ = RENDERERS[ex]("Flights", WIKI)
        assert "SA-503" not in md and "Before the table." in md


def test_nested_table_becomes_part_of_its_cell():
    wiki = "{|\n! A !! B\n|-\n| x ||\n{|\n| inner\n|}\n|}\n"
    md, _ = RENDERERS["wikiplain/3"]("T", wiki)
    assert "A: x" in md and "inner" in md
