#!/usr/bin/env python3
# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["matplotlib", "numpy"]
# ///
"""Can the card's vibration sensor pick up a phone call? An estimate. Nobody has tried it.

    uv run sim/phone_call/pickup.py

While a phone's earpiece speaks, the phone shakes a little, and a card on its back shakes with it. The script compares that
shaking with the sensor's own noise, both in mg, thousandths of the pull of gravity:

1. What the sensor needs, so that the caller stands out from its noise. The measure is the speech intelligibility index of
   ANSI S3.5-1997. The limit for it comes from trial runs that are not in this repository: computer voices read two
   messages, the noise of four different sensors was added, and a speech recogniser (Whisper large-v3-turbo) wrote down
   what it heard. It got 15 % of the words wrong at an index between 0.28 and 0.35.
2. What the phone delivers. Nobody publishes that, so it is worked out: from the loudness at the ear, from the air that has
   to move for it, which the ITU has measured on people, and from the weight of what moves. Every input is a range, and
   200,000 random draws turn the ranges into a spread.

Some earpieces are closed at the back. Others breathe into the phone, where the air pushes on the back cover as well.
Which phone does what is rarely published, so both kinds are calculated. How much of the air gets under the cover is a
guess, and a very wide one.

All that holds for a quiet place, and for the clock of 768 kHz to which the sensor's datasheet refers. A third
calculation shows how much is lost if something is worse.

Not included: the sensor's direction, which its datasheet does not give, noise from the hand or the pocket, and whatever
the phone's magnets do to the sensor.

Until 28 December 2026 the air between phone and ear was a guess, two to six times too much below 1,600 Hz, and the usual
loudness was taken from a study of music on earphones, about 9 dB too low. A second calculation, written separately,
found that. The two mistakes worked against each other.
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Dict

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "ecad"))
from revd import provenance  # noqa: E402

BOM = "ecad/voxcard_main/voxcard_main_bom.csv"
MADE_FROM = (BOM, "sim/phone_call/pickup.py")
INK, SOFT, LINE = "#1f2933", "#8a96a3", "#2a78d6"
INDEX_NEEDED = 0.33
GRAVITY = 9.81

NEW, OLD = "Goertek SDV01-003", "ST LSM6DSV16X, used until 28 December 2026"
NOISE = {  # each sensor's own noise: frequency in Hz -> millionths of g per root hertz
    NEW: {250: 6.0, 1000: 3.0, 2000: 2.0},  # the maximum in datasheet 1.2, table 2
    OLD: {1000: 60.0}}                      # typical, datasheet DS13510, table 3, the same at every frequency

# How loud the caller is at the ear, dB SPL. ITU-T P.830 (1996), 8.1.2, takes 79 as the level that people prefer in a call.
VOLUMES = {"quiet": (65, 75), "usual": (74, 84), "loud": (80, 90)}

# ANSI S3.5-1997, one-third octave bands: middle in Hz, importance, speech at normal effort in dB per Hz
BANDS = np.array([
    (160, .0083, 32.41), (200, .0095, 34.48), (250, .0150, 34.75), (315, .0289, 33.98), (400, .0440, 34.59), (500, .0578, 34.27),
    (630, .0653, 32.06), (800, .0711, 28.30), (1000, .0818, 25.01), (1250, .0844, 23.00), (1600, .0882, 20.15), (2000, .0898, 17.32),
    (2500, .0868, 13.18), (3150, .0844, 11.55), (4000, .0771, 9.33), (5000, .0527, 5.31), (6300, .0364, 2.59), (8000, .0185, 1.13)])
WIDTH = BANDS[:, 0] * (2 ** (1 / 6) - 2 ** (-1 / 6))
# How the ears of 104 people push back: pressure for each volume of air moved, dB above 1 Pa/m3, average and spread. They held
# a probe shaped like a phone the way they usually do. Read from figure I.4 of ITU-T P.57 (12/2011), 200 Hz by eye. An ordinary
# phone line carries nothing outside these bands, and above them the sensor rings, at 4.5 kHz.
EAR = {200: (174.0, 9.0), 250: (176.8, 8.1), 315: (180.5, 9.6), 400: (186.8, 7.7), 500: (192.3, 6.7), 630: (197.9, 6.3), 800: (203.9, 6.3),
       1000: (209.6, 5.8), 1250: (213.5, 5.2), 1600: (213.9, 5.4), 2000: (210.3, 5.8), 2500: (209.4, 6.7), 3150: (214.4, 5.8)}
IN_A_CALL = np.isin(BANDS[:, 0], list(EAR))
F, IMPORTANCE, SPEECH = BANDS[IN_A_CALL].T
BAND = WIDTH[IN_A_CALL]
SHARE = np.sqrt(10 ** (SPEECH / 10) * BAND / (10 ** (SPEECH / 10) * BAND).sum())     # of the pressure at the ear, in each band
HELD, HELD_SPREAD = np.array(list(EAR.values())).T


def db(x):
    return 10 ** (np.asarray(x) / 20)


def noise(sensor: str, f):
    """In mg per root hertz."""
    points = NOISE[sensor]
    return np.exp(np.interp(np.log(f), np.log(list(points)), np.log(list(points.values())))) / 1000


def index(sensor: str, mg: np.ndarray, more_noise=0.0) -> np.ndarray:
    """From the shaking in each band. 0: nothing can be understood. 0.80: the most that a phone line allows."""
    above_noise = 20 * np.log10(mg / (np.hypot(noise(sensor, F), more_noise) * np.sqrt(BAND)))
    return (IMPORTANCE * np.clip((above_noise + 15) / 30, 0, 1)).sum(-1)


def together(mg: np.ndarray) -> np.ndarray:
    return np.sqrt((mg ** 2).sum(-1))


def needed(sensor: str, more_noise=0.0) -> float:
    """In mg, all bands together, for a phone in the middle of all ranges."""
    one = shaking(79.0, 0.0, 0.67, 1e-3, 0.25, 1.0)
    times = np.geomspace(1e-3, 1e4, 3000)
    return float(together(one) * np.interp(INDEX_NEEDED, [index(sensor, one * t, more_noise) for t in times], times))


def worse() -> Dict[str, np.ndarray]:
    """More noise, in mg per root hertz, if something is worse than assumed."""
    # The datasheet's noise and output, -15 dBFS for 1 g, hold for a clock of 768 kHz. If the processor cannot record that
    # slowly, the clock is 1.28 MHz. The preliminary datasheet 1.0 gives the same noise for a fast clock, but 16 dB less output.
    # Rounding to 16 bits then adds noise, unless the processor's gain of up to +20 dB acts before it. Nordic does not say.
    step = 1000 / (10 ** ((-15 - 16 + 3.2) / 20) * 2 ** 15 / np.sqrt(2))      # mg. 3.2 dB is the usual gain of the sound port
    rounding = np.full(F.size, step / np.sqrt(12 * 8000))
    # Sound from outside pushes on the phone's back, 70 x 150 mm, and shakes 0.25 kg. Its spectrum is taken as that of speech.
    street = 2e-5 * db(SPEECH - 62.35 + 75) * 0.0105 / 0.25 / GRAVITY * 1000
    return {"clock of 1.28 MHz, and the weaker output gets lost in the rounding to 16 bits": rounding, "twice the noise": np.sqrt(3) * noise(NEW, F),
            "a loud street, 75 dB": street}


def moved(loudness, person):
    """Air that has to move for a loudness at the ear, m3/s2 in each band. person: 0 is the average ear, 1 a tighter one."""
    return 2e-5 * db(loudness) * SHARE * (2 * np.pi * F) ** 2 / db(HELD + person * HELD_SPREAD)


def shaking(loudness, person, membrane, glass, weight, bends):
    """Of the whole phone, mg in each band. The membrane kicks back, and the pressure in the ear pushes on the glass. Below
    1,500 Hz both act at the same time, above that the glass hardly matters."""
    force = moved(loudness, person) * membrane + 2e-5 * db(loudness) * SHARE * glass
    return force / weight * bends / GRAVITY * 1000


def delivered(volume: str) -> Dict[str, np.ndarray]:
    """How strongly the card shakes in a call, mg in each band, for each draw."""
    rng = np.random.default_rng(11)
    even = lambda a, b: rng.uniform(a, b, (200_000, 1))
    wide = lambda a, b: np.exp(even(np.log(a), np.log(b)))
    loudness, person = even(*VOLUMES[volume]), np.clip(rng.normal(size=(200_000, 1)), -2, 2)
    membrane = even(0.50, 0.85)                         # kg/m2. Klippel's example: 0.082 g on 1.03 cm2
    glass = even(0.5e-3, 1.5e-3)                        # m2 of the front that the pressure in the ear reaches. A guess
    weight = even(0.16, 0.24) * even(1.0, 1.5)          # kg. The phone, and what moves along of hand and head
    bends = db(even(0, 12))                             # a phone is not stiff, so some places shake more than others
    into_the_card = db(even(-10, 0))
    under_the_cover = moved(loudness, person) / 0.0105 * wide(0.01, 0.7) / GRAVITY * 1000    # a back of 70 x 150 mm, and a guessed share of the air
    whole_phone = shaking(loudness, person, membrane, glass, weight, bends)
    return {"closed earpiece": whole_phone * into_the_card, "open earpiece": np.hypot(whole_phone, under_the_cover) * into_the_card}


def tests() -> Dict[str, bool]:
    f, importance, speech = BANDS.T
    level = 10 * np.log10((10 ** (speech / 10) * WIDTH).sum())
    # The maker gives 77 dB(A) between a movement of 1 g and the noise. The table of maximum noise has to give a little less.
    hz = np.arange(100, 4000.0)
    a = 1.2589 * 12194**2 * hz**4 / ((hz**2 + 20.6**2) * np.sqrt((hz**2 + 107.7**2) * (hz**2 + 737.9**2)) * (hz**2 + 12194**2))
    ratio = -20 * np.log10(np.sqrt(((noise(NEW, hz) * a) ** 2).sum()) / 1000)
    # Published measurement (AccelEve, NDSS 2020): a Samsung S8 plays a 200 Hz tone as loud as it can, and its motion sensor
    # reads 27.18 dB above its own noise of 80 ug per root hertz. Here: a membrane of 0.082 g moving 0.45 mm, in 155 g of phone.
    measured = 0.08 * np.sqrt(210) * np.sqrt(10 ** 2.718 - 1)
    worked_out = 0.082e-3 * 0.45e-3 / np.sqrt(2) * (2 * np.pi * 200) ** 2 / 0.155 / GRAVITY * 1000
    # The standard's own artificial ear, held loosely: ITU-T P.57, table 4-c, dB above 1 Pa s/m3.
    apart = [EAR[hz][0] - z - 20 * np.log10(2 * np.pi * hz) for hz, z in ((315, 115.5), (500, 120.0))]
    with (ROOT / BOM).open(encoding="utf-8", newline="") as file:
        fitted = next(row["MPN"] for row in csv.DictReader(file) if "U6" in row["RefDes"].split())
    return {
        f"the card carries the sensor calculated here ({fitted})": NEW.endswith(" " + fitted),
        f"importance of all bands adds up to 1 ({importance.sum():.4f})": abs(importance.sum() - 1) < 1e-3,
        f"speech at normal effort has 62.35 dB, as in the standard ({level:.2f})": abs(level - 62.35) < 0.1,
        f"the measured ears are close to the standard's artificial one ({apart[0]:+.1f} and {apart[1]:+.1f} dB)": max(map(abs, apart)) < 4,
        f"the new sensor's noise table fits its 77 dB(A) ({ratio:.1f})": 73 < ratio < 77.5,
        f"a phone shaking as one piece agrees with a measured one ({worked_out:.0f} mg, measured {measured:.0f})": 0.5 < worked_out / measured < 2}


def draw(shakes: Dict[str, np.ndarray], need: Dict[str, float]) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(9.6, 4.4), dpi=160)
    for i, x in enumerate(shakes.values()):
        low, middle, high = np.percentile(together(x), (10, 50, 90))
        ax.plot([low, high], [-i, -i], color=LINE, lw=8, solid_capstyle="round")
        ax.plot(middle, -i, "o", color="white", ms=5)
    for sensor, label in ((NEW, "the sensor needs"), (OLD, "the old one needed")):
        ax.axvline(need[sensor], color=INK, lw=1.2, ls="--")
        ax.text(need[sensor] * 1.05, 0.62, f"{label} {need[sensor]:.2g} mg", fontsize=9.5, color=INK, va="center")
    names = [f"{volume.capitalize()}, {VOLUMES[volume][0]} to {VOLUMES[volume][1]} dB, {kind}" for volume, kind in (k.split(", ") for k in shakes)]
    ax.set_yticks([-i for i in range(len(shakes))], names)
    ax.set_ylim(-len(shakes) + 0.5, 0.9)
    ax.set_xscale("log")
    ax.set_xlim(0.02, 30)
    ticks = (0.03, 0.1, 0.3, 1, 3, 10, 30)
    ax.set_xticks(ticks, [f"{t:g}" for t in ticks])
    ax.minorticks_off()
    ax.set_xlabel("shaking of the card, mg. Bar: 8 of 10 draws, dot: the middle one", fontsize=9.5, color=INK)
    ax.set_title("How much a phone's earpiece shakes the card in a call. Calculated, not measured", fontsize=11, loc="left", color=INK)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.grid(axis="x", color="#e6eaee", lw=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(colors=INK, labelsize=9.5, length=0)
    fig.tight_layout()
    fig.savefig(HERE / "pickup.png")


def main() -> None:
    need, good = {s: needed(s) for s in NOISE}, tests()
    shakes = {f"{volume}, {kind}": mg for volume in VOLUMES for kind, mg in delivered(volume).items()}
    chance = lambda sensor, more_noise=0.0: {k: round(float((index(sensor, mg, more_noise) > INDEX_NEEDED).mean()), 2) for k, mg in shakes.items()}
    spread = {k: [round(float(v), 2) for v in np.percentile(together(mg), (10, 50, 90))] for k, mg in shakes.items()}
    results = {"index needed": INDEX_NEEDED, "loudness at the ear, dB SPL": VOLUMES, "movement needed, mg": {s: round(v, 2) for s, v in need.items()},
               "movement delivered, mg, at 10, 50 and 90 % of the draws": spread,
               "share of the draws in which the call can be understood": {s: chance(s) for s in NOISE},
               "if something is worse": {case: {"movement needed, mg": round(needed(NEW, more), 2), **chance(NEW, more)} for case, more in worse().items()}}
    draw(shakes, need)
    (HERE / "pickup.json").write_text(json.dumps({"revision": "D", "made_from": provenance.made_from(MADE_FROM), "results": results, "tests": {k: bool(v) for k, v in good.items()}}, indent=2) + "\n", encoding="utf-8")
    percent = lambda row: ", ".join(f"{k} {100 * row[k]:.0f} %" for k in shakes)
    for k, v in spread.items():
        print(f"{k:24s} {' / '.join(f'{x:.2f}' for x in v)} mg")
    for s, row in results["share of the draws in which the call can be understood"].items():
        print(f"{s} needs {need[s]:.2f} mg: {percent(row)}")
    for case, row in results["if something is worse"].items():
        print(f"{case}: needs {row['movement needed, mg']:.2f} mg: {percent(row)}")
    for k, v in good.items():
        print("ok   " if v else "WRONG", k)
    raise SystemExit(0 if all(good.values()) else 1)


if __name__ == "__main__":
    main()
