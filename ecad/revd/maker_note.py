"""The note for the board maker: which line on the card is the antenna line, and what it has to come out as.

The maker adjusts the width of such a line until it has the wanted impedance, but only if the factory files say which one it is.
JLCPCB's order form (https://cart.jlcpcb.com/quote, "Impedance Control", read on 29 December 2026) asks for signal layer, reference
layer, kind of line, width and spacing, impedance and exact position, as a JPG or Excel file among the Gerber files. This writes
both. Width, gap and stack come from rules.py, the rest from the finished board.
"""
from __future__ import annotations

import subprocess
import tempfile
import zipfile
from pathlib import Path
from typing import Dict, List, Sequence, Tuple
from xml.sax.saxutils import escape

from . import rules, sexp
from .sexp import Q

NET, ENDS = "RF_50R", ("RF_ANT", "ANT_FEED")                 # the line, and the short pieces at its two ends, which have the same width
OHM, TOLERANCE = 50, 10                                      # wanted impedance, and how many percent it may be off
Point = Tuple[float, float]


def facts(board: list) -> Dict:
    """What the note says, taken from the board: the line's corners from end to end in Gerber coordinates, its width, and who else has it."""
    layer = lambda t: str(sexp.kid(t, "layer")[1])
    net = lambda t: str(sexp.kid(t, "net")[1])
    width = lambda t: float(sexp.kid(t, "width")[1])
    at = lambda t, end: (float(sexp.kid(t, end)[1]), -float(sexp.kid(t, end)[2]))         # the Gerber files count Y upwards
    tracks = list(sexp.kids(board, "segment"))
    line = [t for t in tracks if net(t) == NET]
    if {(layer(t), width(t)) for t in line} != {("F.Cu", rules.RF_W)}:
        raise SystemExit(f"{NET} is not one line of {rules.RF_W} mm on the top layer")
    others = {net(t) for t in tracks if layer(t) == "F.Cu" and width(t) == rules.RF_W} - {NET, *ENDS}
    if others:
        raise SystemExit(f"{sorted(others)} have the antenna line's width, so the board maker could trim the wrong track")
    left = [(at(t, "start"), at(t, "end")) for t in line]
    ends = [p for p in {q for t in left for q in t} if sum(p in t for t in left) == 1]
    way = [min(ends)]
    while left:
        t = next(t for t in left if way[-1] in t)            # pieces must join corner to corner
        left.remove(t)
        way.append(t[1] if t[0] == way[-1] else t[0])
    return {"way": way, "width": rules.RF_W, "gap": rules.RF_GAP, "stack": rules.STACK, "thickness": float(sexp.kid(sexp.kid(board, "general"), "thickness")[1])}


def table(f: Dict) -> List[Tuple[str, object]]:
    return [("Signal layer", "L1, top (F_Cu)"), ("Reference layer", "L2, ground (In1_Cu)"), ("Impedance type", "Coplanar, single-ended"),
            ("Trace width, mm", f["width"]), ("Gap to ground beside it, mm", f["gap"]), ("Impedance, ohm", OHM), ("Tolerance", f"+/-{TOLERANCE} %"),
            ("Position, mm", "  >  ".join(f"X {x:.3f} Y {y:.3f}" for x, y in f["way"])), ("Net name", NET),
            ("Layer stack", f["stack"]), ("Finished thickness, mm", f["thickness"])]


# ---- The spreadsheet: an .xlsx is a zip of small XML files --------------------------------------
_SPREADSHEET = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_LINKS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_PACKAGE = "http://schemas.openxmlformats.org/package/2006"
_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml"


def spreadsheet(rows: Sequence[Sequence[object]], widths: Sequence[int], bold: Sequence[int], path: Path) -> None:
    """One sheet. rows: text or numbers; bold: rows, counted from 0, in bold print."""
    def cell(r: int, c: int, v: object) -> str:
        where = f'r="{chr(65 + c)}{r + 1}" s="{1 if r in bold else 0}"'
        return f'<c {where}><v>{v}</v></c>' if isinstance(v, (int, float)) else f'<c {where} t="inlineStr"><is><t xml:space="preserve">{escape(str(v))}</t></is></c>'
    body = "".join(f'<row r="{r + 1}">' + "".join(cell(r, c, v) for c, v in enumerate(row) if v != "") + "</row>" for r, row in enumerate(rows))
    cols = "".join(f'<col min="{i + 1}" max="{i + 1}" width="{w}" customWidth="1"/>' for i, w in enumerate(widths))
    parts = {
        "[Content_Types].xml": f'<Types xmlns="{_PACKAGE}/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
                               f'<Override PartName="/xl/workbook.xml" ContentType="{_MIME}.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="{_MIME}.worksheet+xml"/><Override PartName="/xl/styles.xml" ContentType="{_MIME}.styles+xml"/></Types>',
        "_rels/.rels": f'<Relationships xmlns="{_PACKAGE}/relationships"><Relationship Id="rId1" Type="{_LINKS}/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        "xl/workbook.xml": f'<workbook xmlns="{_SPREADSHEET}" xmlns:r="{_LINKS}"><sheets><sheet name="Impedance" sheetId="1" r:id="rId1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": f'<Relationships xmlns="{_PACKAGE}/relationships"><Relationship Id="rId1" Type="{_LINKS}/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Type="{_LINKS}/styles" Target="styles.xml"/></Relationships>',
        "xl/styles.xml": f'<styleSheet xmlns="{_SPREADSHEET}"><fonts count="2"><font><sz val="11"/><name val="Arial"/></font><font><b/><sz val="11"/><name val="Arial"/></font></fonts><fills count="2"><fill><patternFill patternType="none"/></fill>'
                         '<fill><patternFill patternType="gray125"/></fill></fills><borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
                         '<cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1"><alignment horizontal="left" vertical="top" wrapText="1"/></xf>'
                         '<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1" applyAlignment="1"><alignment horizontal="left" vertical="top" wrapText="1"/></xf></cellXfs></styleSheet>',
        "xl/worksheets/sheet1.xml": f'<worksheet xmlns="{_SPREADSHEET}"><cols>{cols}</cols><sheetData>{body}</sheetData></worksheet>'}
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in parts.items():                     # a fixed date, so that the same board always gives the same file
            z.writestr(zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0)), '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n' + text, zipfile.ZIP_DEFLATED)


# ---- The picture: KiCad draws a copy of the board on which only this line is bare gold ----------
def picture(board: list, f: Dict, rows: Sequence[Tuple[str, object]], project: Path, path: Path) -> None:
    """Changes `board`, so hand it a copy."""
    on_silk = lambda x: isinstance(x, list) and sexp.kid(x, "layer") is not None and str(sexp.kid(x, "layer")[1]) == "F.SilkS"
    for part in sexp.kids(board, "footprint"):
        part[:] = [x for x in part if not (isinstance(x, list) and str(x[0]) == "model") and not on_silk(x)]
        for pad in sexp.kids(part, "pad"):
            layers = sexp.kid(pad, "layers")
            layers[:] = [x for x in layers if str(x) not in ("F.Mask", "*.Mask")]
    board[:] = [x for x in board if not on_silk(x)]
    num = lambda *v: [f"{x:.4f}" for x in v]

    def line(a: Point, b: Point, layer: str, width: float) -> None:
        board.append(["gr_line", ["start", *num(*a)], ["end", *num(*b)], ["stroke", ["width", str(width)], ["type", "solid"]], ["layer", Q(layer)]])

    def text(words: str, x: float, y: float, size: float) -> None:
        board.append(["gr_text", Q(words), ["at", *num(x, y)], ["layer", Q("F.SilkS")], ["effects", ["font", ["size", *num(size, size)], ["thickness", *num(0.15 * size)]], ["justify", "left", "bottom"]]])

    def frame(x0: float, y0: float, x1: float, y1: float, layer: str, width: float) -> None:
        for a, b in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
            line(a, b, layer, width)
    way = [(x, -y) for x, y in f["way"]]
    for a, b in zip(way, way[1:]):
        line(a, b, "F.Mask", f["width"])
    xs, ys = [x for x, _ in way], [y for _, y in way]
    x1, y1 = max(xs) + 0.6, max(ys) + 0.6
    frame(min(xs) - 0.6, min(ys) - 0.3, x1, y1, "F.SilkS", 0.15)
    line((x1, y1 - 1.0), (x1 + 0.7, y1 - 1.0), "F.SilkS", 0.15)
    text(f"{OHM} ohm", x1 + 0.9, y1 - 0.45, 1.1)
    corners = [float(v) for g in board if isinstance(g, list) and str(g[0]) in ("gr_line", "gr_arc") and str(sexp.kid(g, "layer")[1]) == "Edge.Cuts" for end in ("start", "end") for v in sexp.kid(g, end)[1:2]]
    x = max(corners) + 4.0                                   # a second plate beside the board carries the words
    frame(x, 0.0, x + 62.0, 48.0, "Edge.Cuts", 0.05)
    text("IMPEDANCE CONTROL", x + 2.5, 4.6, 2.0)
    text("The line shown in gold, inside the white frame", x + 2.5, 7.8, 1.3)
    for i, (name, value) in enumerate(rows):
        words = str(value).split("  >  ")                    # one corner per line
        y = 11.6 + 2.2 * i + (2.2 * (len(f["way"]) - 1) if i > [n for n, _ in rows].index("Position, mm") else 0.0)
        text(name, x + 2.5, y, 1.2)
        for j, w in enumerate(words):
            text(w, x + 32.5, y + 2.2 * j, 1.2)
    text("If the finished layer stack needs another width,\nplease adjust the width of this line.", x + 2.5, 46.4, 1.2)
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "note.kicad_pcb"
        copy.write_text(sexp.dump(board) + "\n", encoding="utf-8")
        copy.with_suffix(".kicad_pro").write_text(project.read_text(encoding="utf-8"), encoding="utf-8")
        r = subprocess.run(["kicad-cli", "pcb", "render", "--side", "top", "--background", "opaque", "--quality", "basic", "--width", "2400", "--height", "1200", "--zoom", "1.95", "-o", str(path), str(copy)], capture_output=True, text=True)
        if r.returncode != 0 or not path.is_file():
            raise SystemExit("the picture for the board maker failed:\n" + (r.stdout + r.stderr)[-800:])


def write(pcb: Path, folder: Path) -> Path:
    """Writes the picture and the spreadsheet into `folder`, beside the Gerber files."""
    stem = pcb.stem
    board = sexp.parse(pcb.read_text(encoding="utf-8"))
    f = facts(board)
    rows = table(f)
    sheet, photo = folder / f"{stem}_impedance.xlsx", folder / f"{stem}_impedance.jpg"
    spreadsheet([["Impedance control: one line on this board"], [], *rows, [],
                 ["What to do", f"Please keep this line at {OHM} ohm +/-{TOLERANCE} %. If your finished layer stack needs another width, adjust the width of this line."],
                 ["How to find it", f"Picture: {photo.name}. In the Gerber file the line has the net name {NET}. On the top layer only this line and the short pieces at its two ends ({ENDS[0]}, {ENDS[1]}) are {f['width']} mm wide."],
                 ["All other tracks", "No impedance control."]], (38, 90), (0,), sheet)
    picture(board, f, rows, pcb.with_suffix(".kicad_pro"), photo)
    return sheet
