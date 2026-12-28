#!/usr/bin/env python3
"""Builds the adapter board of the phone-call trial: schematic, checks, layout, factory files.

    python3 trial/board/generate.py

Needs KiCad 10 and uv. The steps are those of ecad/generate_rev_d.py, and so are the tools (ecad/revd): connection list ->
schematic -> electrical check -> netlist -> layout -> auto-route -> design-rule check against the schematic -> Gerbers,
drill files, parts list, placement list. It stops at the first step that finds something. Nothing in ecad/ is changed.

The sensor and the microphone are the card's own, with the card's land patterns, so the trial also tries those out.
"""
from __future__ import annotations

import csv
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Dict, List, Optional

sys.dont_write_bytecode = True                              # leaves no trace in ecad/
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "ecad"))
KICAD_PYTHON = os.environ.get("KICAD_PYTHON", "/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/3.9/bin/python3")
STEM, NICK, TITLE, REV, DATE = "voxtrial", "VoxTrial", "VoxCard call-sensor trial", "1", "2026-12-28"
GND = "GND"

# ---- board, in mm ---------------------------------------------------------------------------------------------------
SIZE = 58.0                                                 # square, so that it can stand on an edge
THICK = 1.6
MIDDLE = SIZE / 2
RING_IN, RING_OUT = 45.0, 56.0                              # adhesive steel rings sold for MagSafe: 45 to 46 and 55 to 56 mm
SENSOR = (MIDDLE, 3.9)                                      # over the ring's steel, where the board cannot bend, with 2.5 mm of free edge for the assembly machine
HEADER = (MIDDLE, 41.5)                                     # far enough in for the plugs to lie on the board and be taped to it

SHOP = {                                                    # order codes as of 28 December 2026
    "SDV01-003": "Digi-Key 4090-SDV01-003CT-ND", "SPK0641HT4H-1": "Digi-Key 6017-SPK0641HT4H-1CT-ND", "SN74LVC1G66DBVR": "Digi-Key 296-13253-1-ND", "M20-8900505": "Digi-Key 952-3266-ND",
    "CL10A106KP8NNNC": "LCSC C19702", "GRM155R71C104KA88D": "Digi-Key 490-3261-1-ND", "RC0402FR-0747RL": "Digi-Key 311-47.0LRCT-ND", "RC0402FR-07100RL": "Digi-Key 311-100LRCT-ND",
    "RC0402FR-07100KL": "Digi-Key 311-100KLRCT-ND"}


def part_list() -> Dict[str, "parts.Part"]:
    from revd import parts
    P, card = parts.Part, parts.MAIN
    res = lambda value, mpn, desc: card["R100K"]._replace(value=value, mpn=mpn, desc=desc)
    return {
        "SENSOR": card["SDV01"], "MIC": card["SPK0641HT4H"], "C100N": card["C100N"], "R100K": card["R100K"], "FID": card["FID"],
        "C10U": card["C10U"]._replace(mpn="CL10A106KP8NNNC", maker="Samsung Electro-Mechanics", h=0.9, url="https://lcsc.com/product-detail/C19702.html", alt=""),      # the card's was sold out
        "R47": res("47R", "RC0402FR-0747RL", "47 ohm 1 %"), "R100": res("100R", "RC0402FR-07100RL", "100 ohm 1 %"),
        "SWITCH": P("SWITCH", "SOT-23-5", "SN74LVC1G66", "SN74LVC1G66DBVR", "Texas Instruments", "Analog switch, SOT-23-5", 1.45, "https://www.ti.com/lit/ds/symlink/sn74lvc1g66.pdf"),
        "HEADER": P("HEADER", "Harwin_M20-89005xx_1x05_P2.54mm_Horizontal", "M20-8900505", "M20-8900505", "Harwin", "Pin header lying flat, 5 pins, 2.54 mm, surface mount", 3.0,
                    "https://cdn.harwin.com/pdfs/M20-890.pdf"),
        "FLAG": P("PWR_FLAG", "", "PWR_FLAG", "", "", "", 0.0, on_board=False),
    }


def symbol_list() -> Dict[str, list]:
    from revd import symbols
    card = symbols.build()[0]
    header = symbols.ic("KIT_HEADER", "J", [], [("5", "A0 POWER", "power_out"), ("4", "A1 MIC", "output"), ("3", "A2 DATA", "input"), ("2", "A3 CLOCK", "output"), ("1", "GND", "power_out")], 20.32,
                        f"{NICK}:Harwin_M20-89005xx_1x05_P2.54mm_Horizontal", "https://cdn.harwin.com/pdfs/M20-890.pdf", "To the pins of the same name on a Nordic nRF5340 development kit")
    switch = symbols.ic("SN74LVC1G66DBVR", "U", [("1", "A", "passive"), ("2", "B", "passive"), symbols.GAP, ("4", "C", "input")], [("5", "VCC", "power_in"), symbols.GAP, symbols.GAP, ("3", "GND", "power_in")], 17.78,
                        f"{NICK}:SOT-23-5", "https://www.ti.com/lit/ds/symlink/sn74lvc1g66.pdf", "Analog switch, closed while C is high")
    return {**{k: card[k] for k in ("C", "R", "GND", "PWR_FLAG", "MIC", "VIB", "FID")}, "HEADER": header, "SWITCH": switch}


def circuit() -> "circuits.Circuit":
    from revd.circuits import Circuit, Item
    it: List[Item] = []

    def add(ref: str, part: str, x: float, y: float, nets: Dict[str, Optional[str]], note: str = "") -> None:
        it.append(Item(ref, part, x, y, nets, note))

    def two(ref: str, part: str, x: float, y: float, a: str, b: str = GND, note: str = "") -> None:
        add(ref, part, x, y, {"1": a, "2": b}, note)

    add("J1", "HEADER", 14, 22, {"5": "KIT_POWER", "4": "MIC_ON", "3": "KIT_DATA", "2": "KIT_CLK", "1": GND})
    two("R1", "R47", 32, 22, "KIT_POWER", "VDD", "with C1: keeps the kit's supply noise out")
    two("C1", "C10U", 40, 22, "VDD")
    add("#FLG01", "FLAG", 47, 20, {"1": "VDD"})
    two("R4", "R100K", 32, 36, "MIC_ON", note="without the wire the microphone stays off the data wire, which the judging script notices")
    two("R3", "R100", 40, 36, "KIT_DATA", "PDM_DATA")
    two("R2", "R100", 48, 36, "KIT_CLK", "PDM_CLK", "against ringing on the wire")
    two("R5", "R100K", 56, 36, "PDM_CLK", note="keeps the clock low until the program starts, as on the card")
    add("U1", "SENSOR", 73, 20, {"1": "VDD", "2": "PDM_CLK", "3": "PDM_DATA", "4": GND, "5": "VDD", "6": GND}, "right channel. Seal the hole in the lid after soldering")
    two("C2", "C100N", 92, 20, "VDD")
    add("MK1", "MIC", 73, 38, {"4": "VDD", "3": GND, "2": "PDM_CLK", "1": "MIC_DATA", "5": GND, "6": GND, "7": GND, "8": GND}, "left channel")
    two("C3", "C100N", 92, 38, "VDD")
    add("U2", "SWITCH", 73, 56, {"1": "MIC_DATA", "2": "PDM_DATA", "3": GND, "4": "MIC_ON", "5": "VDD"}, "takes the microphone off the data wire, so that the program can watch the sensor alone")
    two("C4", "C100N", 92, 56, "VDD")
    for i in range(3):
        add(f"FID{i + 1}", "FID", 12 + 6 * i, 60, {})
    frames = [(4, 8, 26, 44, "To the nRF5340 kit"), (28, 8, 60, 44, "Supply and wires"), (62, 8, 98, 26, "Vibration sensor, right channel"),
              (62, 26, 98, 44, "Microphone, left channel"), (62, 44, 98, 64, "Switch for the microphone"), (4, 48, 26, 64, "Marks for the assembly machine")]
    return Circuit(TITLE, it, [], frames, [
        (29, 50, "The kit feeds both parts from its pin A0, so that\\nthe program can switch them on with the clock still low."),
        (29, 56, "The sensor and the microphone share one data wire,\\nas on the card in a phone call.")])


# ---- schematic ------------------------------------------------------------------------------------------------------
def cli(*args: str) -> None:
    r = subprocess.run(["kicad-cli", *args], capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"kicad-cli {' '.join(args[:3])} failed:\n{(r.stdout + r.stderr)[-1500:]}")


def schematic() -> None:
    from revd import footprints, rules, schematic as sch, symbols
    (HERE / "exports").mkdir(parents=True, exist_ok=True)
    lib, plist = symbol_list(), part_list()
    symbols.write_lib(lib, HERE / f"{NICK}.kicad_sym")
    pretty = HERE / f"{NICK}.pretty"
    shutil.rmtree(pretty, ignore_errors=True)
    pretty.mkdir()
    own = footprints.custom_main()
    stock = {"SOT-23-5": "Package_TO_SOT_SMD", "Harwin_M20-89005xx_1x05_P2.54mm_Horizontal": "Connector_Harwin", **footprints.STOCK_MAIN}
    for name in sorted({p.fp for p in plist.values() if p.fp}):
        text = own.get(name) or footprints._one_name((symbols.KICAD_SHARE / "footprints" / f"{stock[name]}.pretty" / f"{name}.kicad_mod").read_text(encoding="utf-8"))
        (pretty / f"{name}.kicad_mod").write_text(text, encoding="utf-8")
    for kind, tag, uri in (("sym", "sym_lib_table", f"{NICK}.kicad_sym"), ("fp", "fp_lib_table", f"{NICK}.pretty")):
        (HERE / f"{kind}-lib-table").write_text(f'({tag}\n  (version 7)\n  (lib (name "{NICK}") (type "KiCad") (uri "${{KIPRJMOD}}/{uri}") (options "") (descr "Phone-call trial library"))\n)\n', encoding="utf-8")
    sch.write(circuit(), plist, NICK, lib, HERE / f"{STEM}.kicad_sch", REV, DATE, "A4")
    rules.write_project(HERE / f"{STEM}.kicad_pro", "dock")                   # the dock's rules: two layers, any cheap maker
    report = HERE / "exports" / f"{STEM}_erc.json"
    cli("sch", "erc", "--severity-all", "--format", "json", "-o", str(report), str(HERE / f"{STEM}.kicad_sch"))
    r = json.loads(report.read_text(encoding="utf-8"))
    found = [v for s in r["sheets"] for v in s["violations"]]
    print(f"electrical check: {len(found)} findings, {len(r['ignored_checks'])} checks switched off")
    if found or r["ignored_checks"]:
        raise SystemExit("\n".join(f"  {v['severity']}: {v['description']} {[i['description'] for i in v['items']][:3]}" for v in found[:20]))
    net = HERE / "exports" / f"{STEM}.net"
    cli("sch", "export", "netlist", "--format", "kicadsexpr", "-o", str(net), str(HERE / f"{STEM}.kicad_sch"))
    net.write_text(net.read_text(encoding="utf-8").replace(f"{HERE}/", ""), encoding="utf-8")   # KiCad writes the full path of this computer


# ---- layout, inside KiCad's own Python --------------------------------------------------------------------------------
def printed(p, kind: str, first: tuple, second: tuple, layer: int) -> None:
    """A thin printed line. CIRCLE: its middle and a point on it. RECT: two opposite corners."""
    import pcbnew
    from revd.board import mm, vec
    s = pcbnew.PCB_SHAPE(p.b)
    s.SetShape(getattr(pcbnew, f"SHAPE_T_{kind}"))
    s.SetStart(vec(*first))                                 # for a circle, this is its middle
    s.SetEnd(vec(*second))
    s.SetWidth(mm(0.15))
    s.SetLayer(layer)
    p.b.Add(s)


def layout() -> None:
    import pcbnew
    from revd import board
    from revd.board import B, F
    p = board.Pcb(HERE / f"{STEM}.kicad_pcb", HERE / f"{NICK}.pretty", NICK, board.Netlist(HERE / "exports" / f"{STEM}.net"),
                  [(0, 0, 4.0), (SIZE, 0, 4.0), (SIZE, SIZE, 4.0), (0, SIZE, 4.0)], False, THICK)
    hx, hy = HEADER
    pad_y = hy - 5.525
    p.put("U1", *SENSOR)
    p.put("C2", 33.4, SENSOR[1] + 0.9)
    p.put("MK1", 38.0, 11.0)
    p.put("C3", 42.0, 12.8)
    p.put("U2", 32.0, 13.5, 180)
    p.put("C4", 28.4, 14.45, 180)
    p.put("J1", hx, hy, 270)                                                   # pins point away from the sensor
    p.put("R1", hx - 5.08, pad_y - 5.0, 90)
    p.put("C1", hx - 5.08, pad_y - 9.0, 0)
    p.put("R4", hx - 2.54, pad_y - 5.0, 90)
    p.put("R3", hx, pad_y - 5.0, 90)
    p.put("R2", hx + 2.54, pad_y - 5.0, 90)
    p.put("R5", hx + 5.08, pad_y - 5.0, 90)
    for i, (x, y) in enumerate(((5.0, 5.0), (SIZE - 5.0, 5.0), (5.0, SIZE - 5.0))):
        p.put(f"FID{i + 1}", x, y)
    missing = {r for r, c in p.nl.comps.items() if c["footprint"]} - set(p.fps)
    if missing:
        raise SystemExit(f"not placed: {sorted(missing)}")
    # The microphone's ground pads form a ring that is open only at its corners, where the signals leave. So each ground pad
    # gets a via of its own, and the thin track of the supply is drawn here.
    mx, my = p.fps["MK1"].GetPosition().x / 1e6, p.fps["MK1"].GetPosition().y / 1e6
    for dx, dy, reach in ((-1.2125, 0, 1.1), (1.2125, 0, 1.1), (0, -1.7125, 1.0), (0, 1.7125, 1.0)):
        r = math.hypot(dx, dy)
        end = (mx + dx * (1 + reach / r), my + dy * (1 + reach / r))
        p.track(GND, [(mx + dx, my + dy), end], 0.25)
        p.via(GND, *end, 0.60, 0.30)
    p.track(GND, [p.pad("MK1", "3"), (mx + 0.425, my - 1.7125)], 0.20)
    p.track("VDD", [p.pad("MK1", "4"), (mx + 0.60, my + 1.10), (mx + 1.30, my + 1.80), p.pad("C3", "1")], 0.20)

    for i, name in enumerate(("A0", "A1", "A2", "A3", "GND")):
        p.silk(name, hx - 5.08 + 2.54 * i + (0.6 if name == GND else 0), pad_y - 2.35, 1.0)
    p.silk("to the nRF5340 kit", hx - 14.8, pad_y, 1.0)
    p.silk("tape the plugs down here", hx, hy + 12.6, 1.0)
    p.silk("VIBRATION SENSOR", 16.2, 3.2, 1.0)
    p.silk("seal the hole in its lid", 16.2, 4.9, 1.0)
    p.silk("after soldering", 16.2, 6.6, 1.0)
    p.silk("< hole", SENSOR[0] + 5.6, SENSOR[1] - 1.2, 1.0)
    p.silk("MICROPHONE", 38.0, 7.4, 1.0)
    p.silk(TITLE, MIDDLE, 20.0, 1.6)
    p.silk(f"version {REV}   {DATE}   not tested", MIDDLE, 22.6, 1.0)
    p.silk("board number", 47.0, 29.0, 1.0)
    printed(p, "RECT", (43.5, 30.4), (50.5, 36.4), pcbnew.F_SilkS)
    p.silk("edge 1", 44.0, 1.4, 1.0)
    p.silk("edge 2", 1.4, MIDDLE, 1.0, rot=90)
    printed(p, "CIRCLE", (MIDDLE, MIDDLE), (MIDDLE + RING_OUT / 2 + 0.4, MIDDLE), pcbnew.B_SilkS)
    for i, line in enumerate(("Steel ring in this circle,", "on the lower of the two boards.", "Phone on this side.")):
        p.silk(line, MIDDLE, 26.0 + 3.0 * i, 1.5, bottom=True)

    # No via in or near a solder pad: on a cheap board the hole stays open and swallows the solder.
    pads = [q.GetBoundingBox() for fp in p.fps.values() for q in fp.Pads()]
    keep = [("pad", (F, B), (b.GetLeft() / 1e6 - 0.4, b.GetTop() / 1e6 - 0.4, b.GetRight() / 1e6 + 0.4, b.GetBottom() / 1e6 + 0.4), False, True) for b in pads]
    keep.append(("the microphone's supply track", (F, B), (mx, my + 0.6, p.pad("C3", "1")[0], my + 2.3), False, True))
    prob = board.routing_problem(p, [{"name": "signal", "width": 0.20}, {"name": "power", "width": 0.40}], {"VDD": 1, "KIT_POWER": 1}, {GND}, keep, clearance=0.155, via=0.60, drill=0.30, edge=0.30,
                                 hole_gap=0.25, npth_gap=0.25, size=(SIZE, SIZE), via_cost=3.0)
    with tempfile.TemporaryDirectory() as work:
        print("auto-router: " + board.autoroute(p, prob, Path(work)).strip().splitlines()[-1])
    m = 0.4
    for ly, nm in ((F, "top"), (B, "bottom")):
        p.zone(GND, (ly,), [(m, m), (SIZE - m, m), (SIZE - m, SIZE - m), (m, SIZE - m)], 0, 0.2, min_w=0.2, solid=False, name=f"Ground fill {nm}")
    print(f"{stitch(p)} ground vias")
    p.fill()
    p.save()


def stitch(p, step: float = 5.0) -> int:
    """Ties the two ground areas together, first beside every part's ground pad and then everywhere."""
    items, n = p._items(), 0
    marks = [(f.GetPosition().x / 1e6, f.GetPosition().y / 1e6) for r, f in p.fps.items() if r.startswith("FID")]
    fits = lambda x, y, gap: (p.inside(x, y, 0.8) and all((x - a) ** 2 + (y - b) ** 2 > 2.2 ** 2 for a, b in marks)
                              and p.via_fits(GND, x, y, d=0.6, h=0.3, gap=gap, hole_gap=0.5, same_net_pads_ok=False, items=items))
    spots = []
    for ref, fp in p.fps.items():
        for pad in fp.Pads():
            if pad.GetNetname() == GND:
                c = pad.GetPosition()
                x, y = c.x / 1e6, c.y / 1e6
                spots.append(sorted(((x + 0.05 * i, y + 0.05 * j) for i in range(-34, 35, 2) for j in range(-34, 35, 2)), key=lambda q: (q[0] - x) ** 2 + (q[1] - y) ** 2))
    for ring in spots:
        for x, y in ring:
            if fits(x, y, 0.2):
                items.append(p.via(GND, x, y, 0.6, 0.3, locked=False))
                n += 1
                break
    k = int((SIZE - 4) / step)
    for i in range(k + 1):
        for j in range(k + 1):
            x, y = 2 + (SIZE - 4) * i / k, 2 + (SIZE - 4) * j / k
            if fits(x, y, 0.25):
                items.append(p.via(GND, x, y, 0.6, 0.3, locked=False))
                n += 1
    return n


def check_layout() -> None:
    report = HERE / "exports" / f"{STEM}_drc.json"
    cli("pcb", "drc", "--refill-zones", "--save-board", "--schematic-parity", "--severity-all", "--format", "json", "-o", str(report), str(HERE / f"{STEM}.kicad_pcb"))
    r = json.loads(report.read_text(encoding="utf-8"))
    n = {k: len(r[k]) for k in ("violations", "unconnected_items", "schematic_parity")}
    print(f"design-rule check: {n}, {len(r['ignored_checks'])} checks switched off")
    if any(n.values()) or r["ignored_checks"]:
        raise SystemExit("\n".join([f"  {v['severity']}: {v['description']} {[i['description'][:70] for i in v['items']]}" for k in n for v in r[k]][:20]))


# ---- factory files --------------------------------------------------------------------------------------------------
def factory_files() -> None:
    x = HERE / "exports"
    pcb, sch = str(HERE / f"{STEM}.kicad_pcb"), str(HERE / f"{STEM}.kicad_sch")
    shutil.rmtree(x / "gerbers", ignore_errors=True)
    (x / "gerbers").mkdir()
    jobs = [("pcb", "export", "gerbers", "--layers", "F.Cu,B.Cu,F.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts", "--subtract-soldermask", "-o", str(x / "gerbers"), pcb),
            ("pcb", "export", "drill", "--format", "excellon", "--excellon-separate-th", "--excellon-units", "mm", "-o", str(x / "gerbers") + "/", pcb),
            ("pcb", "export", "pos", "--format", "csv", "--units", "mm", "--side", "both", "--exclude-dnp", "-o", str(x / "pos.csv"), pcb),
            ("pcb", "export", "step", "--subst-models", "--no-dnp", "--force", "-o", str(x / f"{STEM}_pcb.step"), pcb),
            ("pcb", "export", "pdf", "--mode-single", "--black-and-white", "--sketch-pads-on-fab-layers", "--no-property-popups", "--scale", "3", "-l", "F.Fab,Edge.Cuts,F.Silkscreen", "-o", str(x / f"{STEM}_assembly_drawing.pdf"), pcb),
            ("sch", "export", "pdf", "-o", str(x / f"{STEM}_schematic.pdf"), sch)]
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(lambda j: cli(*j), jobs))
    for side in ("top", "bottom"):                                              # each picture uses every core, so one after the other
        cli("pcb", "render", "--side", side, "--width", "1200", "--height", "1200", "--quality", "high", "--background", "opaque", "-o", str(x / f"{STEM}_{side}.png"), pcb)
    with zipfile.ZipFile(HERE / f"{STEM}_gerbers.zip", "w", zipfile.ZIP_DEFLATED) as z:       # what a board maker's upload page wants
        for f in sorted((x / "gerbers").iterdir()):
            z.writestr(zipfile.ZipInfo(f.name, (2026, 12, 28, 0, 0, 0)), f.read_bytes(), zipfile.ZIP_DEFLATED)
    rows = list(csv.DictReader((x / "pos.csv").open(encoding="utf-8")))
    (x / "pos.csv").unlink()
    with (HERE / f"{STEM}_pnp.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        w.writerows([r["Ref"], f"{float(r['PosX']):.3f}mm", f"{float(r['PosY']):.3f}mm", "Top" if r["Side"] == "top" else "Bottom", f"{float(r['Rot']) % 360:.1f}"] for r in rows)
    plist, groups = part_list(), {}
    for item in circuit().items:
        part = plist[item.part]
        if part.mpn:
            groups.setdefault(part.mpn, (part, []))[1].append(item.ref)
    with (HERE / f"{STEM}_bom.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Comment", "Designator", "Footprint", "Quantity", "MPN", "Manufacturer", "Order code", "Description"])     # the first three are what upload pages look for
        w.writerows([part.mpn, ",".join(sorted(refs)), part.fp, len(refs), part.mpn, part.maker, SHOP[part.mpn], part.desc] for part, refs in groups.values())
    print(f"factory files written: {len(groups)} kinds of part, {len(rows)} placements")


def main() -> None:
    if sys.argv[1:] == ["--layout"]:
        layout()
        return
    if sys.argv[1:]:
        raise SystemExit(__doc__)
    schematic()
    with tempfile.TemporaryDirectory() as cache:
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "NUMBA_CACHE_DIR": cache}
        r = subprocess.run([KICAD_PYTHON, str(Path(__file__).resolve()), "--layout"], capture_output=True, text=True, env=env)
    print("\n".join(l for l in r.stdout.splitlines() if l.startswith("auto-router") or l.endswith("ground vias")))
    if r.returncode != 0:
        raise SystemExit((r.stdout + r.stderr)[-2500:])
    check_layout()
    factory_files()


if __name__ == "__main__":
    main()
