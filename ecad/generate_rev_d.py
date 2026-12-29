#!/usr/bin/env python3
"""Builds both Rev D boards from the connection list: schematic, checks, layout, fabrication files.

    python3 ecad/generate_rev_d.py                 both boards
    python3 ecad/generate_rev_d.py --only main     one board (main or dock)

Needs KiCad 10 and uv. Steps: revd/circuits.py -> schematic -> ERC -> netlist -> layout -> auto-route -> DRC
(with schematic parity) -> Gerbers, drill, note on the antenna line for the board maker, BOM, placement, STEP. Stops at the
first step that fails.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
KICAD_PYTHON = os.environ.get("KICAD_PYTHON", "/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/3.9/bin/python3")
REV, DATES = "D", {"main": "2026-12-29", "dock": "2026-12-28"}
BOARDS = {"main": ("voxcard_main", "VoxCard", "A1"), "dock": ("voxdock", "VoxDock", "A3")}


def cli(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    r = subprocess.run(["kicad-cli", *args], capture_output=True, text=True)
    if check and r.returncode != 0:
        noise = [l for l in (r.stdout + r.stderr).splitlines() if "ontconfig" not in l]
        raise SystemExit(f"kicad-cli {' '.join(args[:4])} failed:\n" + "\n".join(noise[-15:]))
    return r


def schematic(which: str) -> None:
    from revd import circuits, footprints, parts, rules, schematic as sch, symbols
    stem, nick, paper = BOARDS[which]
    d = HERE / stem
    (d / "exports").mkdir(parents=True, exist_ok=True)
    main = which == "main"
    lib = symbols.build()[0 if main else 1]
    symbols.write_lib(lib, d / f"{nick}.kicad_sym")
    footprints.write_pretty(d / f"{nick}.pretty", not main)
    for kind, tag, uri in (("sym", "sym_lib_table", f"{nick}.kicad_sym"), ("fp", "fp_lib_table", f"{nick}.pretty")):
        (d / f"{kind}-lib-table").write_text(f'({tag}\n  (version 7)\n  (lib (name "{nick}") (type "KiCad") (uri "${{KIPRJMOD}}/{uri}") (options "") (descr "Rev {REV} library"))\n)\n', encoding="utf-8")
    sch.write(circuits.main() if main else circuits.dock(), parts.MAIN if main else parts.DOCK, nick, lib, d / f"{stem}.kicad_sch", REV, DATES[which], paper)
    rules.write_project(d / f"{stem}.kicad_pro", which)
    report = d / "exports" / f"{stem}_erc.json"
    cli("sch", "erc", "--severity-all", "--format", "json", "-o", str(report), str(d / f"{stem}.kicad_sch"))
    r = json.loads(report.read_text(encoding="utf-8"))
    found = [v for s in r["sheets"] for v in s["violations"]]
    print(f"{stem}: electrical check, {len(found)} findings, {len(r['ignored_checks'])} checks switched off")
    if found or r["ignored_checks"]:
        raise SystemExit("\n".join(f"  {v['severity']}: {v['description']} {[i['description'] for i in v['items']][:3]}" for v in found[:20]))
    net = d / "exports" / f"{stem}.net"
    cli("sch", "export", "netlist", "--format", "kicadsexpr", "-o", str(net), str(d / f"{stem}.kicad_sch"))
    net.write_text(net.read_text(encoding="utf-8").replace(f"{d}/", ""), encoding="utf-8")      # KiCad writes the full path of this computer


def layout(which: str) -> None:
    """Runs inside KiCad's own Python."""
    from revd import board, layout_dock, layout_main
    stem, nick, _ = BOARDS[which]
    d = HERE / stem
    L = layout_main if which == "main" else layout_dock
    p = L.build(d / f"{stem}.kicad_pcb", d / f"{nick}.pretty", board.Netlist(d / "exports" / f"{stem}.net"))
    missing = {r for r, c in p.nl.comps.items() if c["footprint"]} - set(p.fps)
    if missing:
        raise SystemExit(f"{stem}: not placed: {sorted(missing)}")
    if which == "main":
        left = L.plane_vias(p)
        if left:
            raise SystemExit(f"{stem}: no room for a plane via at {left}")
    with tempfile.TemporaryDirectory() as work:
        print(f"{stem}: " + L.route(p, Path(work)).strip().splitlines()[-1])
    L.pour(p)
    print(f"{stem}: {L.stitch(p)} ground stitching vias")
    p.fill()
    p.save()


def check_layout(which: str) -> None:
    stem = BOARDS[which][0]
    d = HERE / stem
    report = d / "exports" / f"{stem}_drc.json"
    cli("pcb", "drc", "--refill-zones", "--save-board", "--schematic-parity", "--severity-all", "--format", "json", "-o", str(report), str(d / f"{stem}.kicad_pcb"))
    r = json.loads(report.read_text(encoding="utf-8"))
    n = {k: len(r[k]) for k in ("violations", "unconnected_items", "schematic_parity")}
    print(f"{stem}: design-rule check {n}, {len(r['ignored_checks'])} checks switched off")
    if any(n.values()) or r["ignored_checks"]:
        rows = [f"  {v['severity']}: {v['description']} {[i['description'][:60] for i in v['items']]}" for k in n for v in r[k]]
        raise SystemExit("\n".join(rows[:20]))


def fabrication(which: str, renders: bool = True) -> None:
    stem = BOARDS[which][0]
    d, x = HERE / stem, HERE / stem / "exports"
    pcb, sch = str(d / f"{stem}.kicad_pcb"), str(d / f"{stem}.kicad_sch")
    copper = "F.Cu,In1.Cu,In2.Cu,In3.Cu,In4.Cu,B.Cu" if which == "main" else "F.Cu,B.Cu"
    shutil.rmtree(x / "gerbers", ignore_errors=True)
    (x / "gerbers").mkdir()
    jobs = [
        ("pcb", "export", "gerbers", "--layers", f"{copper},F.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts", "--subtract-soldermask", "-o", str(x / "gerbers"), pcb),
        ("pcb", "export", "drill", "--format", "excellon", "--excellon-separate-th", "--excellon-units", "mm", "-o", str(x / "gerbers") + "/", pcb),
        ("pcb", "export", "pos", "--format", "csv", "--units", "mm", "--side", "both", "--exclude-dnp", "-o", str(x / "pos.csv"), pcb),
        ("pcb", "export", "step", "--subst-models", "--no-dnp", "--force", "-o", str(x / f"{stem}_pcb.step"), pcb),
        ("pcb", "render", "--side", "top", "--width", "1200", "--height", "1200", "--quality", "high", "--background", "opaque", "-o", str(x / f"{stem}_pcb_3d.png"), pcb),
        ("pcb", "render", "--side", "bottom", "--width", "1200", "--height", "1200", "--quality", "high", "--background", "opaque", "-o", str(x / f"{stem}_pcb_bottom_3d.png"), pcb),
        ("pcb", "export", "pdf", "--mode-single", "--black-and-white", "--sketch-pads-on-fab-layers", "--no-property-popups", "--scale", "3", "-l", "F.Fab,Edge.Cuts,F.Silkscreen", "-o", str(x / f"{stem}_assembly_drawing.pdf"), pcb),
        ("sch", "export", "pdf", "-o", str(x / f"{stem}_schematic.pdf"), sch),
        ("sch", "export", "svg", "--exclude-drawing-sheet", "-o", str(x), sch),
    ]
    # Three exports at a time; the 3D renders use every core on their own, so they run last, one by one, at low priority.
    def job(j: tuple) -> None:
        r = subprocess.run(["nice", "-n", "15", "kicad-cli", *j], capture_output=True, text=True)
        if r.returncode != 0:
            raise SystemExit(f"kicad-cli {' '.join(j[:3])} failed:\n{(r.stdout + r.stderr)[-800:]}")
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(job, [j for j in jobs if j[1] != "render"]))
    if renders:
        for j in jobs:
            if j[1] == "render":
                job(j)
    if which == "main":
        from revd import maker_note
        maker_note.write(Path(pcb), x / "gerbers")
    # Assembler's placement file and the bill of materials.
    rows = list(csv.DictReader((x / "pos.csv").open(encoding="utf-8")))
    (x / "pos.csv").unlink()
    with (d / f"{stem}_pnp.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        w.writerows([r["Ref"], f"{float(r['PosX']):.3f}mm", f"{float(r['PosY']):.3f}mm", "Top" if r["Side"] == "top" else "Bottom", f"{float(r['Rot']) % 360:.1f}"] for r in rows)
    from revd import circuits, parts
    db = parts.MAIN if which == "main" else parts.DOCK
    c = circuits.main() if which == "main" else circuits.dock()
    groups: dict = {}
    for it in c.items:
        p = db[it.part]
        if p.mpn and p.fitted:
            groups.setdefault(p.mpn, (p, []))[1].append(it.ref)
    with (d / f"{stem}_bom.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["RefDes", "Quantity", "Value", "MPN", "Manufacturer", "Package", "Description", "Mounted", "Also accepted"])
        for p, refs in groups.values():
            n = 4 if p.mpn.startswith("0908-1") else len(refs)
            w.writerow([" ".join(refs), n, p.value, p.mpn, p.maker, p.fp or "-", p.desc, "board" if p.on_board and not p.by_hand else "by hand", p.alt])
    print(f"{stem}: fabrication files written, {len(groups)} kinds of part, {len(rows)} placements")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", choices=list(BOARDS))
    ap.add_argument("--layout", choices=list(BOARDS), help=argparse.SUPPRESS)
    ap.add_argument("--no-fab", action="store_true", help="stop after the design-rule check")
    ap.add_argument("--no-renders", action="store_true", help="skip the 3D pictures, the slowest step")
    a = ap.parse_args()
    if a.layout:
        layout(a.layout)
        return
    for which in [a.only] if a.only else list(BOARDS):
        schematic(which)
        r = subprocess.run([KICAD_PYTHON, str(Path(__file__).resolve()), "--layout", which], capture_output=True, text=True)
        print("\n".join(l for l in r.stdout.splitlines() if l.startswith(BOARDS[which][0])))
        if r.returncode != 0:
            raise SystemExit((r.stdout + r.stderr)[-2000:])
        check_layout(which)
        if not a.no_fab:
            fabrication(which, not a.no_renders)


if __name__ == "__main__":
    main()
