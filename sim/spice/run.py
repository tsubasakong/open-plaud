#!/usr/bin/env python3
# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["matplotlib", "numpy"]
# ///
"""Runs the two circuit simulations of Rev D in ngspice, checks them against their limits and draws the waveforms.

    uv run sim/spice/run.py

Microphone supply noise is calculated here from the makers' figures instead of simulated. Neither maker publishes a
usable model, and a made-up model would only give back the numbers put into it (Rev C's did exactly that).
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Dict, Tuple

import numpy as np

HERE = Path(__file__).resolve().parent
OUT = HERE / "exports"
sys.path.insert(0, str(HERE.parent.parent / "ecad"))
from revd import provenance  # noqa: E402

MADE_FROM = ("ecad/voxcard_main/voxcard_main_bom.csv", "sim/spice/buck_rails.cir", "sim/spice/i2c_rise.cir", "sim/spice/run.py")
INK, SOFT, LINE = "#1f2933", "#8a96a3", "#2a78d6"


def solve(deck: str) -> Tuple[Dict[str, float], Dict[str, np.ndarray]]:
    with tempfile.TemporaryDirectory() as td:
        raw = Path(td) / "out.raw"
        r = subprocess.run(["ngspice", "-b", "-r", str(raw), str(HERE / deck)], capture_output=True, text=True, cwd=td)
        if not raw.exists():
            raise SystemExit(f"ngspice failed on {deck}:\n{(r.stdout + r.stderr)[-1500:]}")
        head, _, body = raw.read_bytes().partition(b"Binary:\n")
        # A waveform file switches the .meas lines off, so the deck runs a second time for those.
        said = subprocess.run(["ngspice", "-b", str(HERE / deck)], capture_output=True, text=True, cwd=td).stdout
    names = [l.split()[1] for l in re.search(rb"Variables:\n(.*)", head, re.S).group(1).decode().splitlines() if l.strip()]
    data = np.frombuffer(body, float)[: len(body) // 8 // len(names) * len(names)].reshape(-1, len(names))
    got = {k: float(v) for k, v in re.findall(r"^(\w+)\s+=\s+([-\d.e+]+)", said, re.M)}
    if not got:
        raise SystemExit(f"no results from {deck}")
    return got, {n: data[:, i] for i, n in enumerate(names)}


def tidy(ax) -> None:
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.grid(axis="y", color="#e6eaee", lw=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(colors=INK, labelsize=9)


def draw(buck: Dict[str, np.ndarray], bus: Dict[str, np.ndarray], got: Dict[str, float]) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    t = (buck["time"] - 150e-6) * 1e6
    k = (t >= 0) & (t <= 1.4)
    fig, axes = plt.subplots(2, 2, figsize=(9.6, 4.8), dpi=160, sharex=True)
    for col, (name, node, coil) in enumerate((("1.8 V supply at 200 mA", "v(vdd1v8)", "i(l1)"), ("3.0 V supply at 200 mA", "v(vdd3v0)", "i(l2)"))):
        v = buck[node]
        axes[0, col].plot(t[k], (v[k] - v[k].mean()) * 1e3, color=LINE, lw=2)
        axes[0, col].set_title(f"{name}: ripple, mV", fontsize=10, loc="left", color=INK)
        axes[0, col].set_ylim(-3, 3)
        axes[1, col].plot(t[k], buck[coil][k] * 1e3, color=LINE, lw=2)
        axes[1, col].set_title("Current in the coil, mA", fontsize=10, loc="left", color=INK)
        axes[1, col].set_ylim(0, 300)
        axes[1, col].set_xlabel("microseconds", fontsize=9)
    for ax in axes.flat:
        tidy(ax)
    fig.suptitle("Switching supplies at full load (3.7 V battery, 3.6 MHz). Simulated, output stage only", fontsize=11, x=0.06, ha="left", color=INK)
    fig.tight_layout()
    fig.savefig(OUT / "buck_rails.png")
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(8.0, 3.4), dpi=160)
    t = bus["time"] * 1e9
    k = (t >= 60) & (t <= 1100)
    ax.plot(t[k] - 100, bus["v(sda)"][k], color=LINE, lw=2)
    for v, s in ((0.54, "30 %"), (1.26, "70 %")):
        ax.axhline(v, color=SOFT, lw=1, ls="--")
        ax.text(985, v + 0.03, s, fontsize=9, color=INK, ha="right")
    a, b = got["trig"] * 1e9 - 100, got["targ"] * 1e9 - 100
    ax.annotate("", xy=(a, 0.40), xytext=(b, 0.40), arrowprops={"arrowstyle": "<->", "color": INK, "lw": 1})
    ax.text(b + 12, 0.36, f"{b - a:.0f} ns (limit 300 ns)", fontsize=10, color=INK)
    ax.set(xlabel="nanoseconds after the chip lets go of the line", xlim=(-40, 1000), ylim=(0, 1.9))
    ax.set_title("Shared two-wire bus: how fast the line rises, volts. Simulated", fontsize=11, loc="left", color=INK)
    tidy(ax)
    fig.tight_layout()
    fig.savefig(OUT / "i2c_rise.png")


def microphone_noise() -> Dict[str, float]:
    """Worst case: the 3.0 V supply in its low-power mode, 50 mV peak to peak (Nordic), falling in the band that the
    regulator suppresses by 75 dB (TPS7A20, 10-100 kHz at 20 mA). The microphone (SPK0641HT4H-1) turns 100 mV peak to peak
    on its supply into at most -90 dBFS, and its own noise is 64.5 dB below a 94 dB tone, which is itself 26 dB below full
    scale."""
    at_mic = 50e-3 * 10 ** (-75 / 20)
    return {"ripple reaching the microphones, uV peak to peak": round(at_mic * 1e6, 1), "in the recording, dBFS": round(-90 + 20 * np.log10(at_mic / 0.1)), "the microphone's own noise, dBFS": -26 - 64.5}


def main() -> None:
    (buck, wave), (bus, line) = solve("buck_rails.cir"), solve("i2c_rise.cir")
    raw = subprocess.run(["ngspice", "-b", str(HERE / "i2c_rise.cir")], capture_output=True, text=True).stdout
    times = dict(re.findall(r"(targ|trig)=\s*([\d.e+-]+)", raw))
    mic = microphone_noise()
    tests = {
        "1.8 V supply: ripple under 10 mV": buck["v18_pp"] < 10e-3, "1.8 V supply: average within 2 %": abs(buck["v18_avg"] / 1.8 - 1) < 0.02,
        "3.0 V supply: ripple under 10 mV": buck["v30_pp"] < 10e-3, "3.0 V supply: average within 2 %": abs(buck["v30_avg"] / 3.0 - 1) < 0.02,
        "coils peak below half of 1.7 A, the lowest rating any seller lists": max(buck["i1_max"], buck["i2_max"]) < 0.85, "bus rises within 300 ns": bus["t_rise"] < 300e-9,
        "supply noise at least 20 dB below the microphone's own": mic["in the recording, dBFS"] <= mic["the microphone's own noise, dBFS"] - 20}
    OUT.mkdir(exist_ok=True)
    draw(wave, line, {k: float(v) for k, v in times.items()})
    res = {"1.8 V ripple, mV": round(buck["v18_pp"] * 1e3, 2), "1.8 V coil peak, mA": round(buck["i1_max"] * 1e3), "3.0 V ripple, mV": round(buck["v30_pp"] * 1e3, 2), "3.0 V coil peak, mA": round(buck["i2_max"] * 1e3), "bus rise time, ns": round(bus["t_rise"] * 1e9), **mic}
    (OUT / "results.json").write_text(json.dumps({"revision": "D", "made_from": provenance.made_from(MADE_FROM), "results": res, "tests": {k: bool(v) for k, v in tests.items()}}, indent=2) + "\n", encoding="utf-8")
    for k, v in res.items():
        print(f"{k:52s} {v}")
    for k, v in tests.items():
        print("ok   " if v else "WRONG", k)
    raise SystemExit(0 if all(tests.values()) else 1)


if __name__ == "__main__":
    main()
