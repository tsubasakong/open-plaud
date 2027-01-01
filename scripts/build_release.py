#!/usr/bin/env python3
# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["build123d==0.15.0"]
# ///
"""Packs the Rev D design into one download and refreshes the website's data. It uploads nothing.

    uv run scripts/build_release.py

It stops unless the gate passed for the files as they are now, and unless every simulation result and case file was made
from them. Then it writes

  releases/VoxCard-RevD-Design-Files.zip   the same folders as the repository, so commands and links in the guides work
  releases/SHA256SUMS.txt                  this download's line; lines of older downloads stay
  site/assets/, site/downloads/            3D models, pictures and part lists for site/index.html

A push to main publishes site/ and releases/ on the public website.
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
import shutil
import subprocess
import sys
import zipfile
from datetime import date
from pathlib import Path
from typing import Dict, List, NamedTuple, Sequence

ROOT = Path(__file__).resolve().parent.parent
ASSETS, DOWNLOADS, RELEASES = ROOT / "site/assets", ROOT / "site/downloads", ROOT / "releases"
NAME = "VoxCard-RevD-Design-Files"
sys.path[:0] = [str(ROOT / "ecad"), str(ROOT / "mcad")]
from revd import provenance  # noqa: E402

GATE, FIT, STATUS = "docs/rev_d_quality_gate.json", "docs/rev_d_fit_check.json", "ecad/parts_status.csv"
HEAT, BENDING, ANTENNA, PICKUP = "sim/thermal_fea/exports/results.json", "sim/structural_fea/exports/results.json", "sim/rf/antenna.json", "sim/phone_call/pickup.json"
KIT = "trial/firmware/voxtrial.json"  # says which source the test kit's ready-made program was compiled from
MADE_BY = {GATE: "python3 scripts/check_rev_d.py --kicad --write", FIT: f"uv run mcad/fit_check.py --json {FIT}", "mcad/exports/made_from.json": "uv run mcad/export_case.py", HEAT: "uv run sim/thermal_fea/heat.py",
           BENDING: "uv run sim/structural_fea/bending.py", ANTENNA: "uv run sim/rf/antenna.py", PICKUP: "uv run sim/phone_call/pickup.py", "sim/rf/line_impedance.json": "uv run sim/rf/line_impedance.py", "sim/spice/exports/results.json": "uv run sim/spice/run.py",
           KIT: "python3 trial/firmware/build.py"}

PACK = ("README.md", "LICENSE", "NOTICE", "ecad", "mcad", "sim", "firmware", "docs/ARCHITECTURE.md", "docs/ASSEMBLY_GUIDE.md", "docs/REV_D_CHANGES.md", "docs/VERIFICATION_REPORT.md",
        FIT, GATE, "scripts/check_rev_d.py", "scripts/pcb_quality_gate.py", "scripts/build_release.py",
        "trial", ":(exclude)trial/results")  # results holds recordings of somebody's voice, which must never be published

PICTURES = {
    "voxcard_main_pcb_3d.png": "ecad/voxcard_main/exports/voxcard_main_pcb_3d.png", "voxcard_main_pcb_bottom_3d.png": "ecad/voxcard_main/exports/voxcard_main_pcb_bottom_3d.png",
    "voxcard_main_sch.svg": "ecad/voxcard_main/exports/voxcard_main.svg", "voxdock_pcb_3d.png": "ecad/voxdock/exports/voxdock_pcb_3d.png",
    "voxcard_inside_view.png": "mcad/exports/voxcard_inside_view.png", "voxcard_exploded_views.png": "mcad/exports/voxcard_exploded_views.png", "voxcard_back_view.png": "mcad/exports/voxcard_back_view.png",
    "voxdock_with_card.png": "mcad/exports/voxdock_with_card.png", "voxdock_section_views.png": "mcad/exports/voxdock_assembly_section_views.png",
    "voxcard_thermal_contour.png": "sim/thermal_fea/exports/voxcard_thermal_contour.png", "voxcard_bending_contour.png": "sim/structural_fea/exports/voxcard_static_bending_contour.png",
    "antenna_efficiency.png": "sim/rf/antenna_efficiency.png", "phone_call_pickup.png": "sim/phone_call/pickup.png", "spice_supplies.png": "sim/spice/exports/buck_rails.png", "spice_i2c_rise.png": "sim/spice/exports/i2c_rise.png"}


class Look(NamedTuple):
    solids: str                                     # regular expression for the names of the solids in this entry
    title: str
    material: str
    note: str
    lift: float                                     # how far it moves up when the view is fully pulled apart, mm
    cover: bool = False                             # hidden by the "Hide lid" button


CARD = [
    Look(r"Top_Lid_Al6061", "Lid", "6061-T6 aluminium, 0.5 mm", "Held by six screws, no glue, so the battery can be replaced.", 26, True),
    Look(r"Lid_Corner_Plastic", "Lid, plastic corner", "Polycarbonate with 20 % glass", "Lets the radio out. Glued to the lid with a 2 mm overlap.", 26, True),
    Look(r"Screw_M1\.2x2_\d", "Lid screws (6)", "M1.2 x 2, thin flat head", "Four go through the circuit board, two hold the battery end.", 34, True),
    Look(r"LED_Light_Pipe", "Light pipe", "Clear acrylic", "Brings the status light through the lid.", 21),
    Look(r"Mic_Gasket_\d", "Microphone seals (2)", "Soft foam", "The hole sits over the sound port, which is 0.97 mm off the middle of the microphone.", 18),
    Look(r"Thermal_Pad", "Heat pad", "Soft gap filler", "Takes the charger's heat into the lid.", 18),
    Look(r"Contact_Support_Pad", "Support pad", "Silicone", "Stops the dock's pins from bowing the circuit board.", 18),
    Look(r"Board_Washer_\d", "Board washers (4)", "Silicone", "Press the circuit board onto its pillars.", 18),
    Look(r"Battery_Foam", "Battery foam", "Very soft open foam", "0.3 mm of room for the battery to swell.", 14),
    Look(r"LiPo_Battery", "Battery", "Lithium-polymer, about 210 mAh", "2 mm thin, with its own protection circuit and temperature sensor. A custom cell.", 8),
    Look(r"Vibration_Motor", "Vibration motor", "Vybronics VCLP0820B004L", "A short pulse says that recording has started.", 8),
    Look(r"Main_PCB_6L_FR4", "Circuit board", "6 layers, 37 x 48 x 0.83 mm", "All parts are on this side. The dock contacts are underneath.", 12),
    Look(r"U1_nRF5340", "Processor and Bluetooth", "Nordic nRF5340", "Runs from 1.8 V.", 12),
    Look(r"U2_nPM1300", "Power and charging", "Nordic nPM1300", "Charges the battery, makes 1.8 V and 3.0 V, reads the record button.", 12),
    Look(r"U3_GD5F8GM8", "Flash memory", "GigaDevice GD5F8GM8REYIG", "1 GB, room for about 128 hours of recordings.", 12),
    Look(r"MK\d_SPK0641HT4H", "Microphones (2)", "Syntiant SPK0641HT4H-1", "Sound comes in from above, 34 mm apart.", 12),
    Look(r"Sensor_Vent_Seal", "Sensor seal", "Thin polyester tape", "Closes the vibration sensor's vent hole. Only after soldering.", 16),
    Look(r"U6_SDV01_003", "Vibration sensor", "Goertek SDV01-003", "Meant to pick up phone calls through the phone's back. Calculated, but not tried yet.", 12),
    Look(r"U9_SN74LVC1G3157", "Clock switch", "TI SN74LVC1G3157", "Chooses what records along with the left microphone: the right one, or the vibration sensor.", 12),
    Look(r"U7_DRV2605L", "Motor driver", "TI DRV2605L", "Drives the vibration motor.", 12),
    Look(r"U5_TPS7A20", "Microphone supply", "TI TPS7A20", "A quiet 1.8 V, only on while recording.", 12),
    Look(r"ANT1_2450AT18D0100", "Antenna", "Johanson 2450AT18D0100", "7.3 mm from the nearest metal of the case.", 12),
    Look(r"SW1_EVQP7J01P", "Record switch", "Panasonic EVQP7J01P", "Pressed from the side through the red button.", 12),
    Look(r"SW2_MSK12C02", "Mode switch", "Shou Han MSK12C02", "Meeting or phone call. Its size comes from a shop listing, so measure one first.", 12),
    Look(r"D1_Status_LED", "Status light", "Kingbright APHBM2012SURKCGKC", "Red and green.", 12),
    Look(r"U8_USBLC6|D[23]", "Static protection (3)", "ST USBLC6-2P6, Nexperia PESD5V0U1UL", "For the USB lines, the button and the slider.", 12),
    Look(r"Y\d", "Crystals (2)", "32 MHz and 32.768 kHz", "The clocks for the processor.", 12),
    Look(r"L\d+", "Coils", "Murata, Taiyo Yuden", "For the power supplies and the antenna.", 12),
    Look(r"C\d+", "Capacitors", "Murata and Samsung, 0201 to 0603", "The values follow Nordic's reference circuits.", 12),
    Look(r"R\d+", "Resistors", "Yageo, 0402", "", 12),
    Look(r"Record_Button", "Record button", "Printed, later aluminium", "Drops in from above and cannot fall out once the lid is on.", 12),
    Look(r"Mode_Slider", "Mode slider", "Printed, later aluminium", "Drops in from above.", 12),
    Look(r"Dock_Magnet_[LR]", "Dock magnets (2)", "Neodymium N52, 5 x 2 mm", "One on each side of the contacts, with opposite poles.", 8),
    Look(r"Sensor_Shim", "Sensor shim", "Glass-epoxy, 0.15 mm, glued on both sides", "Stiff, so it carries the phone's vibration to the sensor.", 5),
    Look(r"Bottom_Tray_Al6061", "Tray", "6061-T6 aluminium, 0.5 mm floor", "Four pillars hold the circuit board and ground the case.", 0),
    Look(r"Tray_Corner_Plastic", "Tray, plastic corner", "Polycarbonate with 20 % glass", "An aluminium corner would leave less than 1 % of the radio power.", 0),
    Look(r"Contact_Bezel", "Contact frame", "Printed plastic", "Four open holes for the dock's pins.", -5),
    Look(r"MagSafe_Steel_Ring", "Steel ring", "430 stainless steel, 0.2 mm", "Holds the card on the phone's magnets. Open where the dock contacts are.", -10)]

DOCK = [
    Look(r"VoxDock_Cradle", "Cradle", "Printed plastic", "A recess in the shape of the whole card, with 0.2 mm of play.", 14, True),
    Look(r"VoxDock_Magnet_[LR]", "Magnets (2)", "Neodymium N52, 5 x 3 mm", "Pull the card down with about 8 N.", 8),
    Look(r"Spring_Pin_\d", "Spring pins (4)", "Mill-Max 0908", "Pressed 0.70 of their 1.40 mm when the card is in.", 5),
    Look(r"USB_C_Receptacle", "USB-C port", "Korean Hroparts TYPE-C-31-M-12", "", 0),
    Look(r"U1", "USB static protection", "ST USBLC6-2SC6", "", 0),
    Look(r"U2", "Current limiter", "TI TPS2552DBVR", "Stops at about 0.6 A if something bridges the pins.", 0),
    Look(r"D1", "Surge clamp", "ST SMBJ5.0A-TR", "", 0),
    Look(r"D2", "Power light", "Kingbright APT1608LZGCK", "Green. Shows through the slot beside the USB port.", 0),
    Look(r"[CR]\d+", "Resistors and capacitors", "Yageo, Murata, 0603", "", 0),
    Look(r"VoxDock_PCB_2L_FR4", "Circuit board", "2 layers, 41 x 17.5 x 1.6 mm", "Hangs under the cradle, so the height of the pins depends on one printed part.", 0),
    Look(r"Screw_M2x5_[1-4]", "Screws for the circuit board (4)", "M2 x 5, thread-forming", "", -6),
    Look(r"VoxDock_Base", "Base", "Printed plastic", "", -10),
    Look(r"Screw_M2x5_[5-8]", "Screws for the base (4)", "M2 x 5, thread-forming", "", -16)]


def read(path: str) -> dict:
    p = ROOT / path
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def what_is_stale() -> List[str]:
    out = [] if read(GATE).get("passed") is True else ["the gate did not pass"]
    return out + [f"{path} belongs to older files. Run: {command}" for path, command in MADE_BY.items() if not provenance.is_current(read(path))]


def mesh(solids: Sequence, looks: Sequence[Look], size: Sequence[float]) -> dict:
    """One entry per line of the table above, so forty capacitors take one line in the website's part list."""
    parts, left = [], list(solids)
    for look in looks:
        mine = [s for s in left if re.fullmatch(look.solids, s.label)]
        if not mine:
            raise SystemExit(f"the model has no part called {look.solids}")
        left = [s for s in left if s not in mine]
        v: List[float] = []
        t: List[int] = []
        for s in mine:
            points, faces = s.tessellate(0.10, 0.35)
            base = len(v) // 3
            v += [round(q, 2) for p in points for q in (p.X, p.Y, p.Z)]
            t += [base + i for f in faces for i in f]
        box = [f(v[i::3]) for f in (min, max) for i in range(3)]
        parts.append({"name": mine[0].label if len(mine) == 1 else look.title, "title": look.title, "rgb": [round(255 * q) for q in tuple(mine[0].color)[:3]], "dz": look.lift, "cover": look.cover,
                      "material": look.material, "note": look.note, "solids": len(mine), "bbox": box, "v": v, "t": t})
    if left:
        raise SystemExit("no description for " + ", ".join(s.label for s in left))
    return {"size": list(size), "part_count": sum(p["solids"] for p in parts), "triangle_count": sum(len(p["t"]) for p in parts) // 3, "parts": parts}


def facts() -> Dict[str, str]:
    """The numbers on the website, taken from the result files so that they cannot go stale there."""
    gate, fit = read(GATE), read(FIT)
    planted = gate["planted_faults"] + fit["planted_faults"]
    warm = {k: r["rise"] for k, r in read(HEAT)["degrees above room temperature"].items()}
    heat, printed = warm["in the dock, still air"], warm["printed case, in the dock, still air"]
    bend = [r["stays elastic up to, N"] for k, r in read(BENDING)["results"].items() if k.startswith("bending")]
    radio = read(ANTENNA)["share radiated at 2.44 GHz"]
    maker = radio["Antenna maker's test board"]
    pickup = read(PICKUP)["results"]
    calls = next(iter(pickup["share of the draws in which the call can be understood"].values()))  # the sensor on the board comes first
    fast = next(shares for case, shares in pickup["if something is worse"].items() if case.startswith("clock of 1.28 MHz"))  # if the processor cannot record at 768 kHz
    with (ROOT / STATUS).open(encoding="utf-8", newline="") as record:
        looked_up = date.fromisoformat(min(r["Read on"] for r in csv.DictReader(record)))
    chance = lambda shares, volume: " to ".join(f"{100 * c:.0f}" for k, c in sorted(shares.items(), key=lambda kc: kc[1]) if k.startswith(volume)) + " %"
    return {"checks": f"{sum(not r['problems'] for r in gate['checks'])} of {len(gate['checks'])}", "planted": f"{sum(f['caught'] for f in planted)} of {len(planted)}",
            "heat": f"{heat['warmest point of the case']:.0f} °C", "battery_heat": f"{heat['battery, warmest']:.0f} °C", "printed_heat": f"{int(printed['warmest point of the case'] + 0.5)} °C", "bend": f"{min(bend)} N", "radio": f"{100 * radio['Rev D card']:.0f} %",
            "radio_maker": f"{100 * maker:.0f} %", "calls_usual": chance(calls, "usual"), "calls_quiet": chance(calls, "quiet"), "calls_usual_fast": chance(fast, "usual"), "calls_quiet_fast": chance(fast, "quiet"), "looked_up": f"{looked_up.day} {looked_up:%B %Y}"}


def pack() -> dict:
    """Same input, same bytes: the times inside the zip are fixed, so the checksum only changes when a file does."""
    listed = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", *PACK], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    files = sorted({f for f in listed.split("\0") if f and (ROOT / f).is_file()})
    manifest = {"project": "VoxCard", "revision": "D", "status": "Designed and checked on the computer. Not built. No product firmware, only two test programs that have never run on real hardware.",
                "license": "MIT; KiCad library parts CC BY-SA 4.0 with the KiCad library exception; trial/firmware/voxtrial.hex also contains the code named in trial/firmware/LICENCES.txt",
                "files": [{"path": f, "bytes": (ROOT / f).stat().st_size, "sha256": hashlib.sha256((ROOT / f).read_bytes()).hexdigest()} for f in files]}
    RELEASES.mkdir(exist_ok=True)
    out = RELEASES / f"{NAME}.zip"
    with zipfile.ZipFile(out, "w") as z:
        for f, data in [(f, (ROOT / f).read_bytes()) for f in files] + [("MANIFEST.json", (json.dumps(manifest, indent=1) + "\n").encode())]:
            info = zipfile.ZipInfo(f"VoxCard-RevD/{f}", (2026, 1, 1, 0, 0, 0))
            info.external_attr = 0o644 << 16
            z.writestr(info, data, zipfile.ZIP_DEFLATED, 9)
    digest = hashlib.sha256(out.read_bytes()).hexdigest()
    sums = RELEASES / "SHA256SUMS.txt"
    others = [l for l in sums.read_text(encoding="utf-8").splitlines() if l and not l.endswith(out.name)] if sums.exists() else []
    sums.write_text("\n".join([f"{digest}  {out.name}", *others]) + "\n", encoding="utf-8")
    DOWNLOADS.mkdir(exist_ok=True)
    shutil.copyfile(out, DOWNLOADS / out.name)
    return {"filename": out.name, "size_mb": round(out.stat().st_size / 1e6, 1), "file_count": len(files) + 1, "sha256": digest}


def main() -> None:
    stale = what_is_stale()
    if stale:
        raise SystemExit("Not packed:\n  " + "\n  ".join(stale))
    import voxcard_assembly as card
    import voxdock_assembly as dock
    ASSETS.mkdir(exist_ok=True)
    data = {"cardMesh": mesh(card.all_solids, CARD, (card.CARD_LEN, card.CARD_WID, card.CARD_THK)),
            "dockMesh": mesh(dock.all_dock_solids, DOCK, (dock.X1 - dock.X0, dock.Y1 - dock.Y0, dock.RIM - dock.BASE_Z)), "facts": facts(), "release": pack()}
    for name, which in (("voxcard_3d.json", "cardMesh"), ("voxdock_3d.json", "dockMesh")):
        (ASSETS / name).write_text(json.dumps(data[which], separators=(",", ":")), encoding="utf-8")
    tables = {"card": "ecad/voxcard_main/voxcard_main_bom.csv", "dock": "ecad/voxdock/voxdock_bom.csv", "case": "mcad/case_parts.csv"}
    data["bom"] = {k: list(csv.DictReader((ROOT / p).open(encoding="utf-8", newline=""))) for k, p in tables.items()}
    (ASSETS / "data_bundle.js").write_text("window.VOXCARD_DATA = " + json.dumps(data, separators=(",", ":"), ensure_ascii=False) + ";\n", encoding="utf-8")
    for name, src in PICTURES.items():
        shutil.copyfile(ROOT / src, ASSETS / name)
    print(json.dumps({"release": data["release"], "facts": data["facts"], "3D entries": [len(data[k]["parts"]) for k in ("cardMesh", "dockMesh")], "triangles": [data[k]["triangle_count"] for k in ("cardMesh", "dockMesh")]}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
