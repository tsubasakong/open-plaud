"""The Rev D card as a block of small cells, each made of one material. Shared by the heat, bending and antenna runs.

All dimensions come from the CAD model (mcad/voxcard_assembly.py) and, through it, from the circuit board files, so a
simulation cannot drift away from the design. Round corners, chamfers and screw threads are squared off.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Dict, List, Sequence

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "mcad"))
import board_data  # noqa: E402
import voxcard_assembly as c  # noqa: E402
from revd import provenance  # noqa: E402

AIR, ALU, PLASTIC, BOARD, BATTERY, FOAM, PAD, CHIP, RUBBER, MAGNET, SCREW, MOTOR, CERAMIC = range(13)
NAMES = ["air", "aluminium", "plastic", "board", "battery", "foam", "thermal pad", "chip", "silicone", "magnet", "screw", "motor", "antenna"]
ANT = c.P["ANT1"]
CLEAR = (ANT.x - 2.0, ANT.x + 2.0, c.BOARD.outline[3] - 6.0, c.BOARD.outline[3])       # antenna's 4 x 6 mm without copper
# Heights at which something begins or ends. The heat and bending grids have a line at each.
LEVELS = [0, 0.25, c.FLOOR, 0.6, c.PCB_Z0, (c.PCB_Z0 + c.PCB_Z1) / 2, c.PCB_Z1, c.PCB_Z1 + c.WASHER_T, 2.4, 2.5, 2.8, c.TRAY_TOP, 3.15, c.CARD_THK]


def lines(marks: Sequence[float], step: float) -> np.ndarray:
    """Grid lines through every mark, no cell wider than `step`."""
    m = sorted({round(float(v), 4) for v in marks})
    out: List[float] = [m[0]]
    for a, b in zip(m[:-1], m[1:]):
        n = max(1, int(np.ceil((b - a) / step - 1e-6)))
        out += [a + (b - a) * i / n for i in range(1, n + 1)]
    return np.array(out)


def marks_xy(near: float = 0.3):
    """Edges the grid must hit. Edges closer than `near` to an earlier one are dropped, which avoids sliver cells."""
    x0, y0, x1, y1 = c.BOARD.outline
    sq = lambda d: d * np.sqrt(np.pi) / 4                    # half side of a square with the same area as a circle
    xs = [-c.CARD_LEN / 2, c.CARD_LEN / 2, -c.IN_X, c.IN_X, c.RIB_X0, c.RIB_X1, c.RF_X, c.RF_X - c.LAP, c.BAT_X - c.BAT_W / 2, c.BAT_X + c.BAT_W / 2, x0, x1, c.CROSS_RIB[2]]
    ys = [-c.CARD_WID / 2, c.CARD_WID / 2, -c.IN_Y, c.IN_Y, c.RF_Y, c.RF_Y - c.LAP, c.BAT_Y - c.BAT_H / 2, c.BAT_Y + c.BAT_H / 2, y0, y1, c.CROSS_RIB[0], c.CROSS_RIB[1], -c.WIRE_NOTCH_Y, c.WIRE_NOTCH_Y]
    for x, y in c.PILLARS + c.POSTS:
        xs += [x - sq(2.2), x + sq(2.2)]
        ys += [y - sq(2.2), y + sq(2.2)]
    def thin(v):
        keep: List[float] = []
        for a in v:
            if all(abs(a - b) >= near for b in keep):
                keep.append(a)
        return keep
    return thin(xs), thin(ys)


def paint(x: np.ndarray, y: np.ndarray, z: np.ndarray, metal_corner: bool = False) -> np.ndarray:
    """Material of every cell between the grid lines x, y, z. `metal_corner` puts Rev C's aluminium back at the antenna."""
    X, Y, Z = np.meshgrid((x[1:] + x[:-1]) / 2, (y[1:] + y[:-1]) / 2, (z[1:] + z[:-1]) / 2, indexing="ij", sparse=True)
    m = np.zeros((len(x) - 1, len(y) - 1, len(z) - 1), np.int8)

    def box(mat: int, x0, x1, y0, y1, z0, z1, only: int = -1) -> None:
        k = (X > x0) & (X < x1) & (Y > y0) & (Y < y1) & (Z > z0) & (Z < z1)
        m[k & (m == only) if only >= 0 else np.broadcast_to(k, m.shape)] = mat

    def rod(mat: int, cx, cy, d, z0, z1) -> None:             # a square bar of the same cross-section
        h = d * np.sqrt(np.pi) / 4
        box(mat, cx - h, cx + h, cy - h, cy + h, z0, z1)

    L, W, T = c.CARD_LEN / 2, c.CARD_WID / 2, c.CARD_THK
    box(ALU, -L, L, -W, W, 0, T)
    box(AIR, -c.IN_X, c.RIB_X0, -c.IN_Y, c.IN_Y, c.FLOOR, c.TRAY_TOP)
    box(AIR, c.RIB_X1, c.IN_X, -c.IN_Y, c.IN_Y, c.FLOOR, c.TRAY_TOP)
    box(AIR, c.RIB_X0, c.RIB_X1, -c.WIRE_NOTCH_Y, c.WIRE_NOTCH_Y, 0.90, c.TRAY_TOP)
    box(ALU, -c.IN_X, c.CROSS_RIB[2], c.CROSS_RIB[0], c.CROSS_RIB[1], c.FLOOR, c.TRAY_TOP)
    if not metal_corner:
        box(PLASTIC, c.RF_X, L, c.RF_Y, W, 0, T, only=ALU)
        lap = c.LAP_AL + c.TONGUE
        for x0, x1, y0, y1 in ((c.RF_X - c.LAP, c.RF_X, c.RF_Y - c.LAP, c.IN_Y), (c.RF_X, c.IN_X, c.RF_Y - c.LAP, c.RF_Y)):
            box(PLASTIC, x0, x1, y0, y1, c.LAP_AL, lap)
            box(PLASTIC, x0, x1, y0, y1, T - lap, T - c.LAP_AL)
    x0, y0, x1, y1 = c.BOARD.outline
    bx0, bx1, by0, by1 = c.BAT_X - c.BAT_W / 2, c.BAT_X + c.BAT_W / 2, c.BAT_Y - c.BAT_H / 2, c.BAT_Y + c.BAT_H / 2
    box(BATTERY, bx0, bx1, by0, by1, c.FLOOR, c.FLOOR + c.BAT_T)
    box(ALU, bx0, bx1, by0, by1, c.TRAY_TOP - c.LID_PAD, c.TRAY_TOP)
    box(FOAM, bx0 + 1, bx1 - 1, by0 + 1, by1 - 1, c.FLOOR + c.BAT_T, c.TRAY_TOP - c.LID_PAD)
    rod(MOTOR, c.MOTOR_X, c.MOTOR_Y, c.MOTOR_D, c.FLOOR, c.FLOOR + c.MOTOR_T)
    box(BOARD, x0, x1, y0, y1, c.PCB_Z0, c.PCB_Z1)
    for px, py in c.MAGNETS:
        box(AIR, px - 2.8, px + 2.8, y0, py + 2.5, c.PCB_Z0, c.PCB_Z1)
        rod(MAGNET, px, py, c.MAGNET_D, c.FLOOR, c.FLOOR + c.MAGNET_T)
    for p in c.P.values():
        if p.top and p.height >= 0.6 and p.ref != "J2":       # small resistors and capacitors change nothing here
            a0, b0, a1, b1 = p.box
            box(CERAMIC if p.ref == "ANT1" else CHIP, a0, a1, b0, b1, c.PCB_Z1, c.PCB_Z1 + p.height, only=AIR)
    u = c.PMIC
    box(PAD, u.x - 2.4, u.x + 2.4, u.y - 2.4, u.y + 2.4, c.PCB_Z1 + u.height, c.TRAY_TOP)
    box(PLASTIC, c.J1_X - 5.6, c.J1_X + 5.6, c.J1_Y - 1.9, c.J1_Y + 1.9, 0.0, c.PCB_Z0)
    box(RUBBER, c.J1_X - 5.0, c.J1_X + 5.0, c.J1_Y - 1.5, c.J1_Y + 1.5, c.PCB_Z1, c.TRAY_TOP)
    for px, py in c.PILLARS:
        rod(ALU, px, py, c.SHOULDER_D, c.FLOOR, c.PCB_Z0)
        rod(ALU, px, py, c.SHOULDER_D, c.PCB_Z1 + c.WASHER_T, c.TRAY_TOP)
        rod(RUBBER, px, py, c.SHOULDER_D, c.PCB_Z1, c.PCB_Z1 + c.WASHER_T)
        rod(ALU, px, py, c.PILLAR_D, c.FLOOR, c.PILLAR_TOP)
    for px, py in c.POSTS:
        rod(ALU, px, py, 3.2, c.FLOOR, c.TRAY_TOP)
    return m


def screws() -> List:
    return c.PILLARS + c.POSTS


def summary(x, y, z, m) -> Dict[str, float]:
    v = np.diff(x)[:, None, None] * np.diff(y)[None, :, None] * np.diff(z)[None, None, :]
    return {NAMES[k]: round(float(v[m == k].sum()), 1) for k in range(len(NAMES)) if (m == k).any()}


def made_from(*scripts: str) -> Dict:
    """What a result was made from: the card's files, this grid, and the scripts that solved it."""
    return provenance.made_from(board_data.CARD_FILES + ("sim/card_grid.py",) + scripts)
