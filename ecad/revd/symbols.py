"""Builds the project symbol libraries with real electrical pin types.

Rev C drew every pin as "passive", which switches KiCad's electrical rules check off.
Here each pin carries the type its datasheet gives it, so ERC can actually fail.
Symbols KiCad already ships are copied from its own libraries; the rest are drawn here.
"""
from __future__ import annotations

import copy
from pathlib import Path
from typing import Dict, List, Tuple

from .sexp import Q, dump, kid, kids, parse, walk

KICAD_SHARE = Path("/Applications/KiCad/KiCad.app/Contents/SharedSupport")
SYM_VERSION = "20251024"

_cache: Dict[str, list] = {}


def _lib(name: str) -> list:
    if name not in _cache:
        _cache[name] = parse((KICAD_SHARE / "symbols" / f"{name}.kicad_sym").read_text(encoding="utf-8"))
    return _cache[name]


def from_kicad(lib: str, name: str, rename: str = "") -> list:
    """Copy a stock symbol, resolving `extends` so the result stands on its own."""
    tree = _lib(lib)
    src = next(s for s in kids(tree, "symbol") if s[1] == name)
    parent = kid(src, "extends")
    if parent is None:
        out = copy.deepcopy(src)
        base = name
    else:
        out = from_kicad(lib, str(parent[1]))
        base = str(parent[1])
        override = {p[1]: p for p in kids(src, "property")}
        for i, x in enumerate(out):
            if isinstance(x, list) and x[0] == "property" and x[1] in override:
                out[i] = copy.deepcopy(override.pop(x[1]))
        at = max(i for i, x in enumerate(out) if isinstance(x, list) and x[0] == "property") + 1
        out[at:at] = [copy.deepcopy(p) for p in override.values()]
    new = rename or name
    out[1] = Q(new)
    for unit in kids(out, "symbol"):
        unit[1] = Q(str(unit[1]).replace(base, new, 1))
    return out


def _prop(name: str, value: str, x: float, y: float, hide: bool = False) -> list:
    p = ["property", Q(name), Q(value), ["at", f"{x:g}", f"{y:g}", "0"]]
    if hide:
        p.append(["hide", "yes"])
    p.append(["effects", ["font", ["size", "1.27", "1.27"]]])
    return p


def _pin(num: str, name: str, ptype: str, x: float, y: float, ang: int, length: float = 2.54) -> list:
    f = lambda: ["effects", ["font", ["size", "1.27", "1.27"]]]
    return ["pin", ptype, "line", ["at", f"{x:g}", f"{y:g}", str(ang)], ["length", f"{length:g}"],
            ["name", Q(name), f()], ["number", Q(num), f()]]


PinSpec = Tuple[str, str, str]  # number, name, electrical type; ("", "", "") leaves a gap


def ic(name: str, ref: str, left: List[PinSpec], right: List[PinSpec], width: float,
       footprint: str, datasheet: str, descr: str) -> list:
    rows = max(len(left), len(right))
    top = 2.54 * ((rows - 1) // 2)
    half = width / 2
    box_t, box_b = top + 2.54, top - 2.54 * (rows - 1) - 2.54
    body = ["symbol", Q(f"{name}_0_1"),
            ["rectangle", ["start", f"{-half:g}", f"{box_t:g}"], ["end", f"{half:g}", f"{box_b:g}"],
             ["stroke", ["width", "0.254"], ["type", "default"]], ["fill", ["type", "background"]]]]
    pins = ["symbol", Q(f"{name}_1_1")]
    for i, (num, pname, ptype) in enumerate(left):
        if num:
            pins.append(_pin(num, pname, ptype, -half - 2.54, top - 2.54 * i, 0))
    for i, (num, pname, ptype) in enumerate(right):
        if num:
            pins.append(_pin(num, pname, ptype, half + 2.54, top - 2.54 * i, 180))
    return ["symbol", Q(name), ["exclude_from_sim", "no"], ["in_bom", "yes"], ["on_board", "yes"],
            _prop("Reference", ref, -half, box_t + 1.27), _prop("Value", name, -half, box_b - 1.27),
            _prop("Footprint", footprint, 0, 0, True), _prop("Datasheet", datasheet, 0, 0, True),
            _prop("Description", descr, 0, 0, True), body, pins]


GAP: PinSpec = ("", "", "")


def npm1300() -> list:
    left = [("21", "VBUS", "power_in"), ("23", "CC1", "bidirectional"), ("24", "CC2", "bidirectional"), GAP,
            ("19", "VBAT", "power_in"), ("18", "NTC", "input"), GAP,
            ("12", "VDDIO", "power_in"), ("13", "SDA", "bidirectional"), ("14", "SCL", "input"), GAP,
            ("7", "GPIO0", "bidirectional"), ("8", "GPIO1", "bidirectional"), ("9", "GPIO2", "bidirectional"),
            ("10", "GPIO3", "bidirectional"), ("11", "GPIO4", "bidirectional"), GAP,
            ("15", "SHPHLD", "input"), ("17", "VSET1", "input"), ("16", "VSET2", "input")]
    right = [("20", "VSYS", "power_out"), ("4", "PVDD", "power_in"), ("22", "VBUSOUT", "power_out"), GAP,
             ("3", "SW1", "output"), ("1", "VOUT1", "input"), ("2", "PVSS1", "power_in"), GAP,
             ("5", "SW2", "output"), ("32", "VOUT2", "input"), ("6", "PVSS2", "power_in"), GAP,
             ("28", "LSIN1/VINLDO1", "passive"), ("29", "LSOUT1/VOUTLDO1", "passive"),
             ("30", "LSIN2/VINLDO2", "passive"), ("31", "LSOUT2/VOUTLDO2", "passive"), GAP,
             ("25", "LED0", "open_collector"), ("26", "LED1", "open_collector"), ("27", "LED2", "open_collector"),
             ("33", "AVSS", "power_in")]
    return ic("nPM1300-QEAA", "U", left, right, 35.56, "VoxCard:QFN-32-1EP_5x5mm_P0.5mm_EP3.6x3.6mm",
              "https://docs.nordicsemi.com/bundle/ps_npm1300", "Li-ion charger and dual buck power management IC, QFN-32")


def w25n04kw() -> list:
    left = [("1", "~{CS}", "input"), ("6", "CLK", "input"), ("5", "DI/IO0", "bidirectional"),
            ("2", "DO/IO1", "tri_state"), ("3", "~{WP}/IO2", "bidirectional"), ("7", "~{HOLD}/IO3", "bidirectional")]
    right = [("8", "VCC", "power_in"), GAP, GAP, GAP, ("4", "GND", "power_in"), ("9", "EP", "passive")]
    return ic("W25N04KWZEIR", "U", left, right, 22.86, "VoxCard:WSON-8-1EP_8x6mm_P1.27mm_EP3.4x4.3mm",
              "https://www.winbond.com/hq/product/code-storage-flash-memory/qspi-nand-flash/?partNo=W25N04KW",
              "4 Gbit SPI NAND flash, 1.8 V, WSON-8 8x6 mm")


def spk0641() -> list:
    left = [("2", "CLOCK", "input"), ("3", "SELECT", "input"), ("1", "DATA", "tri_state")]
    right = [("4", "VDD", "power_in"), ("5", "GND", "power_in"), ("6", "GND", "power_in"), ("7", "GND", "power_in"), ("8", "GND", "power_in")]
    return ic("SPK0641HT4H-1", "MK", left, right, 17.78, "VoxCard:Syntiant_LGA-8_3.0x4.0mm_SPK0641HT4H-1",
              "https://mm.digikey.com/Volume0/opasdata/d220001/medias/docus/8310/SPK0641HT4H-1.pdf", "PDM MEMS microphone, sound port on top")


def sdv01() -> list:
    """Pads as in datasheet 1.2. The preliminary datasheet 1.0 shows five pads, with clock and data the other way round."""
    left = [("2", "CLK", "input"), ("3", "DATA", "tri_state"), ("5", "L/R", "input")]
    right = [("1", "VDD", "power_in"), ("4", "GND", "power_in"), ("6", "GND", "power_in")]
    return ic("SDV01-003", "U", left, right, 17.78, "VoxCard:Goertek_LGA-6_3.5x2.65mm_SDV01-003",
              "https://mm.digikey.com/Volume0/opasdata/d220001/medias/docus/6255/SDV01_003.pdf",
              "Voice vibration sensor with PDM output, LGA-6 3.5x2.65 mm")


def lvc1g3157() -> list:
    left = [("4", "A", "passive"), GAP, ("6", "S", "input")]
    right = [("3", "B1", "passive"), ("1", "B2", "passive"), GAP, ("5", "VCC", "power_in"), ("2", "GND", "power_in")]
    return ic("SN74LVC1G3157DRLR", "U", left, right, 17.78, "VoxCard:SOT-563",
              "https://www.ti.com/lit/ds/symlink/sn74lvc1g3157.pdf", "Two-way analog switch, SOT-563")


def tps2552() -> list:
    left = [("1", "IN", "power_in"), ("3", "~{EN}", "input"), ("5", "ILIM", "input")]
    right = [("6", "OUT", "power_out"), ("4", "~{FAULT}", "open_collector"), ("2", "GND", "power_in")]
    return ic("TPS2552DBVR", "U", left, right, 17.78, "VoxDock:SOT-23-6",
              "https://www.ti.com/lit/ds/symlink/tps2553.pdf", "Adjustable current-limit USB power switch, SOT-23-6")


def antenna() -> list:
    s = ic("2450AT18D0100001E", "ANT", [("1", "FEED", "passive")],
           [("2", "GND", "passive"), ("3", "GND", "passive"), ("4", "GND", "passive")], 15.24,
           "VoxCard:Johanson_2450AT18D0100_4pad", "https://www.johansontechnology.com/datasheets/2450AT18D0100/2450AT18D0100.pdf",
           "2.4 GHz chip antenna, 3.2x1.6 mm, needs 4x6 mm copper clearance on every layer")
    return s


def card_contacts() -> list:
    """Four gold pads on the card that the dock's spring pins press on."""
    return ic("CARD_CONTACTS", "J", [], [("1", "VBUS", "power_out"), ("2", "D-", "bidirectional"),
              ("3", "D+", "bidirectional"), ("4", "GND", "passive")], 12.7,
              "VoxCard:POGO_Target_4P_2.54mm_Bottom", "", "Dock contact pads, hard gold, 2.54 mm pitch, on the board underside")


def battery_pads() -> list:
    return ic("BATT_MOTOR_PADS", "J", [], [("1", "BAT+", "power_out"), ("2", "NTC", "passive"), ("3", "BAT-", "passive"),
              GAP, ("4", "MOTOR+", "passive"), ("5", "MOTOR-", "passive")], 15.24,
              "VoxCard:PAD_5P_2.0mm", "", "Solder pads for the battery's three wires and the motor's two wires")


def battery_pack() -> list:
    return ic("LIPO_PACK_NTC", "BT", [("1", "+", "passive"), ("2", "NTC", "passive"), ("3", "-", "passive")], [], 12.7,
              "", "", "Protected lithium-polymer pack with a 10 k thermistor lead, wired to the solder pads")


def motor() -> list:
    return ic("COIN_MOTOR", "M", [("1", "+", "passive"), ("2", "-", "passive")], [], 12.7, "", "", "Coin vibration motor, wired to the solder pads")


def drv2605() -> list:
    s = from_kicad("Driver", "DRV2605LDGS")
    for p in walk(s, "property"):                # KiCad's filter only knows the TSSOP spelling of this package
        if str(p[1]) == "ki_fp_filters":
            p[2] = Q("*SOP*3x3mm?P0.5mm*")
    return s


def dock_pins() -> list:
    return ic("DOCK_PINS", "J", [("1", "VBUS", "passive"), ("2", "D-", "bidirectional"), ("3", "D+", "bidirectional"),
              ("4", "GND", "passive")], [], 12.7, "VoxDock:MillMax_0908_4P_2.54mm",
              "https://www.mill-max.com/products/datasheet/0908-1-15-20-75-14-11-0", "Four Mill-Max 0908-1 spring pins")


def nrf5340() -> list:
    s = from_kicad("MCU_Nordic", "nRF5340-QKxx", "nRF5340-QKAA")
    # The repeated VDD pins stay hidden and passive, stacked on the visible power input: KiCad
    # would otherwise join hidden power inputs to a global net called "VDD" behind our back.
    true_type = {"DCC": "power_out", "DCCD": "power_out", "DCCH": "power_out"}
    for p in walk(s, "pin"):
        num, nm = str(kid(p, "number")[1]), str(kid(p, "name")[1])
        if nm in true_type:
            p[1] = true_type[nm]
        elif num == "J31":
            # Nordic grounds the RF matching capacitor through this pin and into the die pad.
            p[1] = "passive"
            kid(p, "name")[1] = Q("VSS_PA")
            hide = kid(p, "hide")
            if hide is not None:
                p.remove(hide)
    return s


def sw_spdt_shielded() -> list:
    s = from_kicad("Switch", "SW_SPDT", "SW_SPDT_Shell")
    unit = next(u for u in kids(s, "symbol") if str(u[1]).endswith("_1_1"))
    unit.append(_pin("SH", "SH", "passive", 0, -5.08, 90))
    return s


MAIN: Dict[str, list] = {}
DOCK: Dict[str, list] = {}


def build() -> Tuple[Dict[str, list], Dict[str, list]]:
    if MAIN:
        return MAIN, DOCK
    shared = {
        "C": from_kicad("Device", "C_Small"), "R": from_kicad("Device", "R_Small_US"), "L": from_kicad("Device", "L_Small"),
        "GND": from_kicad("power", "GND"), "PWR_FLAG": from_kicad("power", "PWR_FLAG"),
        "TP": from_kicad("Connector", "TestPoint"), "MH": from_kicad("Mechanical", "MountingHole"),
    }
    MAIN.update(copy.deepcopy(shared))
    MAIN.update({
        "NRF": nrf5340(), "PMIC": npm1300(), "NAND": w25n04kw(), "MIC": spk0641(), "VIB": sdv01(), "CLKSW": lvc1g3157(), "ANT": antenna(),
        "J_CARD": card_contacts(), "J_BATT": battery_pads(), "SW_PUSH": from_kicad("Switch", "SW_Push"),
        "SW_SLIDE": sw_spdt_shielded(), "LDO": from_kicad("Regulator_Linear", "TPS7A20xxxDQN", "TPS7A2018PDQN"),
        "HAPTIC": drv2605(), "ESD_USB": from_kicad("Power_Protection", "USBLC6-2P6"),
        "TVS": from_kicad("Device", "D_TVS_Small"), "LED2": from_kicad("Device", "LED_Dual_AKKA"),
        "XTAL2": from_kicad("Device", "Crystal"), "XTAL4": from_kicad("Device", "Crystal_GND24"),
        "SWD": from_kicad("Connector", "Conn_ARM_SWD_TagConnect_TC2030-NL"), "NT": from_kicad("Device", "NetTie_2"),
        "FID": from_kicad("Mechanical", "Fiducial"), "PACK": battery_pack(), "MOTOR": motor(),
    })
    DOCK.update(copy.deepcopy(shared))
    DOCK.update({
        "USBC": from_kicad("Connector", "USB_C_Receptacle_USB2.0_16P"), "SWITCH": tps2552(), "PINS": dock_pins(),
        "ESD_USB": from_kicad("Power_Protection", "USBLC6-2SC6"), "TVS": from_kicad("Device", "D_TVS_Small"),
        "LED": from_kicad("Device", "LED_Small"), "FID": MAIN["FID"],
    })
    return MAIN, DOCK


def write_lib(symbols: Dict[str, list], path: Path) -> None:
    seen, body = set(), []
    for s in symbols.values():
        if s[1] not in seen:
            seen.add(s[1])
            body.append(s)
    tree = ["kicad_symbol_lib", ["version", SYM_VERSION], ["generator", Q("voxcard_revd")], ["generator_version", Q("10.0")]] + body
    path.write_text(dump(tree) + "\n", encoding="utf-8")


def pins_of(sym: list) -> List[dict]:
    out = []
    for unit in kids(sym, "symbol"):
        unit_no, style = str(unit[1]).rsplit("_", 2)[1:]
        if unit_no not in ("0", "1") or style not in ("0", "1"):
            continue
        for p in kids(unit, "pin"):
            at = kid(p, "at")
            out.append({"num": str(kid(p, "number")[1]), "name": str(kid(p, "name")[1]), "type": p[1],
                        "x": float(at[1]), "y": float(at[2]), "ang": int(float(at[3])) if len(at) > 3 else 0,
                        "len": float(kid(p, "length")[1])})
    return out
