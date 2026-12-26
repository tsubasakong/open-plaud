"""Draws a KiCad schematic from a Circuit, using library symbols with real pin types."""
from __future__ import annotations

import uuid
from pathlib import Path
from typing import Dict, List, Tuple

from . import symbols
from .circuits import Circuit
from .parts import Part
from .sexp import Q, dump

G = 1.27
SCH_VERSION = "20260306"


def _uid(*parts: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "voxcard-revd/" + "/".join(parts)))


def _n(v: float) -> str:
    return f"{round(v, 4):g}"


def _font(size: float = 1.27, *just: str, bold: bool = False) -> list:
    f = ["font", ["size", _n(size), _n(size)]]
    if bold:
        f.append(["bold", "yes"])
    e = ["effects", f]
    if just:
        e.append(["justify", *just])
    return e


def write(circ: Circuit, parts: Dict[str, Part], lib: str, syms: Dict[str, list], path: Path, rev: str, date: str, paper: str = "A2") -> Dict[str, dict]:
    """Returns {ref: {"uuid", "part"}} so the board can be tied to the same symbols."""
    root = _uid(circ.title, "root")
    body: List[list] = []
    used: Dict[str, list] = {}
    info: Dict[str, dict] = {}
    n_pwr = [0]

    def lib_id(key: str) -> str:
        s = syms[key]
        used[str(s[1])] = s
        return f"{lib}:{s[1]}"

    def instance(ref: str, key: str, x: float, y: float, value: str, props: List[Tuple[str, str]], in_bom: bool, on_board: bool,
                 dnp: bool, ref_at: Tuple[float, float, str], val_at: Tuple[float, float, str], hide_ref: bool = False) -> str:
        u = _uid(circ.title, ref)
        node = ["symbol", ["lib_id", Q(lib_id(key))], ["at", _n(x), _n(y), "0"], ["unit", "1"], ["exclude_from_sim", "no"],
                ["in_bom", "yes" if in_bom else "no"], ["on_board", "yes" if on_board else "no"], ["dnp", "yes" if dnp else "no"], ["uuid", Q(u)]]

        def prop(name: str, val: str, at: Tuple[float, float, str], hide: bool) -> list:
            p = ["property", Q(name), Q(val), ["at", _n(at[0]), _n(at[1]), "0"]]
            if hide:
                p.append(["hide", "yes"])
            p.append(_font(1.27, at[2]) if at[2] else _font())
            return p

        node.append(prop("Reference", ref, ref_at, hide_ref))
        node.append(prop("Value", value, val_at, False))
        for k, v in props:
            node.append(prop(k, v, (x, y, ""), True))
        for p in symbols.pins_of(syms[key]):
            node.append(["pin", Q(p["num"]), ["uuid", Q(_uid(circ.title, ref, p["num"]))]])
        node.append(["instances", ["project", Q(path.stem), ["path", Q("/" + root), ["reference", Q(ref)], ["unit", "1"]]]])
        body.append(node)
        return u

    def wire(x1: float, y1: float, x2: float, y2: float) -> None:
        body.append(["wire", ["pts", ["xy", _n(x1), _n(y1)], ["xy", _n(x2), _n(y2)]], ["stroke", ["width", "0"], ["type", "default"]],
                     ["uuid", Q(_uid(circ.title, "w", _n(x1), _n(y1), _n(x2), _n(y2)))]])

    def label(net: str, x: float, y: float, ang: int) -> None:
        just = {0: "left", 90: "left", 180: "right", 270: "right"}[ang]
        body.append(["global_label", Q(net), ["shape", "passive"], ["at", _n(x), _n(y), str(ang)], _font(1.27, just), ["uuid", Q(_uid(circ.title, "l", net, _n(x), _n(y)))]])

    def ground(x: float, y: float) -> None:
        n_pwr[0] += 1
        instance(f"#PWR{n_pwr[0]:03d}", "GND", x, y, "GND", [], False, True, False, (x, y + 6.35, ""), (x, y + 3.81, ""), True)

    for it in circ.items:
        part = parts[it.part]
        x, y = it.x * G * 2, it.y * G * 2
        pins = symbols.pins_of(syms[part.sym])
        ys = [y - p["y"] for p in pins] or [y]
        small = part.sym in ("C", "R", "L")
        if small:
            ref_at, val_at = (x + 1.6, y - 0.9, "left"), (x + 1.6, y + 1.1, "left")
        elif part.sym in ("TP", "MH", "FID", "NT", "TVS", "XTAL2", "XTAL4", "LED"):
            ref_at, val_at = (x, min(ys) - 6.0, ""), (x, min(ys) - 4.0, "")
        elif any(p["ang"] == 270 for p in pins):         # labels climb from the top pins, so the name goes beside them
            right = max(x + p["x"] for p in pins if p["ang"] == 270) + 3.0
            ref_at, val_at = (right, min(ys) - 0.6, "left"), (right, min(ys) + 1.4, "left")
        else:
            ref_at, val_at = (x, min(ys) - 9.0, ""), (x, min(ys) - 6.6, "")
        props = [("Footprint", f"{lib}:{part.fp}" if part.fp else ""), ("Datasheet", part.url), ("Description", part.desc),
                 ("Manufacturer", part.maker), ("MPN", part.mpn), ("MaxHeight", f"{part.h:g}")]
        if it.note:
            props.append(("Note", it.note))
        in_bom = bool(part.mpn)
        u = instance(it.ref, part.sym, x, y, part.value, props, in_bom, part.on_board, not part.fitted, ref_at, val_at)
        info[it.ref] = {"uuid": u, "part": part, "nets": it.nets, "note": it.note}

        known = {p["num"] for p in pins}
        unknown = set(it.nets) - known
        if unknown:
            raise ValueError(f"{it.ref}: no such pins {sorted(unknown)}")
        spots: Dict[Tuple[float, float], List[dict]] = {}
        for p in pins:
            spots.setdefault((round(x + p["x"], 3), round(y - p["y"], 3)), []).append(p)
        for (px, py), here in spots.items():
            named = {it.nets[p["num"]] for p in here if p["num"] in it.nets}
            unnamed = [p["num"] for p in here if p["num"] not in it.nets and p["type"] != "no_connect"]
            if len(named) > 1:
                raise ValueError(f"{it.ref}: stacked pins {[p['num'] for p in here]} given different nets {named}")
            if named and named != {None} and unnamed:
                raise ValueError(f"{it.ref}: pins {unnamed} share a spot with a connected pin but are not listed")
            if not named or named == {None}:
                if any(p["type"] != "no_connect" for p in here):
                    body.append(["no_connect", ["at", _n(px), _n(py)], ["uuid", Q(_uid(circ.title, "nc", it.ref, here[0]["num"]))]])
                continue
            net = named.pop()
            ang = here[0]["ang"]
            dx, dy, lab = {0: (-1, 0, 180), 180: (1, 0, 0), 270: (0, -1, 90), 90: (0, 1, 270)}[ang]
            run = 2.54
            ex, ey = px + dx * run, py + dy * run
            wire(px, py, ex, ey)
            if net == "GND" and dy == 1:
                ground(ex, ey)
            else:
                label(net, ex, ey, lab)

    fx, fy = 34 * G * 2, 187 * G * 2
    if circ.title == "VoxDock":
        fy = 90 * G * 2
    for i, net in enumerate(circ.flags):
        px = fx + i * 12.7
        instance(f"#FLG{i + 1:02d}", "PWR_FLAG", px, fy, "PWR_FLAG", [], False, True, False, (px, fy - 5, ""), (px, fy - 3.6, ""), True)
        wire(px, fy, px, fy + 2.54)
        label(net, px, fy + 2.54, 270)

    for x0, y0, x1, y1, text in circ.frames:
        a, b, c, d = (v * G * 2 for v in (x0, y0, x1, y1))
        body.append(["rectangle", ["start", _n(a), _n(b)], ["end", _n(c), _n(d)], ["stroke", ["width", "0.2"], ["type", "dash"]], ["fill", ["type", "none"]],
                     ["uuid", Q(_uid(circ.title, "f", text))]])
        body.append(["text", Q(text), ["exclude_from_sim", "no"], ["at", _n(a + 2), _n(b + 3.5), "0"], _font(2.2, "left", bold=True), ["uuid", Q(_uid(circ.title, "ft", text))]])
    for x, y, text in circ.notes:
        body.append(["text", Q(text.replace("\\n", "\n")), ["exclude_from_sim", "no"], ["at", _n(x * G * 2), _n(y * G * 2), "0"], _font(1.6, "left"), ["uuid", Q(_uid(circ.title, "n", text))]])

    lib_syms = ["lib_symbols"]
    for name, s in sorted(used.items()):
        c = list(s)
        c[1] = Q(f"{lib}:{name}")
        lib_syms.append(c)
    tree = ["kicad_sch", ["version", SCH_VERSION], ["generator", Q("voxcard_revd")], ["generator_version", Q("10.0")], ["uuid", Q(root)], ["paper", Q(paper)],
            ["title_block", ["title", Q(circ.title)], ["date", Q(date)], ["rev", Q(rev)], ["company", Q("VoxCard open hardware")]],
            lib_syms, *body, ["sheet_instances", ["path", Q("/"), ["page", Q("1")]]], ["embedded_fonts", "no"]]
    path.write_text(dump(tree) + "\n", encoding="utf-8")
    return info
