#!/usr/bin/env python3
"""Independent check of the adapter board. Exits with status 1 if anything is wrong.

    python3 trial/board/check.py

Works like scripts/check_rev_d.py: the facts are typed in again from the makers' datasheets and compared with what KiCad
exported, so the board is not compared with itself. Every check then runs against a copy with one fault planted in it, and
must notice it. At the end KiCad's own checks run again on the files as they are now, and on a copy with a short circuit.
"""
from __future__ import annotations

import copy
import csv
import hashlib
import json
import math
import re
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Callable, Dict, List, Tuple

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "ecad")]
import check_rev_d as card  # noqa: E402  (only its readers for KiCad's files)
from revd import provenance, sexp  # noqa: E402

STEM = "voxtrial"
GND = "GND"
# Nordic, nRF5340 DK hardware guide, "Analog pins": A0 is P0.04 and so on
KIT_PINS = {"A0": (0, 4), "A1": (0, 5), "A2": (0, 6), "A3": (0, 7)}
STEEL = (23.0, 27.5)                            # mm from the middle: covered by a ring of 45/55 as well as one of 46/56
# Middle of every solder pad in mm, seen from above, y downwards. The sensor's hole is at the right, the microphone's at the top.
PADS = {"U1": {"1": (1.104, 0.884), "2": (1.104, 0), "3": (1.104, -0.884), "4": (-1.104, -0.884), "5": (-1.104, 0), "6": (-1.104, 0.884)},
        "MK1": {"1": (-0.425, 0.675), "2": (-0.425, -0.675), "3": (0.425, -0.675), "4": (0.425, 0.675), "5": (0, 1.7125), "6": (-1.2125, 0), "7": (0, -1.7125), "8": (1.2125, 0)}}
MARKED = {"U1": "123456", "MK1": "1234", "U2": "12345", "J1": "12345"}      # pads that could be taken for pin 1. The microphone's other four are a ring of ground around it


class Design:
    def __init__(self) -> None:
        self.net = card.Nets(HERE / f"exports/{STEM}.net")
        self.pcb = card.Layout(HERE / f"{STEM}.kicad_pcb")
        tree = sexp.parse((HERE / f"{STEM}.kicad_pcb").read_text(encoding="utf-8"))
        self.thick = float(sexp.kid(sexp.kid(tree, "general"), "thickness")[1])
        self.labels = {str(t[1]): (float(sexp.kid(t, "at")[1]), float(sexp.kid(t, "at")[2])) for t in sexp.kids(tree, "gr_text")}
        self.marks, self.bodies, self.lands = {}, {}, {}
        for f in sexp.kids(tree, "footprint"):
            self.read_part(f)
        self.pad_kinds = {str(p[2]) for f in sexp.kids(tree, "footprint") for p in sexp.kids(f, "pad")}
        edge = [(float(q[1]), float(q[2])) for kind in ("gr_line", "gr_arc") for s in sexp.kids(tree, kind) if str(sexp.kid(s, "layer")[1]) == "Edge.Cuts" for q in (sexp.kid(s, "start"), sexp.kid(s, "end"))]
        self.size = tuple(max(p[i] for p in edge) - min(p[i] for p in edge) for i in (0, 1))
        self.middle = tuple((max(p[i] for p in edge) + min(p[i] for p in edge)) / 2 for i in (0, 1))
        self.pads = {f.stem: f.read_text(encoding="utf-8") for f in (HERE / "VoxTrial.pretty").iterdir()}
        self.card_pads = {f.stem: f.read_text(encoding="utf-8") for f in (ROOT / "ecad/voxcard_main/VoxCard.pretty").iterdir()}
        self.bom = list(csv.DictReader((HERE / f"{STEM}_bom.csv").open(encoding="utf-8")))
        self.status = {r["MPN"]: r["Status"] for f in (ROOT / "ecad/parts_status.csv", HERE / "parts_status.csv") for r in csv.DictReader(f.open(encoding="utf-8"))}
        self.pnp = list(csv.DictReader((HERE / f"{STEM}_pnp.csv").open(encoding="utf-8")))
        self.program = (HERE.parent / "firmware/src/main.c").read_text(encoding="utf-8")
        self.hex = (HERE.parent / "firmware/voxtrial.hex").read_text(encoding="utf-8")
        self.built = json.loads((HERE.parent / "firmware/voxtrial.json").read_text(encoding="utf-8"))
        self.page = (HERE.parent / "README.md").read_text(encoding="utf-8")
        with zipfile.ZipFile(HERE / f"{STEM}_gerbers.zip") as z:
            self.zip = {n: z.read(n).decode() for n in z.namelist()}
        self.loose = {f.name: f.read_text(encoding="utf-8") for f in (HERE / "exports/gerbers").iterdir()}


    def read_part(self, f) -> None:
        """Mark for pin 1, outline and pads of one part, in the part's own coordinates. The mark is a small filled shape, or the corner where two printed lines meet."""
        ref = next(str(p[2]) for p in sexp.kids(f, "property") if str(p[1]) == "Reference")
        xy = lambda s, k: tuple(float(v) for v in sexp.kid(s, k)[1:3])
        on = lambda s, layer: str(sexp.kid(s, "layer")[1]) == layer
        shape = lambda s: [tuple(float(v) for v in q[1:3]) for q in sexp.kids(sexp.kid(s, "pts"), "xy")]
        filled = [shape(s) for s in sexp.kids(f, "fp_poly") if on(s, "F.SilkS")]
        ends = [xy(s, k) for s in sexp.kids(f, "fp_line") if on(s, "F.SilkS") for k in ("start", "end")]
        self.marks[ref] = [tuple(sum(q[i] for q in s) / len(s) for i in (0, 1)) for s in filled] or [q for q in set(ends) if ends.count(q) == 2]
        names = [str(p[1]) for p in sexp.kids(f, "pad")]
        self.lands[ref] = {str(p[1]): xy(p, "at") for p in sexp.kids(f, "pad") if names.count(str(p[1])) == 1}
        drawn = [xy(s, k) for kind in ("fp_line", "fp_rect") for s in sexp.kids(f, kind) if on(s, "F.Fab") for k in ("start", "end")] + [q for s in sexp.kids(f, "fp_poly") if on(s, "F.Fab") for q in shape(s)]
        x, y, turn, _ = self.pcb.at[ref]
        c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
        self.bodies[ref] = [(x + a * c + b * s, y - a * s + b * c) for a, b in drawn]


CHECKS: List[Tuple[str, str, Callable[[Design], List[str]]]] = []


def check(name: str, source: str):
    return lambda f: CHECKS.append((name, source, f)) or f


expect = card.expect


def near(d: Design, cap: str, chip: str, pin: str, limit: float) -> bool:
    n = d.net
    rail = n.of(chip, pin)
    return {n.of(cap, "1"), n.of(cap, "2")} == {rail, GND} and card.amount(n.value[cap]) >= 0.9e-7 and d.pcb.gap((cap, "1"), (chip, pin)) < limit


@check("Vibration sensor", "Goertek SDV01-003, datasheet 1.2: 1 VDD, 2 CLK, 3 DATA, 4 GND, 5 L/R (VDD: right), 6 GND")
def _(d):
    n = d.net
    return expect((n.mpn["U1"] == "SDV01-003", "order code"), (n.of("U1", "1") == n.of("U1", "5") == "VDD", "supply or channel"), (n.of("U1", "4") == n.of("U1", "6") == GND, "ground"),
                  (n.of("U1", "3") == "PDM_DATA" and n.of("U1", "2") == "PDM_CLK", "clock and data"), (near(d, "C2", "U1", "1", 3.5), "no 100 nF beside the supply pin"))


@check("Microphone", "Syntiant SPK0641HT4H-1, datasheet Rev D-1, pages 5 and 7: 1 DATA, 2 CLOCK, 3 SELECT (ground: speaks in the low half of the clock, left), 4 VDD, 5 to 8 GROUND")
def _(d):
    n = d.net
    return expect((n.mpn["MK1"] == "SPK0641HT4H-1", "order code"), (n.of("MK1", "4") == "VDD" and all(n.of("MK1", i) == GND for i in "5678"), "supply"), (n.of("MK1", "3") == GND, "must be on the left channel"), (n.of("MK1", "2") == "PDM_CLK", "clock"),
                  (n.on(n.of("MK1", "1")) == {("MK1", "1"), ("U2", "1")}, "its output must reach the shared wire only through the switch"), (near(d, "C3", "MK1", "4", 3.5), "no 100 nF beside the supply pin"))


@check("Microphone's switch", "TI SN74LVC1G66, package DBV: 1 A, 2 B, 3 GND, 4 C (high: closed), 5 VCC")
def _(d):
    n = d.net
    return expect((n.mpn["U2"] == "SN74LVC1G66DBVR", "order code"), (n.of("U2", "2") == "PDM_DATA", "shared wire"), (n.of("U2", "5") == "VDD" and n.of("U2", "3") == GND, "supply"),
                  (n.of("U2", "4") == n.of("J1", "4") != "", "control"), (n.total(n.of("U2", "4"), GND, "R") == 100e3, "the control floats without its wire"), (near(d, "C4", "U2", "5", 3.5), "no 100 nF beside the supply pin"))


@check("Wires to the kit", "Nordic nRF5340 DK hardware guide, analog pins: A0 P0.04, A1 P0.05, A2 P0.06, A3 P0.07")
def _(d):
    n = d.net
    bad = []
    use = {"A0": ("POWER", "VDD", 47), "A1": ("MIC", n.of("U2", "4"), 0), "A2": ("DATA", "PDM_DATA", 100), "A3": ("CLOCK", "PDM_CLK", 100), GND: ("", GND, 0)}
    for label, (job, net, ohm) in use.items():
        x, y = d.labels[label]
        pin = min("12345", key=lambda i: math.dist(d.pcb.pads[("J1", i)][0][:2], (x, y)))
        at = n.of("J1", pin)
        if abs(d.pcb.pads[("J1", pin)][0][0] - x) > 0.7:
            bad.append(f"label {label} is not in line with a pin")
        if (at != net) if ohm == 0 else (n.total(at, net, "R") != ohm):
            bad.append(f"the pin labelled {label} does not lead to {net}")
        if label in KIT_PINS:
            m = re.search(rf"#define {label}_{job}\s+NRF_GPIO_PIN_MAP\((\d), (\d+)\)", d.program)
            if not m or tuple(map(int, m.groups())) != KIT_PINS[label]:
                bad.append(f"the program does not use {label} for {job.lower()}")
    return bad + expect((n.total("PDM_CLK", GND, "R") == 100e3, "the clock floats until the program starts"), (n.total("VDD", GND, "C") >= 10e-6, "no 10 uF on the supply"))


@check("Solder pads are where the datasheets want them", "Goertek SDV01-003 datasheet 1.2, section 8 and figure 3. Syntiant SPK0641HT4H-1 datasheet Rev D-1, page 7, example land pattern")
def _(d):
    return [f"{ref} pin {i} is in the wrong place" for ref, pads in PADS.items() for i, at in pads.items() if math.dist(d.lands[ref].get(i, (9, 9)), at) > 0.03] + [f"{ref} has {len(d.lands[ref])} pads with a signal of their own" for ref, pads in PADS.items() if len(d.lands[ref]) != len(pads)]


@check("Printed marks show pin 1", "the assembler goes by them")
def _(d):
    return [f"{ref}: no mark" for ref in MARKED if not d.marks[ref]] + [f"{ref}: the mark is beside pin {pin}" for ref, pins in MARKED.items() for m in d.marks[ref] for pin in [min(pins, key=lambda i: math.dist(d.lands[ref][i], m))] if pin != "1"]


@check("Land patterns are the card's", "the trial is also a rehearsal for soldering the card's two bottom-pad parts")
def _(d):
    names = ("Goertek_LGA-6_3.5x2.65mm_SDV01-003", "Syntiant_LGA-8_3.0x4.0mm_SPK0641HT4H-1")
    pads = lambda text: sorted(map(str, sexp.kids(sexp.parse(text), "pad")))
    return [f"{k} differs" for k in names if k not in d.card_pads or pads(d.pads[k]) != pads(d.card_pads[k])]


@check("Room for the assembly machine", "JLCPCB, terms and conditions of the assembly service: every part's body at least 2.5 mm from the board's edge")
def _(d):
    gap = {ref: min(min(x, y, d.size[0] - x, d.size[1] - y) for x, y in body) for ref, body in d.bodies.items() if body}
    return [f"{ref} is {g:.2f} mm from the edge" for ref, g in gap.items() if g < 2.5] + expect((set(d.pcb.at) - set(gap) <= {"FID1", "FID2", "FID3"}, "a part without an outline"))


@check("Underside is flat and covered", "it is glued to the second board, and the ring is glued to that one")
def _(d):
    return expect(({l for _, _, _, l in d.pcb.at.values()} == {"F.Cu"}, "a part is on the underside"), (d.pad_kinds == {"smd"}, "a pin goes through the board"), ("D03*" not in d.zip[f"{STEM}-B_Mask.gbs"], "bare copper on the underside"))


@check("Sensor sits on the steel", "between the edges of a ring of 45/55 or 46/56 mm, and the board has the size the instructions give")
def _(d):
    r = [math.dist((x + a * w / 2, y + b * h / 2), d.middle) for i in "123456" for x, y, w, h, _ in d.pcb.pads[("U1", i)] for a in (-1, 1) for b in (-1, 1)]
    return expect((STEEL[0] < min(r) and max(r) < STEEL[1], f"the sensor's pads are {min(r):.1f} to {max(r):.1f} mm from the middle"), (all(abs(s - 58) < 0.01 for s in d.size), "not 58 x 58 mm"), (d.thick == 1.6, "not 1.6 mm thick"))


@check("No hole beside a solder pad", "a cheap board leaves its holes open, and they swallow the solder")
def _(d):
    bad = []
    for net, x, y, size in d.pcb.vias:
        for (ref, pin), pads in d.pcb.pads.items():
            for px, py, w, h, _ in pads:
                gap = math.hypot(max(abs(x - px) - w / 2, 0), max(abs(y - py) - h / 2, 0)) - size / 2
                if gap < 0.1:
                    bad.append(f"hole {gap:.2f} mm from {ref} pin {pin}")
    return bad


@check("Order files are complete", "every part on the board is on the parts list and on the placement list, and the zip holds the exported files")
def _(d):
    listed = [r for row in d.bom for r in row["Designator"].split(",")]
    fitted = {r for r in d.net.mpn if d.net.mpn[r]}
    off = [r["Designator"] for r in d.pnp if math.dist((float(r["Mid X"][:-2]), -float(r["Mid Y"][:-2])), d.pcb.at[r["Designator"]][:2]) > 0.01 or (float(r["Rotation"]) - d.pcb.at[r["Designator"]][2]) % 360 > 0.1]
    return expect((sorted(listed) == sorted(fitted), "parts list"), (all(d.net.mpn[r] == row["MPN"] == row["Comment"] for row in d.bom for r in row["Designator"].split(",")), "order codes"), ({r["Designator"] for r in d.pnp} == set(d.pcb.at), "placement list"),
                  (not off, f"placement of {off}"), (d.zip == d.loose, "the zip is out of date"))


@check("Parts can be bought", "what a shop said about each order code, with the page and the day: ecad/parts_status.csv, and parts_status.csv in this folder for parts that the card does not have")
def _(d):
    said = {row["Designator"]: d.status.get(row["MPN"], "nobody has looked up whether it is still made") for row in d.bom}
    return [f"{row['Designator']}: {row['MPN']}: {said[row['Designator']]}" for row in d.bom if said[row["Designator"]] != "Active"]


@check("Instructions name every part", "trial/README.md, with the maker's name for the part and a shop's order code")
def _(d):
    lines = d.page.splitlines()
    return [f"{row['Designator']}: no line with {row['MPN']} and {row['Order code']}" for row in d.bom if not any(row["MPN"] in l and row["Order code"].split()[-1] in l and all(re.search(rf"\b{r}\b", l) for r in row["Designator"].split(",")) for l in lines)]


@check("Ready-made program belongs to its source", "trial/firmware/build.py keeps the checksums of both")
def _(d):
    return expect((provenance.is_current(d.built), "the source has changed since. Run trial/firmware/build.py"), (d.built["sha256"] == hashlib.sha256(d.hex.encode()).hexdigest(), "voxtrial.hex is not the file that was built"))


def rewire(ref: str, pin: str, net: str):
    return lambda d: d.net.net.__setitem__((ref, pin), net)


def swap(a, b):
    def f(d):
        d.net.net[a], d.net.net[b] = d.net.net[b], d.net.net[a]
    return f


def move(ref: str, dx: float, dy: float):
    def f(d):
        for (r, p), pads in d.pcb.pads.items():
            if r == ref:
                d.pcb.pads[(r, p)] = [(x + dx, y + dy, w, h, l) for x, y, w, h, l in pads]
    return f


FAULTS = [
    ("Vibration sensor", "clock and data swapped, as in the preliminary datasheet", swap(("U1", "2"), ("U1", "3"))),
    ("Vibration sensor", "on the microphone's channel", rewire("U1", "5", GND)),
    ("Vibration sensor", "capacitor 5 mm away", move("C2", 5, 0)),
    ("Vibration sensor", "analog sister part", lambda d: d.net.mpn.update(U1="SV01-003")),
    ("Microphone", "on the sensor's channel", rewire("MK1", "3", "VDD")),
    ("Microphone", "wired past the switch", rewire("MK1", "1", "PDM_DATA")),
    ("Microphone", "the card's former one, which has its supply where this one has its data", lambda d: d.net.mpn.update(MK1="MP34DT06JTR")),
    ("Microphone's switch", "supply and control swapped", swap(("U2", "4"), ("U2", "5"))),
    ("Microphone's switch", "pull-down missing", rewire("R4", "1", "FAULT")),
    ("Wires to the kit", "header turned round", lambda d: d.pcb.pads.update({("J1", i): d.pcb.pads[("J1", j)] for i, j in (("1", "5"), ("5", "1"), ("2", "4"), ("4", "2"))})),
    ("Wires to the kit", "two labels exchanged", lambda d: d.labels.update(A2=d.labels["A3"], A3=d.labels["A2"])),
    ("Wires to the kit", "program and board disagree", lambda d: setattr(d, "program", d.program.replace("NRF_GPIO_PIN_MAP(0, 6)", "NRF_GPIO_PIN_MAP(0, 26)"))),
    ("Wires to the kit", "clock left floating", rewire("R5", "1", "FAULT")),
    ("Solder pads are where the datasheets want them", "the microphone's pads drawn from below", lambda d: d.lands["MK1"].update({"1": (0.425, 0.675), "4": (-0.425, 0.675), "2": (0.425, -0.675), "3": (-0.425, -0.675)})),
    ("Solder pads are where the datasheets want them", "a sensor with five pads", lambda d: d.lands["U1"].pop("6")),
    ("Printed marks show pin 1", "the microphone's mark at the corner beside its supply pin", lambda d: d.marks.update(MK1=[(1.62, 2.12)])),
    ("Printed marks show pin 1", "no mark at the sensor", lambda d: d.marks.update(U1=[])),
    ("Land patterns are the card's", "a sensor's pad changed on one side only", lambda d: d.pads.update({"Goertek_LGA-6_3.5x2.65mm_SDV01-003": d.pads["Goertek_LGA-6_3.5x2.65mm_SDV01-003"].replace("1.104 0.884", "1.204 0.884")})),
    ("Room for the assembly machine", "sensor 0.1 mm nearer to the edge", lambda d: d.bodies.update(U1=[(x, y - 0.1) for x, y in d.bodies["U1"]])),
    ("Underside is flat and covered", "a part on the underside", lambda d: d.pcb.at.update(C1=(1.0, 1.0, 0.0, "B.Cu"))),
    ("Underside is flat and covered", "header with pins through the board", lambda d: d.pad_kinds.add("thru_hole")),
    ("Sensor sits on the steel", "sensor 4 mm further in", move("U1", 0, 4)),
    ("No hole beside a solder pad", "a hole in the sensor's data pad", lambda d: d.pcb.vias.append(("PDM_DATA", *d.pcb.pads[("U1", "3")][0][:2], 0.6))),
    ("Order files are complete", "a capacitor missing from the parts list", lambda d: d.bom.pop()),
    ("Order files are complete", "one part turned", lambda d: d.pnp[-1].update(Rotation="90.0")),
    ("Parts can be bought", "the card's former microphone, which is no longer made", lambda d: next(r for r in d.bom if r["Designator"] == "MK1").update(MPN="MP34DT06JTR")),
    ("Parts can be bought", "a part that nobody has looked up", lambda d: next(r for r in d.bom if r["Designator"] == "U2").update(MPN="SN74LVC1G66DCKR")),
    ("Instructions name every part", "wrong order code", lambda d: setattr(d, "page", d.page.replace("4090-SDV01-003CT-ND", "4090-SDV01-003DKR-ND"))),
    ("Instructions name every part", "a resistor left out", lambda d: setattr(d, "page", d.page.replace("R4", "").replace("R5", ""))),
    ("Ready-made program belongs to its source", "source changed after the program was compiled", lambda d: d.built["made_from"].update(sha256="0" * 64)),
    ("Ready-made program belongs to its source", "another file in its place", lambda d: setattr(d, "hex", d.hex[:-20])),
    ("Order files are complete", "old Gerbers in the zip", lambda d: d.zip.update({f"{STEM}-F_Cu.gtl": "old"})),
]


def kicad(folder: Path, tmp: Path) -> Dict[str, int]:
    """KiCad's own checks on the files in a folder, and its Gerbers compared with the ones in the zip."""
    count = {**{f"schematic, {k}": v for k, v in card._erc(folder, STEM, tmp / "erc.json").items()}, **{f"layout, {k}": v for k, v in card._drc(folder, STEM, tmp / "drc.json").items()}}
    out = tmp / "fresh"
    out.mkdir()
    pcb = str(folder / f"{STEM}.kicad_pcb")
    card.kicad(["pcb", "export", "gerbers", "--layers", "F.Cu,B.Cu,F.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts", "--subtract-soldermask", "-o", str(out), pcb])
    card.kicad(["pcb", "export", "drill", "--format", "excellon", "--excellon-separate-th", "--excellon-units", "mm", "-o", str(out) + "/", pcb])
    body = lambda t: [l for l in t.splitlines() if "CreationDate" not in l and not l.startswith((";", "G04 Created by"))]
    with zipfile.ZipFile(HERE / f"{STEM}_gerbers.zip") as z:
        kept = {n: body(z.read(n).decode()) for n in z.namelist() if not n.endswith(".gbrjob")}
    new = {f.name: body(f.read_text(encoding="utf-8")) for f in out.iterdir() if f.suffix != ".gbrjob"}
    count["order files that differ from the board"] = sum(kept.get(n) != new.get(n) for n in kept.keys() | new.keys())
    return count


def main() -> None:
    good, ok = Design(), True
    tests = {name: f for name, _, f in CHECKS}
    for name, source, f in CHECKS:
        problems = f(good)
        ok &= not problems
        print(f"{'WRONG' if problems else 'ok   '} {name}" + "".join(f"\n        {p}" for p in problems))
    caught = 0
    for name, story, plant in FAULTS:
        bad = copy.deepcopy(good)
        plant(bad)
        if tests[name](bad):
            caught += 1
        else:
            print(f"WRONG {name}: does not notice this fault: {story}")
    print(f"{caught} of {len(FAULTS)} planted faults noticed")
    ok &= caught == len(FAULTS) and {f[0] for f in FAULTS} == set(tests)
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        for sub in ("good", "bad"):
            (tmp / sub).mkdir()
        count = kicad(HERE, tmp / "good")
        ok &= not any(count.values())
        print(("WRONG" if any(count.values()) else "ok   ") + " KiCad, run again: " + json.dumps(count))
        faulty = tmp / "copy"
        shutil.copytree(HERE, faulty, ignore=shutil.ignore_patterns("exports", "*.py"))
        p = faulty / f"{STEM}.kicad_pcb"
        t = p.read_text(encoding="utf-8")
        (x, y), (u, v) = good.pcb.pads[("U1", "2")][0][:2], good.pcb.pads[("U1", "3")][0][:2]
        p.write_text(t[:t.rindex(")")] + f'\t(segment (start {x} {y}) (end {u} {v}) (width 0.2) (layer "F.Cu") (net "GND") (uuid "00000000-0000-4000-8000-00000000fa17"))\n)\n', encoding="utf-8")
        found = kicad(faulty, tmp / "bad")
        seen = found["layout, findings"] > 0 and found["order files that differ from the board"] > 0
        ok &= seen
        print(("ok   " if seen else "WRONG") + " KiCad notices a planted short circuit, and the order files no longer fit that board")
    print("passed" if ok else "FAILED")
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
