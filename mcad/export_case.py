#!/usr/bin/env python3
# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["build123d==0.15.0", "scipy", "vtk"]
# ///
"""Writes the case files: STEP assemblies, printable STLs, the shopping list, and pictures of the card and the dock.

    uv run mcad/export_case.py
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
OUT = HERE / "exports"

import vtk  # noqa: E402
from build123d import Align, Box, Color, Compound, Location, export_step, export_stl  # noqa: E402

import board_data  # noqa: E402
import voxcard_assembly as card  # noqa: E402
import voxdock_assembly as dock  # noqa: E402
from revd import provenance  # noqa: E402

LAYER_Z: Dict[str, float] = {                                 # how far each layer is lifted in the exploded picture
    "MagSafe_Steel_Ring": -10, "Contact_Bezel": -5, "Bottom_Tray_Al6061": 0, "Tray_Corner_Plastic": 0, "Sensor_Shim": 5, "LiPo_Battery": 8, "Vibration_Motor": 8,
    "Dock_Magnet_L": 8, "Dock_Magnet_R": 8, "Record_Button": 12, "Mode_Slider": 12, "Battery_Foam": 14, "Thermal_Pad": 18, "Contact_Support_Pad": 18, "Mic_Gasket_1": 18,
    "Mic_Gasket_2": 18, "Board_Washer_1": 18, "Board_Washer_2": 18, "Board_Washer_3": 18, "Board_Washer_4": 18, "LED_Light_Pipe": 21, "Top_Lid_Al6061": 26, "Lid_Corner_Plastic": 26}


def lift(label: str) -> float:
    return 34.0 if label.startswith("Screw") else LAYER_Z.get(label, 12.0)     # the board and its parts move together


def exploded() -> List:
    out = []
    for s in card.all_solids:
        m = s.moved(Location((0, 0, lift(s.label))))
        m.label, m.color = s.label, s.color
        out.append(m)
    return out


def cut(solids: Sequence, y: float) -> List:
    """Everything behind the plane Y = y."""
    keep = Location((0, y, 0)) * Box(400, 200, 200, align=(Align.CENTER, Align.MIN, Align.CENTER))
    out = []
    for s in solids:
        r = s & keep
        for piece in (r.solids() if r is not None else []):
            piece.label, piece.color = s.label, s.color
            out.append(piece)
    return out


def _actor(s, rough: float = 0.05) -> vtk.vtkActor:
    verts, tris = s.tessellate(rough, 0.25)
    pts, cells = vtk.vtkPoints(), vtk.vtkCellArray()
    for v in verts:
        pts.InsertNextPoint(v.X, v.Y, v.Z)
    for t in tris:
        cells.InsertNextCell(3)
        for i in t:
            cells.InsertCellPoint(i)
    poly = vtk.vtkPolyData()
    poly.SetPoints(pts)
    poly.SetPolys(cells)
    n = vtk.vtkPolyDataNormals()
    n.SetInputData(poly)
    n.SplittingOn()
    n.SetFeatureAngle(25)
    m = vtk.vtkPolyDataMapper()
    m.SetInputConnection(n.GetOutputPort())
    m.ScalarVisibilityOff()
    a = vtk.vtkActor()
    a.SetMapper(m)
    r, g, b = tuple(s.color)[:3]
    pr = a.GetProperty()
    pr.SetColor(r, g, b)
    pr.SetAmbient(0.28)
    pr.SetDiffuse(0.75)
    pr.SetSpecular(0.18)
    pr.SetSpecularPower(18)
    return a


def picture(name: str, solids: Sequence, eye: Tuple[float, float, float], up=(0, 0, 1), size=(1800, 1100), zoom: float = 1.35, flat: bool = False, look=None, scale: float = 0.0) -> None:
    ren = vtk.vtkRenderer()
    ren.SetBackground(1, 1, 1)
    for s in solids:
        ren.AddActor(_actor(s))
    cam = ren.GetActiveCamera()
    if look is None:
        b = [0.0] * 6
        ren.ComputeVisiblePropBounds(b)
        look = ((b[0] + b[1]) / 2, (b[2] + b[3]) / 2, (b[4] + b[5]) / 2)
    cam.SetFocalPoint(*look)
    cam.SetPosition(look[0] + eye[0], look[1] + eye[1], look[2] + eye[2])
    cam.SetViewUp(*up)
    if flat:
        cam.ParallelProjectionOn()
    ren.ResetCamera()
    cam.Zoom(zoom)
    if scale:
        cam.SetParallelScale(scale)
    ren.ResetCameraClippingRange()
    win = vtk.vtkRenderWindow()
    win.SetOffScreenRendering(1)
    win.SetMultiSamples(8)
    win.SetSize(*size)
    win.AddRenderer(ren)
    win.Render()
    grab = vtk.vtkWindowToImageFilter()
    grab.SetInput(win)
    grab.ReadFrontBufferOff()
    w = vtk.vtkPNGWriter()
    w.SetFileName(str(OUT / name))
    w.SetInputConnection(grab.GetOutputPort())
    w.Write()
    print("wrote", name)


def gold_contacts() -> List:
    """The four gold pads under the board, for pictures only: copper is too thin to model."""
    out = []
    for x, y in card.CONTACTS:
        pad = Location((x, y, card.PCB_Z0)) * Box(1.9, 2.2, 0.04)
        pad.label, pad.color = "Contact", Color(0.93, 0.76, 0.33)
        out.append(pad)
    return out


def shopping_list() -> List[Tuple[str, str, int, str, str]]:
    """Everything that is not on a circuit board. Sizes come from the models, so they cannot drift apart."""
    c, d = card, dock
    pmic_gap = c.HEADROOM - c.PMIC.height
    mic_gap, mic_wide = c.HEADROOM - c.P["MK1"].height, c.HEADROOM - c.MIC_LEAST
    under = c.PCB_Z0 - c.FLOOR
    shim_x, shim_y = c.VIB.box[2] - c.VIB.box[0], c.VIB.box[3] - c.VIB.box[1]
    return [
        ("Card", "Tray and lid", 1, "3D print: print_card_tray.stl, print_card_lid.stl", "Resin or MJF nylon, 0.05 mm layers or finer. Later in 6061-T6 aluminium with a glued corner of glass-filled polycarbonate. Never plate, paint with metal or anodise the corner"),
        ("Card", "Record button, mode slider, contact bezel", 1, "3D print: print_card_button.stl, print_card_slider.stl, print_card_contact_bezel.stl", "One of each"),
        ("Card", "Battery", 1, f"at most {c.BAT_T:.1f} x {c.BAT_W:.1f} x {c.BAT_H:.0f} mm including tape and label", "Lithium-polymer, 3.7 V, about 210 mAh, with protection circuit and 10 k NTC (B 3380). Custom order. For the first cards a stock 2.0 x 30 x 40 mm cell of about 180 mAh should fit, if it is at most 42 mm long with its protection circuit, plus a separate 10 k NTC (B 3380)"),
        ("Card", "Vibration motor", 1, f"8 mm coin, at most {c.MOTOR_T:.1f} mm thick with its tape, in {c.TRAY_TOP - c.FLOOR:.2f} mm", "Vybronics VCLP0820B004L. Its wires are 15 mm long and need about 50 mm to reach the board, so lengthen both. Many motors sold as 8 x 2.0 mm carry a sponge and are too thick"),
        ("Card", "Dock magnets", 2, f"{c.MAGNET_D:.0f} x {c.MAGNET_T:.0f} mm disc, N52, magnetised through the thickness", "The one nearer the middle of the card: north towards the back. The one nearer the record button: south towards the back"),
        ("Card", "Phone ring", 1, f"C-shaped, {2 * c.RING_RI:.0f} mm inside, {2 * c.RING_RO:.0f} mm outside, {c.RING_T:.1f} mm thick, {c.RING_GAP[1] - c.RING_GAP[0]:.0f} degree opening", "430 stainless steel, laser cut or etched, with 0.05 mm adhesive"),
        ("Card", "Battery foam", 1, f"{c.BAT_W - 2:.1f} x {c.BAT_H - 2:.0f} mm, fills {c.TRAY_TOP - c.LID_PAD - c.FLOOR - c.BAT_T:.2f} mm", "Very soft open foam that crushes to a third, so the battery can swell"),
        ("Card", "Microphone gaskets", 2, f"{c.GASKET_OD:.1f} mm outside, {c.GASKET_ID:.1f} mm hole, fills {mic_gap:.2f} to {mic_wide:.2f} mm", f"Soft closed-cell or microcellular foam, {c.GASKET_T:.1f} mm thick, with adhesive on one side. Thinner foam does not seal over a thin microphone. The hole must sit on the sound port, not on the middle of the microphone"),
        ("Card", "Thermal pad", 1, f"4.8 x 4.8 mm, fills {pmic_gap:.2f} mm", "Soft gap filler, 3 W/mK or better, bought about 0.2 mm thicker than the gap"),
        ("Card", "Contact support pad", 1, f"10 x 3 mm, fills {c.HEADROOM:.2f} mm", "Silicone, 45 Shore A. Stops the dock's pins from bowing the board"),
        ("Card", "Insulating film", 1, "33 x 44 mm, 0.05 mm, cut out around pillars, magnets, contacts and the sensor shim", "Polyimide with adhesive, on the tray floor under the board. The board's test pads are bare gold"),
        ("Card", "Sensor shim", 1, f"{shim_x:.1f} x {shim_y:.1f} mm, fills {under:.2f} mm together with the glue", "Glass-epoxy (FR-4), 0.15 mm, glued on both sides with epoxy, straight onto the tray and right under the vibration sensor. Must be stiff, because it carries the phone's vibration, and must not conduct, because it touches the board's tracks"),
        ("Card", "Sensor vent seal", 1, f"{c.SEAL_D:.0f} mm dot, at most {c.SEAL_T:.2f} mm thick with its adhesive", "Polyester (Mylar) tape, as the sensor's maker recommends, over the vent hole in the lid of U6. Only after soldering: heat with the hole closed can damage the sensor"),
        ("Card", "Board washers", 4, f"3.5 mm outside, 2.6 mm inside, fills {c.WASHER_T:.2f} mm, up to {c.WASHER_T + 0.10:.2f} mm if the board is thinner than ordered",
         f"Silicone. Measure the finished board first. {c.BOARD.thickness:.2f} mm or more: cut them from {c.WASHER_SHEETS[0]:.1f} mm sheet. Less: from {c.WASHER_SHEETS[1]:.1f} mm sheet, or the board sits loose. Have both at hand"),
        ("Card", "Light pipe", 1, "1.55 mm rod with a 2.4 mm foot", "Clear acrylic or polycarbonate. A drop of clear UV resin in the hole does for prototypes"),
        ("Card", "Glue, tape and wire", 1, "small amounts", "Two-part epoxy for bezel, magnets and sensor shim. Double-sided tape, 0.05 mm, for the battery. Thin insulated wire (AWG 32), 0.1 m each in red and blue, and shrink sleeves for the motor. A 10 k resistor for the first test"),
        ("Card", "Screws", len(c.PILLARS + c.POSTS), f"M1.2 x {c.SCREW_LEN:.0f}, head {c.SCREW_HEAD_D:.2f} x {c.SCREW_HEAD_H:.2f} mm", "Ultra-thin flat head"),
        ("Dock", "Cradle and base", 1, "3D print: print_dock_cradle.stl, print_dock_base.stl", "One of each"),
        ("Dock", "Magnets", 2, f"{d.MAGNET_D:.0f} x {d.MAGNET_T:.0f} mm disc, N52, magnetised through the thickness", "The one nearer the middle: south up. The one nearer the notch for the record button: north up. Try them against the card before gluing"),
        ("Dock", "Screws", len(d.SCREWS + d.CORNERS), "M2 x 5, thread-forming, head at most 3.8 mm wide and 0.9 mm high", "Four for the circuit board, four for the base"),
        ("Dock", "Spring pins", 4, "Mill-Max 0908-1-15-20-75-14-11-0", "On the dock's parts list as J2. Soldered by hand"),
        ("Dock", "Feet", 4, "8 mm self-adhesive rubber", "")]


def main() -> None:
    OUT.mkdir(exist_ok=True)
    s = {x.label: x for x in card.all_solids}
    boom = exploded()
    files = {"voxcard_assembly.step": card.model, "voxdock_assembly.step": dock.model, "voxcard_exploded.step": Compound(children=boom, label="VoxCard_RevD_Exploded")}
    if "--pictures" not in sys.argv:
        for name, shape in files.items():
            export_step(shape, str(OUT / name))
        # Fit-check prints: each metal part is printed in one piece with its plastic corner.
        prints = {"print_card_tray.stl": s["Bottom_Tray_Al6061"] + s["Tray_Corner_Plastic"], "print_card_lid.stl": s["Top_Lid_Al6061"] + s["Lid_Corner_Plastic"],
                  "print_card_button.stl": s["Record_Button"], "print_card_slider.stl": s["Mode_Slider"], "print_card_contact_bezel.stl": s["Contact_Bezel"],
                  "print_dock_cradle.stl": dock.dock_cradle, "print_dock_base.stl": dock.dock_base}
        for name, shape in prints.items():
            export_stl(shape, str(OUT / name), tolerance=0.02, angular_tolerance=0.2)
        with (HERE / "case_parts.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["For", "Part", "Quantity", "Size", "Notes"])
            w.writerows(shopping_list())
        (OUT / "made_from.json").write_text(json.dumps({"revision": "D", "made_from": provenance.made_from(board_data.DOCK_FILES + ("mcad/export_case.py",))}, indent=2) + "\n", encoding="utf-8")
        print("wrote", len(files), "STEP and", len(prints), "STL files, and case_parts.csv")
    picture("voxcard_assembly_views.png", card.all_solids, (-60, -90, 95))
    picture("voxcard_back_view.png", card.all_solids + gold_contacts(), (50, -80, -110), zoom=1.2)
    picture("voxcard_inside_view.png", [x for x in card.all_solids if x.label not in ("Top_Lid_Al6061", "Lid_Corner_Plastic") and not x.label.startswith("Screw")], (-30, -70, 130), zoom=1.25)
    picture("voxcard_exploded_views.png", boom, (-95, -150, 70), size=(1800, 1500), zoom=1.3)
    picture("voxcard_assembly_section_views.png", cut(card.all_solids, card.MIC_PORTS[1][1]), (0, -100, 0), size=(2400, 420), flat=True, look=(21.5, 0, 1.7), scale=2.6)
    picture("voxdock_assembly_views.png", dock.all_dock_solids, (70, -110, 90), size=(1800, 1200))
    docked = [x for x in dock.all_dock_solids if not x.label.startswith("Spring_Pin")] + [dock.spring_pin(i, dock.PIN_TRAVEL) for i in range(4)]
    picture("voxdock_with_card.png", docked + card.all_solids, (70, -110, 90), size=(1800, 1200))
    picture("voxdock_assembly_section_views.png", cut(docked + card.all_solids, dock.PIN_Y), (0, -100, 0), size=(2400, 900), flat=True, look=(21, 0, -3.2), scale=8.6)


if __name__ == "__main__":
    main()
