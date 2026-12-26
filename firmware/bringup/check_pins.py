#!/usr/bin/env python3
"""Compares every pin in the card's devicetree with the Rev D netlist. Exits with status 1 if anything differs.

    python3 firmware/bringup/check_pins.py

The netlist says which net leaves the processor at each pin and which chip pins it ends at. The table FAR_END, typed in
by hand, says which chip pins each signal in the devicetree is meant for. The two must agree, and every processor pin
that is wired on the board must appear in the devicetree.

Each run then plants faults in copies of the devicetree: every pin is exchanged for every other pin, every line with
pins is left out, and every port is given another port's pins. A fault that goes unnoticed counts as a failure, so this
script cannot quietly stop working.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Dict, Iterator, List, Set, Tuple

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "ecad"))
from revd import sexp  # noqa: E402  (file reader only)

Pin = Tuple[int, int]  # port and number: P1.04 is (1, 4)

ALL_PINS = [(0, number) for number in range(32)] + [(1, number) for number in range(16)]
CRYSTAL = {(0, 0), (0, 1)}  # Y2. No line in the devicetree names its pins.
SERIES = ("R6", "R13")  # resistors in the middle of a wire

FAR_END = {
    "spi4 SPIM_SCK": "U3.CLK U4.CLK",
    "spi4 SPIM_MOSI": "U3.DI/IO0 U4.DI/IO0",
    "spi4 SPIM_MISO": "U3.DO/IO1 U4.DO/IO1",
    "spi4 cs-gpios 0": "U3.~{CS}",
    "spi4 cs-gpios 1": "U4.~{CS}",
    "spi2 SPIM_SCK": "U6.SCL/SPC",
    "spi2 SPIM_MOSI": "U6.SDA/SDI",
    "spi2 SPIM_MISO": "U6.SDO/SA0",
    "spi2 cs-gpios 0": "U6.~{CS}",
    "imu int1-gpios 0": "U6.INT1",
    "i2c1 TWIM_SDA": "U2.SDA U7.SDA",
    "i2c1 TWIM_SCL": "U2.SCL U7.SCL",
    "pmic host-int-gpios 0": "U2.GPIO?",  # the number comes from pmic-int-pin in the devicetree
    "haptic en-gpios 0": "U7.EN",
    "pdm0 PDM_CLK": "MK1.CLK MK2.CLK",
    "pdm0 PDM_DIN": "MK1.DOUT MK2.DOUT",
    "mic_supply enable-gpios 0": "U5.EN",
    "mode_slider gpios 0": "SW2.B D3.A1",  # D3 protects the wire against static
}


def read_netlist(path: Path) -> Tuple[Dict[Pin, str], Dict[str, Set[str]]]:
    """The net that leaves the processor at each port pin, and the other chip pins on each net."""
    leaves: Dict[Pin, str] = {}
    ends: Dict[str, Set[str]] = {}
    joined: Dict[str, List[str]] = {}
    for net in sexp.kids(sexp.kid(sexp.parse(path.read_text(encoding="utf-8")), "nets"), "net"):
        name = str(sexp.kid(net, "name")[1])
        if name.startswith("unconnected-"):
            continue
        ends[name] = set()
        for node in sexp.kids(net, "node"):
            ref, pad = str(sexp.kid(node, "ref")[1]), str(sexp.kid(node, "pin")[1])
            function = sexp.kid(node, "pinfunction")
            label = str(function[1]).removesuffix("_" + pad) if function else ""
            if ref == "U1":
                port = re.search(r"P(\d)\.(\d\d)$", label)
                if port:
                    leaves[int(port[1]), int(port[2])] = name
            elif ref in SERIES:
                joined.setdefault(ref, []).append(name)
            elif label:
                ends[name].add(f"{ref}.{label}")
    for one, other in joined.values():
        ends[one] = ends[other] = ends[one] | ends[other]
    return leaves, ends


HEADER = ("/dts-v1/;", "#include <nordic/nrf5340_cpuapp_qkaa.dtsi>", "#include <nordic/nrf5340_cpuapp_partition.dtsi>",
          '#include "voxcard_nrf5340_cpuapp-pinctrl.dtsi"')
ITEM = r"""(?:<[^<>;]*>|"[^"]*"|\[[^\[\];]*\]|&\w+)"""
PIECE = re.compile(rf"""(?:
      (?:&|(?P<label>\w+):\s*)?(?P<node>[\w,@/-]+)\s*\{{               # a node begins
    | (?P<end>\}}\s*;)                                                 # it ends
    | (?P<name>[\w,-]+)\s*(?:=\s*(?P<value>{ITEM}(?:\s*,\s*{ITEM})*)\s*)?;  # a property
    )\s*""", re.X)


def properties(text: str) -> Iterator[Tuple[str, str, str]]:
    """Every property as node, name and value. Stops at anything it cannot read."""
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    for line in HEADER:
        text = text.replace(line, "")
    text, at, nodes = text.strip(), 0, []
    while at < len(text):
        piece = PIECE.match(text, at)
        if not piece:
            raise SystemExit(f"Cannot read the devicetree from here on: {text[at:at + 60]!r}")
        at = piece.end()
        if piece["node"]:
            nodes.append(piece["label"] or piece["node"])
        elif piece["end"]:
            nodes.pop()
        else:
            # A port's pins stand in nameless groups, so the node above counts: spi4_default { group1 { psels = ...
            yield nodes[-2] if piece["name"] == "psels" else nodes[-1], piece["name"], piece["value"] or ""


def compare(text: str, leaves: Dict[Pin, str], ends: Dict[str, Set[str]]) -> Tuple[Dict[str, Pin], List[str]]:
    """The devicetree's pins, and everything about them that does not match the netlist."""
    gpios: Dict[str, Pin] = {}
    ports: Dict[str, Dict[str, Pin]] = {"default": {}, "sleep": {}}
    far_end, wrong = dict(FAR_END), []

    for node, name, value in properties(text):
        for index, (port, number) in enumerate(re.findall(r"&gpio(\d) (\d+)", value)):
            gpios[f"{node} {name} {index}"] = int(port), int(number)
        for function, port, number in re.findall(r"NRF_PSEL\((\w+), (\d), (\d+)\)", value):
            owner, state = node.rsplit("_", 1)
            ports[state][f"{owner} {function}"] = int(port), int(number)
        if name == "pmic-int-pin":
            far_end["pmic host-int-gpios 0"] = "U2.GPIO" + value.strip("<>")
        if name in ("pinctrl-0", "pinctrl-1"):
            right = f"<&{node}_{'default' if name == 'pinctrl-0' else 'sleep'}>"
            if value != right:
                wrong.append(f"{node} {name} is {value}, not {right}")

    pins = {**ports["default"], **gpios}
    for signal, pin in pins.items():
        found = ends.get(leaves.get(pin, ""), set())
        if found != set(far_end.get(signal, "").split()):
            wrong.append(f"{signal} is P{pin[0]}.{pin[1]:02}, which leads to {' '.join(sorted(found)) or 'nothing'}, "
                         f"not to {far_end.get(signal, 'anything in FAR_END')}")
    for signal in sorted(far_end.keys() - pins.keys()):
        wrong.append(f"{signal} is missing from the devicetree")
    for port, number in sorted(leaves.keys() - set(pins.values()) - CRYSTAL):
        wrong.append(f"P{port}.{number:02} is wired to {leaves[port, number]} but missing from the devicetree")
    if ports["sleep"] != ports["default"]:
        wrong.append("the sleep states list other pins than the default states")
    return pins, wrong


def faults(text: str) -> Iterator[Tuple[str, str]]:
    """Copies of the devicetree with one fault each."""
    def copy(spot: re.Match, new: str) -> Tuple[str, str]:
        return f"{' '.join(spot[0].split())} -> {new or 'left out'}", text[:spot.start()] + new + text[spot.end():]

    for spot in re.finditer(r"(&gpio|NRF_PSEL\(\w+, )(\d)(,? )(\d+)", text):
        for port, number in ALL_PINS:
            if (port, number) != (int(spot[2]), int(spot[4])):
                yield copy(spot, f"{spot[1]}{port}{spot[3]}{number}")
    for spot in re.finditer(r"pmic-int-pin = <(\d)>", text):
        for number in range(5):
            if number != int(spot[1]):
                yield copy(spot, f"pmic-int-pin = <{number}>")
    for spot in re.finditer(r"[\w-]+ = <(?:&gpio|NRF_PSEL)[^;]*;", text):
        yield copy(spot, "")
    states = re.findall(r"<(&\w+_(?:default|sleep))>", text)
    for spot in re.finditer(r"<(&\w+_(?:default|sleep))>", text):
        for other in states:
            if other != spot[1]:
                yield copy(spot, f"<{other}>")


def main() -> int:
    leaves, ends = read_netlist(ROOT / "ecad/voxcard_main/exports/voxcard_main.net")
    text = "\n".join(path.read_text(encoding="utf-8") for path in sorted((HERE / "boards/voxcard").glob("*.dts*")))
    pins, wrong = compare(text, leaves, ends)
    for signal, pin in sorted(pins.items(), key=lambda item: item[1]):
        net = leaves.get(pin, "")
        print(f"P{pin[0]}.{pin[1]:02}  {signal:26} {net:13} {' '.join(sorted(ends.get(net, ())))}")

    print()
    if wrong:
        for line in wrong:
            print("WRONG  " + line)
        print(f"{len(pins)} signals compared. No faults planted, because the original is already wrong.")
        return 1

    planted = list(faults(text))
    missed = [name for name, copy in planted if not compare(copy, leaves, ends)[1]]
    for name in missed:
        print("NOT NOTICED  " + name)
    print(f"All {len(pins)} signals match. {len(planted) - len(missed)} of {len(planted)} planted faults noticed.")
    return 1 if missed or not planted else 0


if __name__ == "__main__":
    sys.exit(main())
