#!/usr/bin/env python3
"""Independent check of Rev D. Exits with status 1 and "passed": false if anything is wrong.

    python3 scripts/check_rev_d.py                 wiring and layout facts, then deliberate faults (seconds)
    python3 scripts/check_rev_d.py --kicad         also re-runs KiCad's own checks and re-exports the Gerbers (about a minute)
    python3 scripts/check_rev_d.py --write         also writes docs/rev_d_quality_gate.json

Why it exists: Rev C passed every automatic check with a status LED wired backwards, because the checks compared
the design with itself. Here the facts are typed in again from the makers' datasheets (source next to each check)
and compared with what KiCad exported. Nothing is imported from circuits.py or parts.py.

Every check is then run against a copy of the design with one fault planted in it. A check that does not notice
its fault counts as a failure, so this script cannot quietly stop working.
"""
from __future__ import annotations

import argparse
import copy
import csv
import json
import math
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable, Dict, List, NamedTuple, Optional, Set, Tuple

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "ecad"))
from revd import provenance, sexp  # noqa: E402  (file reader and checksums only)

Pin = Tuple[str, str]
Point = Tuple[float, float]


# =================================================================================================
# Reading what KiCad wrote
# =================================================================================================
class Nets:
    def __init__(self, path: Path):
        tree = sexp.parse(path.read_text(encoding="utf-8"))
        self.value: Dict[str, str] = {}
        self.mpn: Dict[str, str] = {}
        self.height: Dict[str, float] = {}
        self.dnp: Set[str] = set()
        for c in sexp.kids(sexp.kid(tree, "components"), "comp"):
            ref = str(sexp.kid(c, "ref")[1])
            self.value[ref] = str(sexp.kid(c, "value")[1])
            fields = sexp.kid(c, "fields")
            for f in sexp.kids(fields, "field") if fields else []:
                name, text = str(sexp.kid(f, "name")[1]), str(f[-1]) if not isinstance(f[-1], list) else ""
                if name == "MPN":
                    self.mpn[ref] = text
                if name == "MaxHeight" and text:
                    self.height[ref] = float(text)
            if any(str(sexp.kid(p, "name")[1]) == "dnp" for p in sexp.kids(c, "property")):
                self.dnp.add(ref)
        self.net: Dict[Pin, str] = {}
        for n in sexp.kids(sexp.kid(tree, "nets"), "net"):
            name = str(sexp.kid(n, "name")[1])
            for node in sexp.kids(n, "node"):
                self.net[(str(sexp.kid(node, "ref")[1]), str(sexp.kid(node, "pin")[1]))] = name

    def of(self, ref: str, pin: str) -> str:
        n = self.net.get((ref, pin), "")
        return "" if n.startswith("unconnected-") else n

    def on(self, net: str) -> Set[Pin]:
        return {p for p, n in self.net.items() if n == net} if net else set()

    def refs(self, net: str) -> Set[str]:
        return {r for r, _ in self.on(net)}

    def between(self, a: str, b: str, kind: str) -> List[str]:
        """Fitted two-pin parts of one kind joining nets a and b."""
        return sorted(r for r in self.refs(a) & self.refs(b) if a != b and re.fullmatch(kind + r"\d+", r) and r not in self.dnp)

    def total(self, a: str, b: str, kind: str) -> float:
        return sum(amount(self.value[r]) for r in self.between(a, b, kind))


def amount(text: str) -> float:
    """'4.7uF 10V' -> 4.7e-06, '47k 1%' -> 47000."""
    m = re.match(r"\s*([\d.]+)\s*([pnumkMR]?)", text)
    return float(m.group(1)) * {"p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "k": 1e3, "M": 1e6}.get(m.group(2), 1.0) if m else 0.0


class Track(NamedTuple):
    net: str
    layer: str
    width: float
    a: Point
    b: Point

    @property
    def length(self) -> float:
        return math.dist(self.a, self.b)


class Layout:
    def __init__(self, path: Path):
        tree = sexp.parse(path.read_text(encoding="utf-8"))
        self.pads: Dict[Pin, List[Tuple[float, float, float, float, str]]] = {}
        self.at: Dict[str, Tuple[float, float, float, str]] = {}
        self.holes: List[Tuple[float, float, float]] = []
        for fp in sexp.kids(tree, "footprint"):
            ref = next(str(p[2]) for p in sexp.kids(fp, "property") if str(p[1]) == "Reference")
            at = sexp.kid(fp, "at")
            x, y, rot = float(at[1]), float(at[2]), float(at[3]) if len(at) > 3 else 0.0
            layer = str(sexp.kid(fp, "layer")[1])
            self.at[ref] = (x, y, rot, layer)
            c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
            for p in sexp.kids(fp, "pad"):
                a, z = sexp.kid(p, "at"), sexp.kid(p, "size")
                lx, ly, turn = float(a[1]), float(a[2]), float(a[3]) if len(a) > 3 else 0.0
                w, h = float(z[1]), float(z[2])
                if round(turn / 90) % 2:
                    w, h = h, w
                self.pads.setdefault((ref, str(p[1])), []).append((x + lx * c + ly * s, y - lx * s + ly * c, w, h, layer))
        self.tracks = [Track(str(sexp.kid(t, "net")[1]), str(sexp.kid(t, "layer")[1]), float(sexp.kid(t, "width")[1]),
                             (float(sexp.kid(t, "start")[1]), float(sexp.kid(t, "start")[2])), (float(sexp.kid(t, "end")[1]), float(sexp.kid(t, "end")[2])))
                       for t in sexp.kids(tree, "segment")]
        self.vias = [(str(sexp.kid(v, "net")[1]), float(sexp.kid(v, "at")[1]), float(sexp.kid(v, "at")[2]), float(sexp.kid(v, "size")[1])) for v in sexp.kids(tree, "via")]
        stack = {str(l[1]): l for l in sexp.kids(sexp.kid(sexp.kid(tree, "setup"), "stackup"), "layer")}
        self.copper_t, self.first_gap = float(sexp.kid(stack["F.Cu"], "thickness")[1]), float(sexp.kid(stack["dielectric 1"], "thickness")[1])
        self.epsilon = float(sexp.kid(stack["dielectric 1"], "epsilon_r")[1])
        self.fills: List[Tuple[str, str, List[Point]]] = []
        for z in sexp.kids(tree, "zone"):
            n = sexp.kid(z, "net")
            for f in sexp.kids(z, "filled_polygon"):
                self.fills.append((str(n[1]) if n else "", str(sexp.kid(f, "layer")[1]), [(float(q[1]), float(q[2])) for q in sexp.kids(sexp.kid(f, "pts"), "xy")]))

    def impedance(self, width: float) -> float:
        """Surface microstrip, IPC-2141 formula, from the layer stack in the board file. Good to a few ohm."""
        return 87 / math.sqrt(self.epsilon + 1.41) * math.log(5.98 * self.first_gap / (0.8 * width + self.copper_t))

    def gap(self, a: Pin, b: Pin) -> float:
        """Shortest centre-to-centre distance between two pads, mm."""
        return min(math.dist(p[:2], q[:2]) for p in self.pads[a] for q in self.pads[b])

    def covered(self, net: Optional[str], layer: str, y: float) -> List[Tuple[float, float]]:
        """Stretches of a horizontal line that lie on filled copper."""
        out = []
        for n, l, poly in self.fills:
            if l != layer or (net is not None and n != net):
                continue
            xs = []
            for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
                if (y1 > y) != (y2 > y):
                    xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            out += list(zip(xs[::2], xs[1::2]))
        return out


def to_buy(sheet: Path) -> Set[str]:
    """Every part the schematic says to buy, including the battery and motor, which KiCad leaves out of the netlist."""
    out = set()
    for s in sexp.kids(sexp.parse(sheet.read_text(encoding="utf-8")), "symbol"):
        ref = next(str(p[2]) for p in sexp.kids(s, "property") if str(p[1]) == "Reference")
        if sexp.kid(s, "in_bom")[1] == "yes" and sexp.kid(s, "dnp")[1] == "no" and not ref.startswith("#"):
            out.add(ref)
    return out


class Design:
    def __init__(self) -> None:
        m, d = ROOT / "ecad/voxcard_main", ROOT / "ecad/voxdock"
        self.card, self.dock = Nets(m / "exports/voxcard_main.net"), Nets(d / "exports/voxdock.net")
        self.pcb, self.dock_pcb = Layout(m / "voxcard_main.kicad_pcb"), Layout(d / "voxdock.kicad_pcb")
        self.to_buy = to_buy(m / "voxcard_main.kicad_sch")
        self.bom = list(csv.DictReader((m / "voxcard_main_bom.csv").open(encoding="utf-8")))
        self.pnp = list(csv.DictReader((m / "voxcard_main_pnp.csv").open(encoding="utf-8")))


# =================================================================================================
# The checks. Each returns a list of problems in plain words.
# =================================================================================================
class Check(NamedTuple):
    name: str
    source: str
    test: Callable[[Design], List[str]]


CHECKS: List[Check] = []


def check(name: str, source: str = ""):
    def keep(f: Callable[[Design], List[str]]):
        CHECKS.append(Check(name, source, f))
        return f
    return keep


def expect(*pairs: Tuple[bool, str]) -> List[str]:
    return [text for ok, text in pairs if not ok]


NRF_VDD = "A19 B8 B28 E31 N31 AJ31 AL25 AL17 AL11 AL7 AL3 AG1 AC1 U1 L1 E1 C1".split()
NRF_GPIO = set("AH2 AJ1 AK2 AK4 AL5 AL13 AL15 AL19 AL21 AL23 AE1 AF2 AL9 AD2 AB2 V2 Y2 AE31".split())


@check("Status LED polarity", "Kingbright APHBM2012SURKCGKC: 1 red anode, 2 red cathode, 3 green cathode, 4 green anode")
def _(d):
    n = d.card
    return expect((n.of("D1", "1") == n.of("D1", "4") == n.of("U2", "20") != "", "LED anodes (pins 1 and 4) must sit on the power chip's VSYS"),
                  (n.of("D1", "2") == n.of("U2", "25") != "", "red cathode (pin 2) must go to the LED0 driver"),
                  (n.of("D1", "3") == n.of("U2", "26") != "", "green cathode (pin 3) must go to the LED1 driver"))


@check("Record button stays off the processor", "nPM1300: SHPHLD (pin 15) is pulled up to battery voltage inside the chip; nRF5340 pins allow VDD + 0.3 V")
def _(d):
    n = d.card
    net = n.of("U2", "15")
    other = {r for r in n.refs(net)} - {"U2", "SW1", "D2"}
    return expect((n.of("SW1", "1") == net or n.of("SW1", "2") == net, "the record button does not reach SHPHLD"), (not other, f"SHPHLD also reaches {sorted(other)}"),
                  ("GND" in (n.of("SW1", "1"), n.of("SW1", "2")), "the record button does not pull to ground"),
                  (any(r == "U1" and p in NRF_GPIO for r, p in n.on(n.of("U2", "10"))), "the power chip's interrupt does not reach the processor"))


@check("Flash on ordinary SPI", "Winbond W25N04KW: 1 /CS, 2 DO, 3 /WP, 4 GND, 5 DI, 6 CLK, 7 /HOLD, 8 VCC. The nRF5340's QSPI block only runs NOR flash")
def _(d):
    n, bad = d.card, []
    rail = n.of("U3", "8")
    for u in ("U3", "U4"):
        cs = n.of(u, "1")
        bad += expect((n.of(u, "8") == rail == n.of("U1", "A19") != "", f"{u} supply is not the processor's 1.8 V"), (n.of(u, "4") == n.of(u, "9") == "GND", f"{u} ground"),
                      (bool(n.between(cs, rail, "R")), f"{u} chip-select has no pull-up, so it floats while the processor starts"),
                      (all(n.of(u, p) == rail or n.between(n.of(u, p), rail, "R") for p in "37"), f"{u} /WP and /HOLD must be held high"),
                      (any(r == "U1" for r, _ in n.on(cs)), f"{u} chip-select does not reach the processor"))
    bad += expect((n.of("U3", "1") != n.of("U4", "1"), "both flash chips share one chip-select"), (all(n.of("U3", p) == n.of("U4", p) for p in "256"), "the flash chips are not on one bus"),
                  (n.of("U1", "AJ1") == n.of("U3", "5") and n.of("U1", "AK2") == n.of("U3", "2"), "data lines are not on the SPIM4 pins (P0.09, P0.10)"),
                  (n.of("U1", "AH2") == n.of("U3", "6") or bool(n.between(n.of("U1", "AH2"), n.of("U3", "6"), "R")), "clock is not on the SPIM4 pin (P0.08)"))
    return bad


@check("Processor supplies", "nRF5340 QKAA reference circuit, configuration 2")
def _(d):
    n = d.card
    v = n.of("U1", "A19")
    cap = lambda pin, lo, hi: lo <= n.total(n.of("U1", pin), "GND", "C") <= hi
    return expect((v != "" and all(n.of("U1", p) == v for p in NRF_VDD), "not every VDD pin is on the 1.8 V rail"), (n.of("U1", "EP") == n.of("U1", "J31") == "GND", "ground pins"),
                  (n.of("U1", "A27") == n.of("U1", "G31") != "", "DECR (A27) and DECRF (G31) must be joined: the radio has no supply otherwise"),
                  (cap("A13", 0.9e-6, 1.1e-6), "DECA needs 1.0 uF"), (cap("A23", 0.9e-7, 1.1e-7), "DECN needs 100 nF"), (cap("A15", 0.9e-6, 1.1e-6), "DECD needs 1.0 uF"),
                  (cap("A27", 1.0e-6, 1.01e-6), "DECR needs 1.0 uF plus 2.2 nF"), (cap("B6", 4.2e-6, 5.2e-6), "DECUSB needs 4.7 uF"), (cap("A5", 4.2e-6, 5.2e-6), "USB supply pin needs 4.7 uF"),
                  (abs(n.total(n.of("U1", "A21"), n.of("U1", "A27"), "L") - 10e-6) < 1e-7, "DCC needs 10 uH to DECR"), (abs(n.total(n.of("U1", "B10"), n.of("U1", "A15"), "L") - 10e-6) < 1e-7, "DCCD needs 10 uH to DECD"),
                  (abs(n.total(n.of("U1", "A5"), n.of("U2", "22"), "R") - 2.2) < 0.01, "2.2 ohm is missing between the power chip's VBUSOUT and the processor's USB supply"),
                  (n.of("U1", "J1") == "", "DCCH must stay open when VDDH runs from 1.8 V"), (n.total(v, "GND", "C") >= 2.8e-6, "too little capacitance on the 1.8 V rail at the processor"))


@check("Crystals", "nRF5340: 32 MHz load 8 pF, 32.768 kHz load 9 pF with the internal capacitors")
def _(d):
    n = d.card
    return expect(({n.of("Y1", "1"), n.of("Y1", "3")} == {n.of("U1", "C31"), n.of("U1", "B30")}, "32 MHz crystal is not on XC1/XC2"), (n.of("Y1", "2") == n.of("Y1", "4") == "GND", "32 MHz crystal can is not grounded"),
                  ({n.of("Y2", "1"), n.of("Y2", "2")} == {n.of("U1", "N1"), n.of("U1", "R1")}, "32 kHz crystal is not on XL1/XL2"),
                  (n.mpn["Y1"] == "ECS-320-8-37B-CKY-TR", "32 MHz order code is not the 8 pF, 10 ppm part"), (n.mpn["Y2"].endswith("-AC3"), "32 kHz order code is not the 9 pF part"),
                  (not n.between(n.of("U1", "C31"), "GND", "C") and not n.between(n.of("U1", "N1"), "GND", "C"), "external load capacitors would add to the internal ones"))


@check("Radio path", "nRF5340 configuration 2 and Johanson 2450AT18D0100: 0.7 pF shunt, 2.2 nH series, feed on pin 1, pins 2-4 ground")
def _(d):
    n = d.card
    ant, feed = n.of("U1", "L31"), n.of("ANT1", "1")
    mid = {x for r in n.refs(ant) if r.startswith("L") for p in "12" for x in [n.of(r, p)] if x != ant}
    path = any(m == feed or n.between(m, feed, "R") or n.between(m, feed, "L") for m in mid)
    return expect((0.6e-12 <= n.total(ant, "GND", "C") <= 0.8e-12, "0.7 pF at the antenna pin"), (any(abs(amount(n.value[r]) - 2.2e-9) < 1e-11 for r in n.refs(ant) if r.startswith("L")), "2.2 nH in series"),
                  (path, "the radio does not reach the antenna's feed pin"), (all(n.of("ANT1", p) == "GND" for p in "234"), "antenna pins 2, 3 and 4 must be grounded"))


@check("Power chip", "nPM1300 QEAA reference circuit, configuration 1; load-switch pins per configuration 3")
def _(d):
    n = d.card
    u = lambda p: n.of("U2", p)
    c = lambda p, q="GND": n.total(u(p), n.of("U2", q) if q.isdigit() else q, "C")
    return expect((u("4") == u("20") != "", "PVDD and VSYS must be joined"), (u("33") == "GND", "exposed pad"),
                  (c("20") + c("20", "2") + c("20", "6") >= 29e-6 and c("20", "2") >= 9e-6 and c("20", "6") >= 9e-6, "VSYS needs three 10 uF capacitors, one returning to each buck's own ground"),
                  (0.9e-6 <= c("21") <= 5e-6, "VBUS capacitor"), (c("19") >= 2e-6, "VBAT capacitor"), (c("22") >= 0.9e-6, "VBUSOUT capacitor"), (u("12") == u("1"), "VDDIO must be the 1.8 V rail"),
                  (all("25V" in n.value[r] for r in n.between(u("21"), "GND", "C")), "VBUS capacitor must be rated 25 V"),
                  (abs(n.total(u("3"), u("1"), "L") - 2.2e-6) < 1e-8 and abs(n.total(u("5"), u("32"), "L") - 2.2e-6) < 1e-8, "buck inductors must be 2.2 uH, from each switch pin to its own output"),
                  (c("1", "2") >= 9e-6 and c("32", "6") >= 9e-6, "each buck needs 10 uF back to its own ground"), (n.total(u("17"), "GND", "R") == 47e3, "VSET1 must be 47 k for 1.8 V"),
                  (n.total(u("16"), "GND", "R") == 150e3, "VSET2 must be 150 k for 3.0 V"), (all(u(p) == "GND" for p in ("28", "29", "30", "31")), "unused load-switch pins must be grounded"),
                  (u("1") == n.of("U1", "A19"), "the first buck does not feed the processor"), (u("18") == n.of("J2", "2") != "", "battery thermistor"), (u("19") == n.of("J2", "1") != "", "battery plus"))


@check("Microphones", "ST MP34DT06J: 1 Vdd, 2 LR, 3 CLK, 4 DOUT, 5 GND; TI TPS7A20 X2SON: 1 OUT, 2 GND, 3 EN, 4 IN")
def _(d):
    n = d.card
    rail = n.of("U5", "1")
    return expect((n.of("MK1", "1") == n.of("MK2", "1") == rail != "", "microphones are not on the regulator's output"), ({n.of("MK1", "2"), n.of("MK2", "2")} == {"GND", rail}, "one microphone must be left, the other right"),
                  (n.of("MK1", "3") == n.of("MK2", "3") == n.of("U1", "AD2") != "", "clock"), (n.of("MK1", "4") == n.of("MK2", "4") == n.of("U1", "AB2") != "", "data"),
                  (n.of("MK1", "5") == n.of("MK2", "5") == n.of("U5", "2") == "GND", "ground"), (n.of("U5", "4") == n.of("U2", "32") != "", "the regulator's input is not the 3.0 V rail"),
                  (n.total(rail, "GND", "C") >= 1e-6 and n.total(n.of("U5", "4"), "GND", "C") >= 1e-6, "the regulator needs 1 uF on each side"),
                  (bool(n.between(n.of("U5", "3"), "GND", "R")), "the regulator's enable floats while the processor starts"))


@check("USB data lines", "nRF5340: B2 D+, B4 D-. USB-C: A6/B6 D+, A7/B7 D-. ST USBLC6: 1/6 and 3/4 are pairs, 5 VBUS, 2 GND")
def _(d):
    n, k = d.card, d.dock
    return expect((n.of("U1", "B2") == n.of("J1", "3") != "", "card D+ is not on contact 3"), (n.of("U1", "B4") == n.of("J1", "2") != "", "card D- is not on contact 2"),
                  (k.of("J1", "A6") == k.of("J1", "B6") == k.of("J2", "3") != "", "dock D+ is not on pin 3"), (k.of("J1", "A7") == k.of("J1", "B7") == k.of("J2", "2") != "", "dock D- is not on pin 2"),
                  (n.of("J1", "1") == n.of("U2", "21") != "" and n.of("J1", "4") == "GND", "card power contacts"), (k.of("J2", "4") == "GND", "dock ground pin"),
                  (all({x.of(u, "1"), x.of(u, "3")} == {x.of(j, "2"), x.of(j, "3")} and x.of(u, "1") == x.of(u, "6") and x.of(u, "3") == x.of(u, "4") and x.of(u, "2") == "GND"
                       for x, u, j in ((n, "U8", "J1"), (k, "U1", "J2"))), "static protection is not across both data lines"))


@check("Motion sensor", "ST LSM6DSV16X: 1 SDO, 2/3 to GND or VDDIO, 4 INT1, 5 VDDIO, 6/7 GND, 8 VDD, 10 to VDDIO or open, 11 open, 12 CS, 13 SPC, 14 SDI")
def _(d):
    n = d.card
    v = n.of("U1", "A19")
    u1 = lambda p: any(r == "U1" for r, _ in n.on(n.of("U6", p)))
    return expect((n.of("U6", "5") == n.of("U6", "8") == v, "supplies"), (n.of("U6", "6") == n.of("U6", "7") == "GND", "ground"), (n.of("U6", "2") in ("GND", v) and n.of("U6", "3") in ("GND", v), "pins 2 and 3 float"),
                  (n.of("U6", "10") in ("", v) and n.of("U6", "11") == "", "auxiliary pins"), (all(u1(p) for p in ("1", "4", "12", "13", "14")), "a bus or interrupt line does not reach the processor"),
                  (len({n.of("U6", p) for p in ("1", "4", "12", "13", "14")}) == 5, "two sensor lines are shorted"))


@check("Motor driver", "TI DRV2605L VSSOP: 1 REG, 2 SCL, 3 SDA, 4 IN, 5 EN, 6 VDD/NC, 7 OUT+, 8 GND, 9 OUT-, 10 VDD")
def _(d):
    n = d.card
    return expect(({n.of("U7", "7"), n.of("U7", "9")} == {n.of("J2", "4"), n.of("J2", "5")} and n.of("J2", "4") != n.of("J2", "5"), "motor wire pads"), (n.of("U7", "8") == "GND", "ground"),
                  (n.total(n.of("U7", "1"), "GND", "C") >= 0.9e-6, "REG needs 1 uF"), (n.of("U7", "10") == n.of("U2", "32") != "", "supply"), (n.total(n.of("U7", "10"), "GND", "C") >= 0.9e-6, "supply capacitor"),
                  (bool(n.between(n.of("U7", "5"), "GND", "R")), "the driver's enable floats while the processor starts"), (n.of("U7", "3") == n.of("U1", "AE1") == n.of("U2", "13") != "", "SDA"), (n.of("U7", "2") == n.of("U1", "AF2") == n.of("U2", "14") != "", "SCL"))


@check("Shared two-wire bus", "I2C needs one pull-up per line, to a supply that is on whenever a chip on the bus is powered")
def _(d):
    n = d.card
    return expect(*((1e3 <= n.total(n.of("U2", p), n.of("U2", "1"), "R") <= 10e3, f"{w} needs one pull-up to the 1.8 V rail") for p, w in (("13", "SDA"), ("14", "SCL"))))


@check("Static-discharge parts", "every line a finger can reach needs a clamp: Nexperia PESD5V0U1UL, pin 2 anode to ground")
def _(d):
    n = d.card
    clamp = {n.of(r, "1") for r in n.value if re.fullmatch(r"D\d+", r) and n.mpn.get(r, "").startswith("PESD") and n.of(r, "2") == "GND"}
    return expect((n.of("U2", "15") in clamp, "record button has no clamp"), (n.of("SW2", "2") in clamp, "mode slider has no clamp"))


@check("Programming contacts", "Tag-Connect TC2030-NL with a Cortex cable: 1 VCC, 2 SWDIO, 3 nRESET, 4 SWCLK, 5 GND")
def _(d):
    n = d.card
    return expect((n.of("J3", "1") == n.of("U1", "A19") and n.of("J3", "5") == "GND", "power"), (n.of("J3", "2") == n.of("U1", "AA31") != "", "SWDIO"), (n.of("J3", "3") == n.of("U1", "AC31") != "", "reset"), (n.of("J3", "4") == n.of("U1", "W31") != "", "SWCLK"))


@check("Dock power", "USB-C sink: 5.1 k on each CC pin. Diodes AP2552W6: 1 IN, 2 GND, 3 EN active low, 4 FAULT, 5 ILIM, 6 OUT")
def _(d):
    k = d.dock
    vin = k.of("J1", "A4")
    return expect((all(k.total(k.of("J1", p), "GND", "R") == 5.1e3 for p in ("A5", "B5")) and k.of("J1", "A5") != k.of("J1", "B5"), "each CC pin needs its own 5.1 k to ground"),
                  (all(k.of("J1", p) == vin != "" for p in ("A9", "B4", "B9")), "port supply pins"), (k.of("U2", "1") == vin and k.of("U2", "6") == k.of("J2", "1") != "" and vin != k.of("J2", "1"), "the current limiter is not between the port and the pins"),
                  (k.of("U2", "2") == k.of("U2", "3") == "GND", "limiter ground and enable"), (40e3 <= k.total(k.of("U2", "5"), "GND", "R") <= 50e3, "limit resistor"),
                  (k.of("D1", "1") == vin and k.of("D1", "2") == "GND", "surge clamp"), (k.of("D2", "1") == "GND" and bool(k.between(k.of("D2", "2"), k.of("J2", "1"), "R")), "power LED"))


@check("Heights declared for the case", "tallest body in each maker's drawing, mm")
def _(d):
    tall = {"U1": 0.85, "U2": 0.90, "U3": 0.80, "U4": 0.80, "U5": 0.40, "U6": 0.86, "U7": 1.10, "U8": 0.62, "MK1": 1.10, "MK2": 1.10, "ANT1": 1.40, "L1": 1.00, "L2": 1.00, "L4": 1.00, "L5": 1.00, "D1": 0.45, "SW1": 1.55, "Y1": 0.50, "Y2": 0.60}
    return [f"{r} is declared {d.card.height.get(r, 0)} mm tall, the drawing allows {h}" for r, h in tall.items() if d.card.height.get(r, 0) < h - 1e-9]


@check("Parts can be ordered", "found discontinued or not sold during the Rev C review")
def _(d):
    gone = ("LIS25BA", "SSSA2120", "LQM18FN100M00D", "SKRPABE")
    have = {r for row in d.bom for r in row["RefDes"].split()}
    return [f"{row['RefDes']}: {row['MPN']} is no longer sold" for row in d.bom if row["MPN"].startswith(gone)] + \
        expect((have == d.to_buy, f"parts list and schematic differ: {sorted(have ^ d.to_buy)[:8]}"), ({"BT1", "M1"} <= have, "battery or motor missing from the parts list"), (all(row["MPN"] for row in d.bom), "a part has no order code"))


@check("Assembly file matches the board")
def _(d):
    bad = []
    for row in d.pnp:
        x, y, rot, layer = d.pcb.at[row["Designator"]]
        px, py = float(row["Mid X"].rstrip("m")), float(row["Mid Y"].rstrip("m"))
        if abs(px - x) > 0.002 or abs(py + y) > 0.002 or (float(row["Rotation"]) - rot) % 360 > 0.1 or (row["Layer"] == "Top") != (layer == "F.Cu"):
            bad.append(f"{row['Designator']} sits elsewhere in the assembly file")
    return bad + expect((sum(r.startswith("FID") for r in d.pcb.at) >= 3, "the assembly machine needs three alignment marks"))


@check("Capacitors close to their pins", "distances centre to centre. Buck, converter and radio pins: as tight as Nordic's layouts. Plain 1.8 V pins: own via to the 1.8 V plane, capacitor within 3.5 mm")
def _(d):
    n, b, bad = d.card, d.pcb, []

    def near(chip: str, pin: str, least: float, limit: float, back: str = "GND") -> None:
        net = n.of(chip, pin)
        found = [(b.gap((chip, pin), (r, p)), r) for r in n.between(net, back, "C") if amount(n.value[r]) >= least * 0.99 for p in "12" if n.of(r, p) == net]
        best = min(found, default=(99.0, "nothing"))
        if best[0] > limit:
            bad.append(f"{chip} pin {pin}: nearest {least * 1e6:g} uF is {best[1]} at {best[0]:.1f} mm, limit {limit}")

    near("U2", "4", 10e-6, 3.5, n.of("U2", "2"))
    near("U2", "4", 10e-6, 3.5, n.of("U2", "6"))
    for pin, least, limit in (("20", 10e-6, 5.0), ("19", 2.2e-6, 4.0), ("21", 1e-6, 4.0), ("22", 1e-6, 5.0), ("12", 1e-7, 4.0)):
        near("U2", pin, least, limit)
    for pin, least, limit in (("A13", 1e-6, 3.0), ("A15", 1e-6, 3.0), ("A23", 1e-7, 3.0), ("A27", 1e-6, 3.0), ("G31", 2.2e-9, 3.0), ("B6", 4.7e-6, 4.5), ("A5", 4.7e-6, 4.5), ("A19", 1e-6, 2.0), ("B8", 1e-6, 2.0)):
        near("U1", pin, least, limit)
    rail = n.of("U1", "A19")
    to_plane = lambda at, net: min((math.dist(at[:2], v[1:3]) for v in b.vias if v[0] == net), default=99.0)
    for pin in NRF_VDD:
        near("U1", pin, 1e-7, 3.5)
        drop = to_plane(b.pads[("U1", pin)][0], rail)
        if drop > 1.2:
            bad.append(f"U1 pin {pin}: nearest via to the 1.8 V plane is {drop:.1f} mm away")
    for r in n.between(rail, "GND", "C"):
        for q in "12":
            if to_plane(b.pads[(r, q)][0], n.of(r, q)) > 0.5:
                bad.append(f"{r} pad {q} has no via of its own to the {n.of(r, q)} plane")
    near("U5", "4", 1e-6, 3.0)
    near("U5", "1", 1e-6, 3.0)
    for u in ("U3", "U4"):
        near(u, "8", 1e-7, 4.0)
    for pin in ("5", "8"):
        near("U6", pin, 1e-7, 3.5)
    return bad


def run_length(b: Layout, net: str) -> float:
    return sum(t.length for t in b.tracks if t.net == net)


@check("Switching loops and crystal lines are short", "Nordic layout guidance; Rev C had 12.4 mm to the 32 MHz crystal and an 8.6 mm switch loop")
def _(d):
    n, b = d.card, d.pcb
    bad = []
    for ref, pin, limit in (("U2", "3", 5.0), ("U2", "5", 5.0)):
        net = n.of(ref, pin)
        far = min(b.gap((ref, pin), (r, p)) for r, p in n.on(net) if r.startswith("L"))
        if far > limit:
            bad.append(f"switch node {net}: inductor is {far:.1f} mm from the chip")
    for net, limit in ((n.of("U1", "C31"), 5.0), (n.of("U1", "B30"), 5.0), (n.of("U1", "N1"), 6.0), (n.of("U1", "R1"), 6.0)):
        if not 0.2 < run_length(b, net) <= limit:
            bad.append(f"{net}: {run_length(b, net):.1f} mm of track, limit {limit}")
    rf = [t for t in b.tracks if t.net in (n.of("U1", "L31"), n.of("ANT1", "1")) or t.net in {n.of("L6", "1"), n.of("L6", "2")}]
    for t in b.tracks:
        if t.net in (n.of("U1", "C31"), n.of("U1", "B30")):
            for u in rf:
                if t.layer == u.layer and segment_gap(t, u) < 0.5:
                    bad.append(f"{t.net} runs {segment_gap(t, u):.2f} mm from the antenna line")
    return sorted(set(bad))


def segment_gap(a: Track, b: Track) -> float:
    def reach(p: Point, t: Track) -> float:
        (x1, y1), (x2, y2) = t.a, t.b
        l2 = (x2 - x1) ** 2 + (y2 - y1) ** 2
        k = 0.0 if l2 == 0 else max(0.0, min(1.0, ((p[0] - x1) * (x2 - x1) + (p[1] - y1) * (y2 - y1)) / l2))
        return math.dist(p, (x1 + k * (x2 - x1), y1 + k * (y2 - y1)))
    return min(reach(a.a, b), reach(a.b, b), reach(b.a, a), reach(b.b, a)) - (a.width + b.width) / 2


FAST = ("NAND_SCK", "NAND_MOSI", "NAND_MISO", "IMU_SCK", "IMU_MOSI", "IMU_MISO", "PDM_CLK", "PDM_DATA", "USB_DP", "USB_DM")


@check("Fast lines change layer beside a ground via", "good practice for edges of a few nanoseconds: the return current needs its own way between the ground layers close by")
def _(d):
    bad = []
    for name, b, limit in (("card", d.pcb, 1.3), ("dock", d.dock_pcb, 1.6)):
        ground = [v[1:3] for v in b.vias if v[0] == "GND"]
        for net, x, y, _ in b.vias:
            far = min((math.dist((x, y), q) for q in ground), default=99.0)
            if net.startswith(FAST) and far > limit:
                bad.append(f"{name}: {net} changes layer {far:.1f} mm from the nearest ground via, limit {limit}")
    return bad


@check("Antenna line over solid ground", "50 ohm +/- 10 % by the IPC-2141 formula on the board's own layer stack, one layer, unbroken ground right below")
def _(d):
    n, b, bad = d.card, d.pcb, []
    nets = {n.of("U1", "L31"), n.of("L6", "1"), n.of("L6", "2"), n.of("ANT1", "1")}
    ax, ay = b.at["ANT1"][:2]
    line = [t for t in b.tracks if t.net in nets]
    if not line:
        return ["no antenna line found"]
    bad += expect((all(t.layer == "F.Cu" for t in line), "the antenna line changes layer"), (not any(v[0] in nets for v in b.vias), "there is a via in the antenna line"),
                  (all(45 <= b.impedance(t.width) <= 55 for t in line), "the antenna line is " + ", ".join(f"{z:.0f}" for z in sorted({round(b.impedance(t.width)) for t in line})) + " ohm instead of 50"), (sum(t.length for t in line) < 22.0, f"antenna line is {sum(t.length for t in line):.1f} mm long"))
    for t in line:
        for i in range(11):
            x, y = t.a[0] + (t.b[0] - t.a[0]) * i / 10, t.a[1] + (t.b[1] - t.a[1]) * i / 10
            if abs(x - ax) <= 2.05 and y <= 6.05:
                continue                                    # inside the antenna's own clearance there must be no ground
            if not any(lo <= x <= hi for lo, hi in b.covered("GND", "In1.Cu", y + 1e-5)):
                bad.append(f"no ground under the antenna line at {x:.1f}, {y:.1f}")
    return sorted(set(bad))[:4]


@check("Nothing but the antenna in its clearance", "Johanson 2450AT18D0100 rev 5.0: 4 x 6 mm free of copper on every layer, ground on both sides")
def _(d):
    n, b, bad = d.card, d.pcb, []
    ax, ay = b.at["ANT1"][:2]
    x0, x1, y0, y1 = ax - 1.98, ax + 1.98, 0.0, 5.98
    feed = n.of("ANT1", "1")

    def own_pad(net: str, x: float, y: float, width: float) -> bool:
        """The end of a track that lies on one of the antenna's own pads adds no copper."""
        return any(n.of("ANT1", p) == net and abs(x - px) <= w / 2 and abs(y - py) + width / 2 <= h / 2 for p in "1234" for px, py, w, h, _ in b.pads[("ANT1", p)])

    for t in b.tracks:
        steps = max(2, int(t.length / 0.05))
        for i in range(steps + 1):
            x, y = t.a[0] + (t.b[0] - t.a[0]) * i / steps, t.a[1] + (t.b[1] - t.a[1]) * i / steps
            if t.net != feed and x0 < x < x1 and y0 < y < y1 and not (t.layer == "F.Cu" and own_pad(t.net, x, y, t.width)):
                bad.append(f"track of {t.net} on {t.layer} inside the clearance")
                break
    bad += [f"via of {v[0]} inside the clearance" for v in b.vias if x0 < v[1] < x1 and y0 < v[2] < y1]
    for layer in ("F.Cu", "In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "B.Cu"):
        for i in range(30):
            y = y0 + 0.1 + i * 0.2
            if any(min(hi, x1) - max(lo, x0) > 0.0 for lo, hi in b.covered(None, layer, y)):
                bad.append(f"copper fill on {layer} inside the clearance")
                break
        for side, x in (("left", ax - 2.6), ("right", ax + 2.6)):
            if layer in ("In1.Cu", "In3.Cu") and not any(lo <= x <= hi for lo, hi in b.covered("GND", layer, 3.0)):
                bad.append(f"no ground {side} of the antenna on {layer}")
    return sorted(set(bad))


@check("Dock contacts are flat pads", "a via inside a contact pad leaves a dimple a spring pin wears through")
def _(d):
    out = []
    for i in "1234":
        for x, y, w, h, layer in d.pcb.pads[("J1", i)]:
            out += expect((layer == "B.Cu", f"contact {i} is on the wrong side"), (min(w, h) >= 1.4, f"contact {i} is too small"))
            out += [f"via in contact {i}" for v in d.pcb.vias if math.dist((x, y), (v[1], v[2])) < w / 2 + v[3] / 2]
    return out


@check("Dock pins land on the card's contacts", "both boards placed in the case's coordinates")
def _(d):
    bad = []
    for i in "1234":
        x, y = d.pcb.pads[("J1", i)][0][:2]
        u, v = d.dock_pcb.pads[("J2", i)][0][:2]
        off = math.dist((3.25 + x, 24.0 - y), (u - 10.5, -12.5 - v))
        if off > 0.05:
            bad.append(f"pin {i} is {off:.2f} mm off its contact")
    return bad


# =================================================================================================
# Deliberate faults: each must be caught by the named check
# =================================================================================================
def rewire(which: str, ref: str, pin: str, net: str) -> Callable[[Design], None]:
    def f(d: Design) -> None:
        assert (ref, pin) in getattr(d, which).net, (ref, pin)
        getattr(d, which).net[(ref, pin)] = net
    return f


def swap(which: str, a: Pin, b: Pin) -> Callable[[Design], None]:
    def f(d: Design) -> None:
        n = getattr(d, which).net
        n[a], n[b] = n[b], n[a]
    return f


def put(what: str, ref: str, value) -> Callable[[Design], None]:
    def f(d: Design) -> None:
        t = getattr(d.card, what)
        assert ref in t
        t[ref] = value
    return f


def move(ref: str, dx: float, dy: float) -> Callable[[Design], None]:
    def f(d: Design) -> None:
        for (r, p), pads in d.pcb.pads.items():
            if r == ref:
                d.pcb.pads[(r, p)] = [(x + dx, y + dy, w, h, l) for x, y, w, h, l in pads]
        x, y, r, l = d.pcb.at[ref]
        d.pcb.at[ref] = (x + dx, y + dy, r, l)
    return f


def both(*steps) -> Callable[[Design], None]:
    def f(d: Design) -> None:
        for s in steps:
            s(d)
    return f


FAULTS: List[Tuple[str, str, Callable[[Design], None]]] = [
    ("Status LED polarity", "LED wired backwards, as in Rev C", both(swap("card", ("D1", "1"), ("D1", "2")), swap("card", ("D1", "3"), ("D1", "4")))),
    ("Record button stays off the processor", "button also tied to a processor pin, as in Rev C", rewire("card", "U1", "AE31", "BTN_REC")),
    ("Flash on ordinary SPI", "chip-select pull-up missing", rewire("card", "R9", "2", "FAULT")),
    ("Flash on ordinary SPI", "/HOLD left floating", rewire("card", "U4", "7", "FAULT")),
    ("Processor supplies", "radio supply pin left open, as in Rev C", rewire("card", "U1", "G31", "FAULT")),
    ("Processor supplies", "DECA and DECN capacitors swapped, as in Rev C", both(put("value", "C12", "100nF"), put("value", "C14", "1uF 10V"))),
    ("Processor supplies", "USB supply resistor missing, as in Rev C", rewire("card", "R5", "1", "FAULT")),
    ("Crystals", "12.5 pF version of the 32 kHz crystal, as in Rev C", put("mpn", "Y2", "FC-12M 32.7680KA-A3")),
    ("Radio path", "antenna pins 1 and 2 swapped", swap("card", ("ANT1", "1"), ("ANT1", "2"))),
    ("Power chip", "one 10 uF on VSYS instead of three, as in Rev C", both(rewire("card", "C3", "1", "FAULT"), rewire("card", "C4", "1", "FAULT"))),
    ("Power chip", "load-switch pin left floating, as in Rev C", rewire("card", "U2", "29", "FAULT")),
    ("Power chip", "VSET resistors swapped", both(put("value", "R1", "150k 1%"), put("value", "R2", "47k 1%"))),
    ("Microphones", "both microphones on the same channel", rewire("card", "MK2", "2", "GND")),
    ("Microphones", "regulator input and output swapped", swap("card", ("U5", "1"), ("U5", "4"))),
    ("USB data lines", "D+ and D- crossed in the dock", swap("dock", ("J2", "2"), ("J2", "3"))),
    ("Motion sensor", "interrupt not connected", rewire("card", "U6", "4", "FAULT")),
    ("Motor driver", "enable pull-down missing", rewire("card", "R14", "1", "FAULT")),
    ("Shared two-wire bus", "no pull-up on SDA", rewire("card", "R3", "2", "FAULT")),
    ("Static-discharge parts", "clamp missing on the button", rewire("card", "D2", "1", "FAULT")),
    ("Programming contacts", "SWDIO and SWCLK crossed", swap("card", ("J3", "2"), ("J3", "4"))),
    ("Dock power", "one CC resistor missing", rewire("dock", "R2", "1", "FAULT")),
    ("Dock power", "current limiter bypassed", rewire("dock", "J2", "1", "VBUS_IN")),
    ("Heights declared for the case", "switch height typed too low", put("height", "SW1", 1.20)),
    ("Parts can be ordered", "discontinued sensor back on the list", lambda d: d.bom[0].update(MPN="LIS25BATR")),
    ("Parts can be ordered", "battery missing from the list, as in Rev C", lambda d: d.bom.__setitem__(slice(None), [r for r in d.bom if r["RefDes"] != "BT1"])),
    ("Assembly file matches the board", "one part shifted 1 mm", lambda d: d.pnp[3].update({"Mid X": f"{float(d.pnp[3]['Mid X'].rstrip('m')) + 1:.3f}mm"})),
    ("Capacitors close to their pins", "buck input capacitor 8 mm away, as in Rev C", move("C3", 8.0, 0.0)),
    ("Capacitors close to their pins", "a supply pin without its via to the 1.8 V plane",
     lambda d: d.pcb.vias.__setitem__(slice(None), [v for v in d.pcb.vias if math.dist(v[1:3], d.pcb.pads[("U1", "N31")][0][:2]) > 1.7])),
    ("Switching loops and crystal lines are short", "32 MHz line 12 mm long, as in Rev C", lambda d: d.pcb.tracks.append(Track("XC1", "In2.Cu", 0.1, (10.0, 5.0), (22.0, 5.0)))),
    ("Switching loops and crystal lines are short", "crystal line beside the antenna line, as in Rev C",
     lambda d: d.pcb.tracks.append(next(t._replace(net="XC1", a=(t.a[0] + 0.35, t.a[1]), b=(t.a[0] + 0.35, t.a[1] + 0.1)) for t in d.pcb.tracks if t.net == "RF_50R"))),
    ("Fast lines change layer beside a ground via", "no ground vias near the flash clock",
     lambda d: d.pcb.vias.__setitem__(slice(None), [v for v in d.pcb.vias if v[0] != "GND" or all(math.dist(v[1:3], q[1:3]) > 1.5 for q in d.pcb.vias if q[0] == "NAND_SCK")])),
    ("Antenna line over solid ground", "antenna line 0.19 mm wide, about 43 ohm", lambda d: d.pcb.tracks.__setitem__(slice(None), [t._replace(width=0.19) if t.net == "RF_50R" else t for t in d.pcb.tracks])),
    ("Antenna line over solid ground", "ground plane under the line removed", lambda d: d.pcb.fills.__setitem__(slice(None), [f for f in d.pcb.fills if f[1] != "In1.Cu"])),
    ("Nothing but the antenna in its clearance", "a track through the clearance", lambda d: d.pcb.tracks.append(Track("GND", "In3.Cu", 0.2, (29.0, 3.0), (34.0, 3.0)))),
    ("Nothing but the antenna in its clearance", "ground track running on past the antenna's pad", lambda d: d.pcb.tracks.append(Track("GND", "F.Cu", 0.5, (33.4, 1.85), (32.2, 1.85)))),
    ("Nothing but the antenna in its clearance", "ground poured under the antenna", lambda d: d.pcb.fills.append(("GND", "B.Cu", [(30.0, 1.0), (33.0, 1.0), (33.0, 5.0), (30.0, 5.0)]))),
    ("Dock contacts are flat pads", "a via in a contact", lambda d: d.pcb.vias.append(("GND", *d.pcb.pads[("J1", "4")][0][:2], 0.3))),
    ("Dock pins land on the card's contacts", "dock pins one position over", lambda d: d.dock_pcb.pads.update({("J2", i): [(p[0] + 2.54, *p[1:]) for p in d.dock_pcb.pads[("J2", i)]] for i in "1234"})),
]


def facts() -> Tuple[List[dict], List[dict]]:
    good = Design()
    rows = []
    for c in CHECKS:
        rows.append({"check": c.name, "source": c.source, "problems": c.test(good)})
    by_name = {c.name: c for c in CHECKS}
    seeded = []
    for name, story, plant in FAULTS:
        d = copy.deepcopy(good)
        plant(d)
        seeded.append({"fault": story, "check": name, "caught": bool(by_name[name].test(d))})
    untested = {c.name for c in CHECKS} - {f[0] for f in FAULTS}
    if untested:
        raise SystemExit(f"these checks have no planted fault: {sorted(untested)}")
    return rows, seeded


# =================================================================================================
# KiCad's own checks, run again on the files as they are now, and on faulty copies
# =================================================================================================
def kicad(args: List[str]) -> None:
    subprocess.run(["kicad-cli", *args], capture_output=True, text=True, check=False)


def _erc(folder: Path, stem: str, out: Path) -> Dict[str, int]:
    kicad(["sch", "erc", "--severity-all", "--format", "json", "-o", str(out), str(folder / f"{stem}.kicad_sch")])
    r = json.loads(out.read_text(encoding="utf-8"))
    return {"findings": sum(len(s["violations"]) for s in r["sheets"]), "switched off": len(r.get("ignored_checks", []))}


def _drc(folder: Path, stem: str, out: Path) -> Dict[str, int]:
    kicad(["pcb", "drc", "--schematic-parity", "--severity-all", "--format", "json", "-o", str(out), str(folder / f"{stem}.kicad_pcb")])
    r = json.loads(out.read_text(encoding="utf-8"))
    return {"findings": len(r["violations"]), "unconnected": len(r["unconnected_items"]), "differs from schematic": len(r["schematic_parity"]), "switched off": len(r.get("ignored_checks", []))}


def _copy(stem: str, to: Path) -> Path:
    src = ROOT / "ecad" / stem
    to.mkdir(parents=True)
    for f in src.iterdir():
        if f.suffix in (".kicad_sch", ".kicad_pcb", ".kicad_pro", ".kicad_sym") or f.name.endswith("lib-table"):
            (to / f.name).write_bytes(f.read_bytes())
        elif f.suffix == ".pretty":
            (to / f.name).mkdir()
            for m in f.iterdir():
                (to / f.name / m.name).write_bytes(m.read_bytes())
    return to


def _files_match(folder: Path, stem: str, tmp: Path) -> List[str]:
    """The saved Gerbers, drill files and netlist against what KiCad writes now for the board and schematic in `folder`."""
    exports = ROOT / "ecad" / stem / "exports"
    kept = exports / "gerbers"
    tmp.mkdir()
    copper = "F.Cu,In1.Cu,In2.Cu,In3.Cu,In4.Cu,B.Cu" if stem == "voxcard_main" else "F.Cu,B.Cu"
    pcb = str(folder / f"{stem}.kicad_pcb")
    kicad(["pcb", "export", "gerbers", "--layers", f"{copper},F.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts", "--subtract-soldermask", "-o", str(tmp), pcb])
    kicad(["pcb", "export", "drill", "--format", "excellon", "--excellon-separate-th", "--excellon-units", "mm", "-o", str(tmp) + "/", pcb])

    def body(p: Path) -> str:
        skip = ("(source ", "(date ") if p.suffix == ".net" else (";", "G04 Created by")
        return "\n".join(l for l in p.read_text(encoding="utf-8").splitlines() if "CreationDate" not in l and not l.strip().startswith(skip))
    names = {p.name for p in kept.iterdir() if p.suffix != ".gbrjob"}
    fresh = {p.name for p in tmp.iterdir() if p.suffix != ".gbrjob"}
    return [f"{stem}: {n} is missing or extra" for n in sorted(names ^ fresh)] + [f"{stem}: {n} is out of date" for n in sorted(names & fresh) if body(kept / n) != body(tmp / n)] + _netlist_matches(folder, stem, exports, tmp, body)


def _netlist_matches(folder: Path, stem: str, exports: Path, tmp: Path, body: Callable[[Path], str]) -> List[str]:
    fresh = tmp / f"{stem}.net"
    kicad(["sch", "export", "netlist", "--format", "kicadsexpr", "-o", str(fresh), str(folder / f"{stem}.kicad_sch")])
    return [] if body(fresh) == body(exports / fresh.name) else [f"{stem}: {fresh.name} is out of date"]


def _short(folder: Path, stem: str) -> None:
    """Plants a track that joins two nets."""
    p = folder / f"{stem}.kicad_pcb"
    t = p.read_text(encoding="utf-8")
    b = Layout(p)
    (x, y), (u, v) = b.pads[("U2", "20")][0][:2], b.pads[("U2", "19")][0][:2]
    cut = t.rindex(")")
    p.write_text(t[:cut] + f'\t(segment (start {x} {y}) (end {u} {v}) (width 0.1) (layer "F.Cu") (net "GND") (uuid "00000000-0000-4000-8000-00000000fa17"))\n)\n', encoding="utf-8")


def _two_supplies(folder: Path, stem: str) -> None:
    """Joins the microphone regulator's output to the first buck's output by renaming one label."""
    p = folder / f"{stem}.kicad_sch"
    t = p.read_text(encoding="utf-8")
    assert t.count('(global_label "AVDD_1V8"') > 2
    p.write_text(t.replace('(global_label "AVDD_1V8"', '(global_label "VSYS"'), encoding="utf-8")


def _lift_pin(folder: Path, stem: str) -> None:
    """Leaves one input pin with nothing on it."""
    p = folder / f"{stem}.kicad_sch"
    t = p.read_text(encoding="utf-8")
    p.write_text(t.replace('(global_label "NAND_CS1"', '(global_label "NAND_CS9"', 1), encoding="utf-8")


def rerun_kicad() -> Tuple[List[dict], List[dict]]:
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        jobs = {}
        with ThreadPoolExecutor(3) as pool:
            for stem in ("voxcard_main", "voxdock"):
                home = ROOT / "ecad" / stem
                jobs[f"{stem}: electrical check"] = pool.submit(_erc, home, stem, tmp / f"{stem}_e.json")
                jobs[f"{stem}: layout check"] = pool.submit(_drc, home, stem, tmp / f"{stem}_d.json")
                jobs[f"{stem}: factory files"] = pool.submit(_files_match, home, stem, tmp / f"{stem}_g")
            kinds = {_erc: "KiCad electrical check", _drc: "KiCad layout check", _files_match: "Factory files"}
            faults = {"two supplies joined together": (_two_supplies, _erc), "a flash select line cut": (_lift_pin, _erc), "a track shorting two pins": (_short, _drc),
                      "a track added after the factory files were made": (_short, _files_match), "a connection changed after the netlist was saved": (_lift_pin, _files_match)}
            planted = {}
            for i, (story, (plant, look)) in enumerate(faults.items()):
                f = _copy("voxcard_main", tmp / f"fault{i}")
                plant(f, "voxcard_main")
                planted[story] = (pool.submit(look, f, "voxcard_main", tmp / f"fault{i}.json"), kinds[look])
        rows = []
        for name, j in jobs.items():
            r = j.result()
            rows.append({"check": name, "source": "KiCad, run on the files as they are now", "problems": r if isinstance(r, list) else [f"{v} {k}" for k, v in r.items() if v]})
        seeded = [{"fault": s, "check": k, "caught": bool(j.result()["findings"] if isinstance(j.result(), dict) else j.result())} for s, (j, k) in planted.items()]
    return rows, seeded


GATE_FILES = ("ecad/voxcard_main/voxcard_main.kicad_pcb", "ecad/voxdock/voxdock.kicad_pcb", "ecad/voxcard_main/voxcard_main.kicad_sch", "ecad/voxdock/voxdock.kicad_sch", "ecad/voxcard_main/exports/voxcard_main.net",
              "ecad/voxdock/exports/voxdock.net", "ecad/voxcard_main/voxcard_main_bom.csv", "ecad/voxcard_main/voxcard_main_pnp.csv", "docs/rev_d_fit_check.json", "scripts/check_rev_d.py")


def case_result() -> List[dict]:
    """mcad/fit_check.py needs a CAD library, so its saved result is used, but only if it was made from these exact files."""
    p = ROOT / "docs/rev_d_fit_check.json"
    if not p.exists():
        return [{"check": "Case and dock fit", "source": "mcad/fit_check.py", "problems": ["not run yet: uv run mcad/fit_check.py --json docs/rev_d_fit_check.json"]}]
    r = json.loads(p.read_text(encoding="utf-8"))
    bad = list(r["problems"]) + [f"planted fault not caught: {f['fault']}" for f in r["planted_faults"] if not f["caught"]]
    if not provenance.is_current(r):
        bad.append("the saved fit check was made from older files. Run: uv run mcad/fit_check.py --json docs/rev_d_fit_check.json")
    return [{"check": "Case and dock fit", "source": "mcad/fit_check.py, solid models with every part at its tallest", "problems": bad}]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--kicad", action="store_true", help="re-run KiCad's checks and compare the Gerbers")
    ap.add_argument("--write", action="store_true", help="write docs/rev_d_quality_gate.json")
    a = ap.parse_args()
    rows, seeded = facts()
    rows += case_result()
    if a.kicad:
        r2, s2 = rerun_kicad()
        rows, seeded = rows + r2, seeded + s2
    for r in rows:
        print(("ok    " if not r["problems"] else "WRONG ") + r["check"])
        for p in r["problems"]:
            print("        " + p)
    missed = [s for s in seeded if not s["caught"]]
    print(f"\n{sum(not r['problems'] for r in rows)} of {len(rows)} checks pass; {len(seeded) - len(missed)} of {len(seeded)} planted faults caught")
    for s in missed:
        print(f"  NOT CAUGHT: {s['fault']} ({s['check']})")
    passed = not missed and all(not r["problems"] for r in rows)
    if a.write:
        if not a.kicad:
            raise SystemExit("--write needs --kicad, so the saved result covers everything")
        out = {"revision": "D", "passed": passed, "made_from": provenance.made_from(GATE_FILES), "checks": rows, "planted_faults": seeded,
               "not_covered": ["No board has been built. Radio range, battery life, sound quality and charging are unmeasured.", "The slide switch's height comes from a distributor listing, not a drawing.",
                               "There is no product firmware. The test program in firmware/bringup has never run on a board."]}
        (ROOT / "docs/rev_d_quality_gate.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
        print("wrote docs/rev_d_quality_gate.json, passed:", passed)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
