"""A corporate-shaped test corpus: one invented program's document folder, with the shapes real company corpora
have and clean public wikis do not.

    python3 tools/corporate_corpus.py OUT          # writes OUT/corpus/... and OUT/truth.json

The program is a coolant pump skid built in two variants, SKID-B0 and SKID-B1. Its folder holds:

- a specification as a wiki-style HTML page (navigation, breadcrumb, revision line, a variant table), with its
  superseded revision in ``Archive/`` and a proposed one in ``Drafts/``: three documents of one name;
- an interface control document (ICD) workbook per variant folder, and an older one in ``Archive/``: the same
  file name in three folders;
- a thermal ICD saved twice, as PDF and as HTML: one document, two files;
- a value the specification and the thermal ICD state differently (the controller's power): a conflict;
- a 20-column bill of materials workbook (rows wider than any 400-character cut);
- requirements as ReqIF (as Polarion or DOORS export them), and a CSV test log;
- values in engineering units: degC, bar, mA, kbps, L/min, ms.

``truth.json`` records what a reader should conclude: which document is current, which files are one document,
which values conflict, and the values each variant has. Everything is invented; nothing is read from a network.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROGRAM = "Coolant Skid"
ROOT = "Shared Documents"

NAV = ('<nav class="breadcrumb"><a href="/">Home</a> / <a href="/eng">Engineering</a> / {title}</nav>\n'
       '<div class="sidebar"><ul><li><a href="/eng">Engineering space</a></li><li>Recently viewed</li></ul></div>\n')


def spec_html(rev: str, date: str, status: str, power_b0: str, controller_w: str, extra: str = "") -> str:
    title = "System Specification"
    return f"""<!DOCTYPE html>
<html><head><title>{title}</title></head><body>
{NAV.format(title=title)}<main>
<h1>{title}</h1>
<p class="meta">Revision {rev} · {date} · Status: {status} · Owner: Systems team</p>
<h2>Overview</h2>
<p>The {PROGRAM} circulates coolant through a heat exchanger. It is built in two variants, SKID-B0 and SKID-B1,
which share the pump controller, the pressure sensor and the control cabinet.</p>
<h2>Variants</h2>
<table>
<tr><th>Parameter</th><th>SKID-B0</th><th>SKID-B1</th></tr>
<tr><td>Coolant pump motor power</td><td>{power_b0}</td><td>4.0 kW</td></tr>
<tr><td>Flow rate</td><td>120 L/min</td><td>160 L/min</td></tr>
<tr><td>Skid mass</td><td>210 kg</td><td>245 kg</td></tr>
<tr><td>Control bus</td><td>CAN 500 kbps</td><td>CAN 1 Mbps</td></tr>
</table>
<h2>Pump controller</h2>
<p>The pump controller power is {controller_w} at 24 V. Operating temperature: -20 °C to 50 °C.</p>
<p>The pump controller commands the coolant pump speed over the control bus.</p>
<h2>Pressure sensor</h2>
<p>The pressure sensor measures 0 to 10 bar with an accuracy of 0.5 % and reports on a 4-20 mA loop.</p>
<h2>Operating modes</h2>
<p>The skid starts in Standby. On a start command it enters Priming; when the outlet pressure reaches 2 bar it
enters Running. If the pressure exceeds 6 bar, the controller stops the pump within 200 ms (Safe stop).</p>
{extra}</main>
<footer>Page last edited by the Systems team. Terms of use.</footer>
</body></html>
"""


THERMAL_TEXT = [
    ("Thermal ICD", None),
    ("Revision A · 2026-10-20 · Thermal team", "meta"),
    ("Heat loads", "h2"),
    ("The pump controller power is 52 W at full load; all of it is dissipated in the control cabinet.", None),
    ("The control cabinet internal temperature shall stay below 55 °C.", None),
    ("Heat exchanger", "h2"),
    ("The heat exchanger removes up to 6 kW at a coolant inlet temperature of 35 °C.", None),
]


def thermal_html() -> str:
    body = []
    for text, kind in THERMAL_TEXT:
        tag = "h1" if kind is None and text == "Thermal ICD" else ("h2" if kind == "h2" else "p")
        body.append(f"<{tag}>{text}</{tag}>")
    return "<!DOCTYPE html>\n<html><head><title>Thermal ICD</title></head><body>\n" + "\n".join(body) + \
        "\n</body></html>\n"


def thermal_pdf(path: Path) -> None:
    import fitz  # PyMuPDF, docmem's PDF reader
    doc = fitz.open()
    page = doc.new_page()
    y = 72
    for text, kind in THERMAL_TEXT:
        size = 20 if text == "Thermal ICD" else (14 if kind == "h2" else 10)
        page.insert_text((72, y), text, fontsize=size)
        y += size + 12
    doc.save(path, deflate=False, garbage=0, no_new_id=True)


ICD_ROWS = {
    "SKID-B0": [("PumpSpeedCmd", "Pump controller", "Coolant pump", "CAN", "500 kbps", "24 V", "2.5 A"),
                ("PressureFeedback", "Pressure sensor", "Pump controller", "Analog", "4-20 mA", "24 V", "0.02 A")],
    "SKID-B1": [("PumpSpeedCmd", "Pump controller", "Coolant pump", "CAN", "1 Mbps", "24 V", "3.2 A"),
                ("PressureFeedback", "Pressure sensor", "Pump controller", "Analog", "4-20 mA", "24 V", "0.02 A")],
    "Archive": [("PumpSpeedCmd", "Pump controller", "Coolant pump", "CAN", "250 kbps", "24 V", "2.5 A")],
}
ICD_HEAD = ("Signal", "From", "To", "Bus", "Rate", "Supply voltage", "Supply current")

BOM_HEAD = ["Item", "Part number", "Description", "Qty", "Mass", "Supplier", "Supplier part", "Material",
            "Finish", "Drawing", "Revision", "Lead time", "Unit cost", "Currency", "Make or buy", "Assembly",
            "Variant", "RoHS", "Status", "Notes"]
BOM_ROWS = [
    ["1", "CS-1001", "Pump controller, 24 V", "1", "1.8 kg", "Northfield Controls", "NFC-PC24-A", "Aluminium",
     "Anodised", "DWG-1001", "C", "8 weeks", "1450", "EUR", "Buy", "Control cabinet", "B0, B1", "Yes", "Released",
     "Mounted on the cabinet back plate; draws its supply from the 24 V rail through fuse F3 rated 4 A"],
    ["2", "CS-1002", "Coolant pump, 3.0 kW", "1", "38 kg", "Riverbend Pumps", "RB-30-CK", "Cast iron", "Painted",
     "DWG-1002", "B", "12 weeks", "2900", "EUR", "Buy", "Skid frame", "B0", "Yes", "Released",
     "Variant B1 uses CS-1003 instead"],
    ["3", "CS-1003", "Coolant pump, 4.0 kW", "1", "44 kg", "Riverbend Pumps", "RB-40-CK", "Cast iron", "Painted",
     "DWG-1003", "A", "12 weeks", "3400", "EUR", "Buy", "Skid frame", "B1", "Yes", "Released", ""],
    ["4", "CS-1004", "Pressure sensor, 0-10 bar", "2", "0.2 kg", "Gauge Works", "GW-PT10", "Stainless steel",
     "None", "DWG-1004", "A", "4 weeks", "210", "EUR", "Buy", "Pipework", "B0, B1", "Yes", "Released",
     "One at the pump outlet, one at the heat exchanger inlet"],
]

REQS = [("SKID-REQ-001", "Flow", "The skid shall deliver at least 120 L/min at 4 bar."),
        ("SKID-REQ-002", "Controller power", "The pump controller shall draw no more than 50 W."),
        ("SKID-REQ-003", "Over-pressure stop", "The pump shall stop within 200 ms when the pressure exceeds 6 bar.")]


def reqif(reqs) -> str:
    objs, hier = [], []
    for k, (rid, name, text) in enumerate(reqs, 1):
        objs.append(f"""<SPEC-OBJECT IDENTIFIER="SO-{k}"><VALUES>
<ATTRIBUTE-VALUE-STRING THE-VALUE="{rid}"><DEFINITION><ATTRIBUTE-DEFINITION-STRING-REF>AD-FID</ATTRIBUTE-DEFINITION-STRING-REF></DEFINITION></ATTRIBUTE-VALUE-STRING>
<ATTRIBUTE-VALUE-STRING THE-VALUE="{name}"><DEFINITION><ATTRIBUTE-DEFINITION-STRING-REF>AD-NAME</ATTRIBUTE-DEFINITION-STRING-REF></DEFINITION></ATTRIBUTE-VALUE-STRING>
<ATTRIBUTE-VALUE-XHTML><DEFINITION><ATTRIBUTE-DEFINITION-XHTML-REF>AD-TEXT</ATTRIBUTE-DEFINITION-XHTML-REF></DEFINITION>
<THE-VALUE><xhtml:div><xhtml:p>{text}</xhtml:p></xhtml:div></THE-VALUE></ATTRIBUTE-VALUE-XHTML>
</VALUES><TYPE><SPEC-OBJECT-TYPE-REF>OT-REQ</SPEC-OBJECT-TYPE-REF></TYPE></SPEC-OBJECT>""")
        hier.append(f'<SPEC-HIERARCHY IDENTIFIER="SH-{k}"><OBJECT><SPEC-OBJECT-REF>SO-{k}</SPEC-OBJECT-REF></OBJECT>'
                    '</SPEC-HIERARCHY>')
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<REQ-IF xmlns="http://www.omg.org/spec/ReqIF/20110401/reqif.xsd" xmlns:xhtml="http://www.w3.org/1999/xhtml">
<THE-HEADER><REQ-IF-HEADER IDENTIFIER="CS-HDR"><TITLE>{PROGRAM} requirements</TITLE></REQ-IF-HEADER></THE-HEADER>
<CORE-CONTENT><REQ-IF-CONTENT>
<DATATYPES>
<DATATYPE-DEFINITION-STRING IDENTIFIER="DT-STRING" LONG-NAME="String" MAX-LENGTH="255"/>
<DATATYPE-DEFINITION-XHTML IDENTIFIER="DT-XHTML" LONG-NAME="XHTML"/>
</DATATYPES>
<SPEC-TYPES>
<SPEC-OBJECT-TYPE IDENTIFIER="OT-REQ" LONG-NAME="System Requirement"><SPEC-ATTRIBUTES>
<ATTRIBUTE-DEFINITION-STRING IDENTIFIER="AD-FID" LONG-NAME="ReqIF.ForeignID"><TYPE><DATATYPE-DEFINITION-STRING-REF>DT-STRING</DATATYPE-DEFINITION-STRING-REF></TYPE></ATTRIBUTE-DEFINITION-STRING>
<ATTRIBUTE-DEFINITION-STRING IDENTIFIER="AD-NAME" LONG-NAME="ReqIF.Name"><TYPE><DATATYPE-DEFINITION-STRING-REF>DT-STRING</DATATYPE-DEFINITION-STRING-REF></TYPE></ATTRIBUTE-DEFINITION-STRING>
<ATTRIBUTE-DEFINITION-XHTML IDENTIFIER="AD-TEXT" LONG-NAME="ReqIF.Text"><TYPE><DATATYPE-DEFINITION-XHTML-REF>DT-XHTML</DATATYPE-DEFINITION-XHTML-REF></TYPE></ATTRIBUTE-DEFINITION-XHTML>
</SPEC-ATTRIBUTES></SPEC-OBJECT-TYPE>
<SPECIFICATION-TYPE IDENTIFIER="ST-DOC" LONG-NAME="Document"/>
</SPEC-TYPES>
<SPEC-OBJECTS>
{chr(10).join(objs)}
</SPEC-OBJECTS>
<SPECIFICATIONS><SPECIFICATION IDENTIFIER="SP-SYS" LONG-NAME="System Requirements">
<TYPE><SPECIFICATION-TYPE-REF>ST-DOC</SPECIFICATION-TYPE-REF></TYPE><CHILDREN>
{chr(10).join(hier)}
</CHILDREN></SPECIFICATION></SPECIFICATIONS>
</REQ-IF-CONTENT></CORE-CONTENT>
</REQ-IF>
"""


def workbook(path: Path, sheets: dict) -> None:
    from openpyxl import Workbook
    wb = Workbook()
    wb.remove(wb.active)
    for name, (head, rows) in sheets.items():
        ws = wb.create_sheet(name)
        ws.append(list(head))
        for r in rows:
            ws.append(list(r))
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)


FILES = {
    "spec": f"{ROOT}/Engineering/System Specification.html",
    "spec_archive": f"{ROOT}/Engineering/Archive/System Specification.html",
    "spec_draft": f"{ROOT}/Engineering/Drafts/System Specification.html",
    "icd_b0": f"{ROOT}/Interfaces/SKID-B0/ICD.xlsx",
    "icd_b1": f"{ROOT}/Interfaces/SKID-B1/ICD.xlsx",
    "icd_archive": f"{ROOT}/Interfaces/Archive/ICD.xlsx",
    "thermal_pdf": f"{ROOT}/Thermal/Thermal ICD.pdf",
    "thermal_html": f"{ROOT}/Thermal/Thermal ICD.html",
    "bom": f"{ROOT}/BOM/Skid BOM.xlsx",
    "reqs": f"{ROOT}/Requirements/Skid requirements.reqif",
    "log": f"{ROOT}/Test/pressure_log.csv",
}

TRUTH = {
    "program": PROGRAM,
    "current": {"spec": "spec", "icd_b0": "icd_b0", "icd_b1": "icd_b1"},
    "superseded": {"spec_archive": "spec", "icd_archive": "icd_b0"},
    "proposed": {"spec_draft": "spec"},
    "same_document": [["thermal_pdf", "thermal_html"]],
    "conflicts": [{"element": "pump controller", "attribute": "power",
                   "values": [{"file": "spec", "value": "45 W"}, {"file": "thermal_html", "value": "52 W"}]}],
    "variant_values": {"SKID-B0": {"motor power": "3.0 kW", "flow": "120 L/min", "mass": "210 kg",
                                   "bus rate": "500 kbps", "supply current": "2.5 A"},
                       "SKID-B1": {"motor power": "4.0 kW", "flow": "160 L/min", "mass": "245 kg",
                                   "bus rate": "1 Mbps", "supply current": "3.2 A"}},
    "requirements": [r[0] for r in REQS],
    "wide_row": {"file": "bom", "column": "Notes", "text": "fuse F3 rated 4 A"},
}


def write(out: Path) -> dict:
    corpus = out / "corpus"
    paths = {k: corpus / v for k, v in FILES.items()}
    for p in paths.values():
        p.parent.mkdir(parents=True, exist_ok=True)
    paths["spec"].write_text(spec_html("C", "2026-11-02", "Approved", "3.0 kW", "45 W"), encoding="utf-8")
    paths["spec_archive"].write_text(spec_html("B", "2026-06-14", "Superseded", "2.5 kW", "40 W"), encoding="utf-8")
    paths["spec_draft"].write_text(spec_html("D", "2026-12-01", "Draft", "3.0 kW", "48 W",
                                             "<p>Proposed: raise the controller power budget.</p>\n"), encoding="utf-8")
    for key, folder in (("icd_b0", "SKID-B0"), ("icd_b1", "SKID-B1"), ("icd_archive", "Archive")):
        workbook(paths[key], {"Signals": (ICD_HEAD, ICD_ROWS[folder])})
    paths["thermal_html"].write_text(thermal_html(), encoding="utf-8")
    thermal_pdf(paths["thermal_pdf"])
    workbook(paths["bom"], {"BOM": (BOM_HEAD, BOM_ROWS)})
    paths["reqs"].write_text(reqif(REQS), encoding="utf-8")
    paths["log"].write_text("time_s,pressure_bar,state\n0,0.0,Standby\n5,1.2,Priming\n12,2.1,Running\n"
                            "40,6.3,Safe stop\n", encoding="utf-8")
    truth = dict(TRUTH, files={k: str(p.relative_to(corpus)) for k, p in paths.items()})
    (out / "truth.json").write_text(json.dumps(truth, indent=1), encoding="utf-8")
    return truth


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("out", type=Path)
    a = ap.parse_args(argv)
    truth = write(a.out)
    print(f"{len(truth['files'])} files under {a.out / 'corpus'}; ground truth in {a.out / 'truth.json'}", file=sys.stderr)


if __name__ == "__main__":
    main()
