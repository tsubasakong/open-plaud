#!/usr/bin/env python3
# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy"]
# ///
"""Judges the recordings of a trial: go, no go or try again.

    uv run trial/judge.py trial/results/<folder>

trial/trial.py makes the recordings and calls this script at the end. The question is whether the caller can be understood
in what the sensor feels. For a go, figures and ears have to agree:

1. The caller's voice stands out from everything else that the sensor feels. The measure and its limit are those of
   sim/phone_call/pickup.py: the speech intelligibility index of ANSI S3.5-1997, at least 0.33, and here MARGIN on top.
   Two recordings of the same call are compared, one while the caller is silent and one while the caller reads. Nothing in
   that comparison depends on the sensor's datasheet.
2. To the figures, any noise that comes up while the caller reads can look like a voice. So the caller reads digits, and
   somebody types the ones that can be heard in the sensor's track.

Both calls are recorded at two clocks. The one at which the voice stands out more decides, because the card can use it.

The figures in mg do depend on the datasheet. The sensor's output, -15 dBFS for 1 g, holds for a clock of 768 kHz and may
be 2 dB off. The output at the faster clock comes from playing the same tone at both.

The limits for "try again" are estimates. Nobody has tried them on a real recording.
"""
from __future__ import annotations

import json
import re
import sys
import wave
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "sim/phone_call"))
import pickup  # noqa: E402

MIC, SENSOR = 0, 1                              # left and right track
CLOCK = {"fast": 1280, "slow": 768}             # kHz. The card records meetings at the fast one. For phone calls it is to try the slow one first, because the sensor's figures hold for that
RATE = {"fast": 16000, "slow": 12000}           # samples per second that this gives, one 80th and one 64th
OUTPUT = -15.0                                  # dBFS for 1 g at 1 kHz, sensor datasheet 1.2
MIC_OUTPUT = -26.0                              # dBFS for a sound pressure of 1 Pa, microphone datasheet
PORT = 3.2                                      # dB that Nordic's sound port adds when it is set to 0 dB, as in pickup.py
RESPONSE = {100: -5, 160: -3, 200: -2.3, 500: -0.8, 1000: 0, 2000: 2, 2500: 3.7, 3150: 6.6, 3550: 9.5, 4000: 15}     # dB against 1 kHz, read off the sensor's curve
ROOM = 1.26 + 0.0105 / 0.25 / pickup.GRAVITY * 1000     # mg for 1 Pa of sound in the room: on the sensor itself, and on the back of the phone as in pickup.py
TONES = (410.0, 640.0, 1010.0)                  # Hz. No multiples of each other or of the mains
MARGIN = 2.0                                    # dB. The next sensor may put out this much less, says the datasheet
RIGHT = 0.8                                     # share of the typed digits that has to be right. Guessing gets about half
ENOUGH = 20                                     # digits to type
TOO_LOUD = 68.0                                 # dB. An earpiece at the ear does not get this loud behind the phone
RESTLESS = 6.0                                  # dB. A call with this much more noise than the sensor's own says little about the sensor
OPEN = 20.0                                     # mg for 1 Pa. Sound moves a 28 g board on a towel by 13 at most, so more than this means the hole in the sensor's lid is open
F, IMPORTANCE = pickup.BANDS[pickup.IN_A_CALL, :2].T    # the standard's bands that a phone call uses: middle in Hz, importance
WIDTH = pickup.WIDTH[pickup.IN_A_CALL]
EDGES = F[:, None] * 2.0 ** np.array([-1 / 6, 1 / 6])
CALLS = {"normal": "normal volume", "loud": "full volume"}
KIND = {"towel": "quiet", "towel_slow": "quiet", "phone": "quiet", "tone_1": "tone", "tone_slow": "tone", "tone_2": "tone", "magnet_1": "tone", "magnet_2": "tone",
        "air": "heard", "edge_1": "heard", "edge_2": "heard",                       # heard: a tone that the sensor need not feel
        **{f"{k}_{part}{clock}": kind for k in CALLS for part, kind in (("pause", "quiet"), ("voice", "voice")) for clock in ("", "_slow")}}
FIRST = {"towel": "the sensor by itself", "tone_1": "the steady tone", "air": "the hole in the sensor's lid"}       # without these, nobody knows whether the board is all right
GO, LOUD_ONLY, NO_GO, AGAIN = "GO", "GO, BUT ONLY WHEN LOUD", "NO GO", "TRY AGAIN"


@dataclass(eq=False)
class Recording:                                # never changed after it was made, so trouble() may remember what it found
    sound: np.ndarray                           # samples x 2, 16 bits
    rate: float                                 # samples per second, measured against the kit's crystal
    clock: str = "fast"
    gain: float = 20.0                          # dB, on the sensor's track only
    lost: int = 0                               # blocks that did not reach the computer

    def track(self, which: int) -> np.ndarray:
        return self.sound[:, which].astype(float)


@dataclass
class Trial:
    recordings: Dict[str, Recording] = field(default_factory=dict)
    wire: Dict[str, List[int]] = field(default_factory=dict)
    heard: Dict[str, bool] = field(default_factory=dict)        # did the person at the phone hear the caller, and nobody else?
    sheet: List[str] = field(default_factory=list)              # the lines of digits that the caller has. Which one was read does not matter
    typed: Dict[str, str] = field(default_factory=dict)         # the digits that somebody made out in the sensor's track
    presses: Optional[int] = None               # of the volume key, from the comfortable volume of the normal call up to full volume
    phone: str = ""
    board: str = "1"
    measured_with: str = ""                     # the phone with which the sensor itself was measured, if it was another one
    slow: bool = True                           # False: this kit does not record at the slow clock, and the trial went on without it
    skipped: List[str] = field(default_factory=list)            # optional steps that the person did not want to make
    hidden: int = 0                             # how often the calls were made again because something hid the caller or nobody made out the digits
    made_up: bool = False                       # a rehearsal


# ---- files ----------------------------------------------------------------------------------------------------------
def save(folder: Path, trial: Trial) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    notes = {k: v for k, v in vars(trial).items() if k != "recordings"}
    notes["recordings"] = {name: {k: v for k, v in vars(r).items() if k != "sound"} for name, r in trial.recordings.items()}
    for name, r in trial.recordings.items():
        with wave.open(str(folder / f"{name}.wav"), "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(round(r.rate))
            w.writeframes(r.sound.astype("<i2").tobytes())
    (folder / "notes.json").write_text(json.dumps(notes, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def load(folder: Path) -> Trial:
    notes = json.loads((folder / "notes.json").read_text(encoding="utf-8"))
    recordings = {}
    for name, r in notes.pop("recordings").items():
        with wave.open(str(folder / f"{name}.wav"), "rb") as w:
            recordings[name] = Recording(np.frombuffer(w.readframes(w.getnframes()), "<i2").reshape(-1, 2), **r)
    return Trial(recordings, **{k: v for k, v in notes.items() if k in Trial.__dataclass_fields__})


# ---- measuring ------------------------------------------------------------------------------------------------------
def counts(output: float, gain: float) -> float:
    """Counts in the file (rms) for one unit (rms), if that unit gives `output` dBFS."""
    return 10 ** ((output + PORT + gain) / 20) * 2 ** 15 / np.sqrt(2)


def response(f):
    """How much more than at 1 kHz the sensor puts out, as a factor."""
    return 10 ** (np.interp(np.log(f), np.log(list(RESPONSE)), list(RESPONSE.values())) / 20)


def spectra(x: np.ndarray, rate: float, n: int) -> Tuple[np.ndarray, np.ndarray]:
    """Frequencies, and the power per hertz at each of them in every stretch of n samples."""
    window = np.hanning(n)
    parts = np.lib.stride_tricks.sliding_window_view(x, n)[::n // 2]
    parts = (parts - parts.mean(axis=1, keepdims=True)) * window
    return np.fft.rfftfreq(n, 1 / rate), np.abs(np.fft.rfft(parts)) ** 2 * 2 / (rate * (window ** 2).sum())


def density(x: np.ndarray, rate: float) -> Tuple[np.ndarray, np.ndarray]:
    f, p = spectra(x, rate, min(4096, len(x)))
    return f, p.mean(axis=0)


def moments(r: Recording, which: int = SENSOR) -> np.ndarray:
    """Power per hertz in each band, for every eighth of a second."""
    f, p = spectra(r.track(which), r.rate, int(r.rate / 8))
    return np.stack([p[:, (f >= a) & (f < b)].mean(axis=1) for a, b in EDGES], axis=1) + 1e-12


def usual(m: np.ndarray) -> np.ndarray:
    """The middle one of ten stretches. A knock or a hand that settles only spoils one or two of them."""
    return np.median([part.mean(axis=0) for part in np.array_split(m, 10)], axis=0)


def quietest(m: np.ndarray, noise: np.ndarray) -> np.ndarray:
    """The quietest tenth of the moments, over all bands together. noise says how much is a lot in each band."""
    return m[np.argsort((IMPORTANCE * m / noise).sum(axis=1))[:max(1, len(m) // 10)]].mean(axis=0)


def index(above_noise: np.ndarray) -> float:
    """The same sum as in pickup.index, for a measured distance between voice and noise in dB."""
    return float((IMPORTANCE * np.clip((above_noise + 15) / 30, 0, 1)).sum())


def cut(x: np.ndarray, rate: float, low: float, high: float) -> np.ndarray:
    """Leaves out everything below and above."""
    f, s = np.fft.rfftfreq(len(x), 1 / rate), np.fft.rfft(x)
    s[(f < low) | (f > high)] = 0
    return np.fft.irfft(s, len(x))


def noise(r: Recording, output: float) -> Dict[int, float]:
    """The sensor's noise in millionths of g per root hertz. The median skips single tones such as hum."""
    f, p = density(r.track(SENSOR), r.rate)
    return {hz: float(np.sqrt(np.median(p[(f > hz * 0.89) & (f < hz * 1.12)])) / counts(output, r.gain) / response(hz) * 1e6) for hz in pickup.NOISE[pickup.NEW]}


def more_noise(a: np.ndarray, b: np.ndarray) -> float:
    """dB by which a has more power than b. Each band counts as much as it does for speech, with hum and buzz in it."""
    return float((IMPORTANCE * 10 * np.log10(a / b)).sum() / IMPORTANCE.sum())


def tones(r: Recording, which: int = SENSOR) -> np.ndarray:
    """Strength of each tone in one track, in dB, for every half second."""
    n = int(r.rate / 2)
    window = np.hanning(n) / np.hanning(n).sum()
    turn = np.exp(-2j * np.pi * np.outer(np.arange(n) / r.rate, TONES)) * window[:, None]
    x = r.track(which)
    return 20 * np.log10(np.abs(x[:len(x) // n * n].reshape(-1, n) @ turn) * np.sqrt(2) + 1e-9) - (r.gain if which == SENSOR else 0)


def level(r: Recording, which: int = SENSOR) -> np.ndarray:
    return tones(r, which).mean(axis=0)


def above_floor(r: Recording, which: int = SENSOR) -> float:
    """dB by which the weakest tone stands out from the noise around it. Half a second lets 3 Hz of noise through."""
    f, p = density(r.track(which), r.rate)
    floor = [10 * np.log10(np.median(p[(f > hz * 0.8) & (f < hz * 1.25)]) * 3 + 1e-9) for hz in TONES]
    return float((level(r, which) - floor).min() + (r.gain if which == SENSOR else 0))


def through_the_air(r: Recording, output: float) -> float:
    """mg that the sensor puts out for 1 Pa of sound, from a tone played above the board."""
    felt = 10 ** (level(r) / 20) / (counts(output, 0) / 1000) / response(np.array(TONES))
    heard = 10 ** (level(r, MIC) / 20) / counts(MIC_OUTPUT, 0)
    return float((felt / heard).max())


def made_out(typed: str, sheet: List[str]) -> float:
    """Share of the typed digits that are right, wherever in a line they begin. The caller reads the line again and again. A ? counts as wrong."""
    best = 0.0
    for line in sheet:
        text = line * (2 + len(typed) // len(line))
        wrong = [0] * (len(text) + 1)           # the usual count of digits that are wrong, missing or too many, up to each place in the line
        for i, a in enumerate(typed, 1):
            before, wrong[0] = wrong[0], i
            for j, b in enumerate(text, 1):
                before, wrong[j] = wrong[j], min(wrong[j] + 1, wrong[j - 1] + 1, before + (a != b))
        best = max(best, 1 - min(wrong) / max(len(typed), 1)) if typed else 0.0
    return best


# ---- is a recording any good? ---------------------------------------------------------------------------------------
def copied(r: Recording, quiet: bool) -> bool:
    """A sensor that does not answer leaves the data wire to itself, and the wire then keeps the microphone's last bit. The
    sensor's track looks alive and even holds the caller's voice, but it is a copy of the microphone's. The other way round
    it is the same. A loose joint does this for moments only, so this looks at every 25th of a second. Silence is mostly
    rounding, and there only the whole recording shows it."""
    s, m = (cut(r.track(t), r.rate, 200, 3000) for t in (SENSOR, MIC))

    def alike(n: int, least: float, off: float) -> int:
        a, b = (x[:len(x) // n * n].reshape(-1, n) for x in (s, m))
        size_a, size_b = np.linalg.norm(a, axis=1) + 1e-9, np.linalg.norm(b, axis=1) + 1e-9
        return int(((np.abs((a * b).sum(axis=1)) / size_a / size_b > least) & (np.abs(np.log(size_a / size_b / 10 ** (r.gain / 20))) < off)).sum())
    return alike(int(r.rate / 25), 0.99, 0.05) >= 5 or (quiet and alike(len(s), 0.7, np.log(2)) == 1)


def strongest(r: Recording) -> float:
    """Share of the strongest hundredth of the time in the whole energy. Steady noise: 0.01. Reading aloud: about 0.1. A knock: nearly 1."""
    x, n = cut(r.track(SENSOR), r.rate, EDGES[0, 0], EDGES[-1, 1]), int(r.rate / 10)
    energy = np.sort((x[:len(x) // n * n].reshape(-1, n) ** 2).sum(axis=1))
    return float(energy[-max(1, len(energy) // 100):].sum() / max(energy.sum(), 1e-9))


@lru_cache(maxsize=100)
def trouble(r: Recording, kind: str) -> Tuple[str, ...]:
    """What makes a recording useless. KIND has the kinds."""
    s, out = r.track(SENSOR), []
    tone = kind in ("tone", "heard")
    if r.lost:
        out.append(f"{r.lost} pieces of the recording were lost on the way to the computer. Close other programs")
    if abs(r.rate / RATE[r.clock] - 1) > 0.02:
        out.append("the kit records at the wrong speed")
    if np.ptp(s) < 2:
        return (*out, "the sensor's track is empty. Check the five wires")
    if (np.abs(s) >= 32767).sum() > 3:
        out.append("the sensor's track is cut off at the top. " + ("Turn the tone down" if tone else "Something hit the board or the phone"))
    if copied(r, kind == "quiet"):
        out.append("both tracks are the same, at least for moments, so the sensor or the microphone does not answer. Check the five wires. If that does not help, take your second board")
    if not tone and strongest(r) > 0.3:
        out.append("something knocked against the board or the phone")
    if tone and above_floor(r, MIC) < 15:
        out.append("the microphone does not hear the tone. Is it still playing?")
    elif kind == "tone" and above_floor(r) < 15:
        out.append("the sensor hardly feels the tone. Turn it up. If that does not help, take your second board")
    elif kind == "tone" and tones(r).std(axis=0).max() > 1:
        out.append("the tone is not steady. Do not touch the phone")
    return tuple(out)


def bad(t: Trial, *names: str) -> List[str]:
    """What is wrong with these recordings of a trial. Nothing, if they can be used."""
    out: List[str] = []
    for name in names:
        out += [b for b in (trouble(t.recordings[name], KIND[name]) if name in t.recordings else ("nothing was recorded",)) if b not in out]
    return out


# ---- the call -------------------------------------------------------------------------------------------------------
@dataclass
class Call:
    index: float                                # 0 to 0.82
    spare: float                                # dB by which the voice could be weaker and still reach the limit. Negative: by which it is too weak
    mg: Optional[float]                         # how strongly the caller shakes the sensor. None: its output at this clock is not known
    room: float                                 # dB of sound pressure that the voice adds behind the phone
    restless: float                             # dB by which the noise in the call exceeds the sensor's own
    trouble: List[str]
    right: Optional[float] = None               # share of the typed digits that are right. None: nobody has typed any

    def stands_out(self) -> bool:
        return self.spare >= MARGIN

    def understood(self) -> bool:
        return self.stands_out() and self.right is not None and self.right >= RIGHT


def call(pause: Recording, voice: Recording, output: Optional[float], own: Optional[np.ndarray] = None, air: float = 0.0) -> Call:
    """output: None if nobody knows it. Then every figure in mg is wrong by the same factor, and only their ratios count.
    own: the sensor's own noise in the bands, from the recording on the towel. Without it the datasheet's maximum is used.
    air: what through_the_air() has measured."""
    before, during = moments(pause), moments(voice)
    # No hand makes the same noise twice. Between two words only the noise is left, so the quietest tenth of the reading shows
    # how it has changed since the pause. Some voice is left there too, which makes the result about 1 dB worse than it is.
    noise = usual(before)
    quiet = noise * quietest(during, noise) / quietest(before, noise)
    said = np.maximum(usual(during) - quiet, 1e-12)
    above = 10 * np.log10(said / quiet)
    steps = np.arange(-40, 60, 0.1)
    spare = float(np.interp(-pickup.INDEX_NEEDED, [-index(above - s) for s in steps], steps))
    per_mg = counts(OUTPUT if output is None else output, voice.gain) / 1000
    mg = float(np.sqrt((said * WIDTH / response(F) ** 2).sum()) / per_mg)
    pressure = np.sqrt((np.maximum(moments(voice, MIC).mean(axis=0) - moments(pause, MIC).mean(axis=0), 0) * WIDTH).sum()) / counts(MIC_OUTPUT, 0)
    room = float(20 * np.log10(pressure / 2e-5 + 1e-9))
    restless = more_noise(quiet, (pickup.noise(pickup.NEW, F) * response(F) * per_mg) ** 2 if own is None else own)
    wrong = [f"while the caller was silent: {t}" for t in trouble(pause, "quiet")] + [f"while the caller was reading: {t}" for t in trouble(voice, "voice")]
    if room > TOO_LOUD or (spare >= 0 and pressure * (air if output is None else max(ROOM, air)) > mg / 2):
        wrong.append(f"the microphone heard a voice too ({room:.0f} dB), so the sensor may have picked it up through the air. Switch the phone's loudspeaker off, and let nobody speak near it")
    return Call(index(above), spare, None if output is None else mg, room, restless, wrong)


def decide(calls: Dict[str, Dict[str, Optional[Call]]], clock: str, hidden: int) -> Tuple[str, List[str], bool]:
    """The verdict, the reasons if it is to try again, and whether something hid the caller. That is excused only once: what
    hides the caller every time belongs to the answer. calls: for each clock, both calls. clock: the better one."""
    why, excuses = [], []
    for k, name in CALLS.items():
        both, c = [at[k] for at in calls.values()], calls[clock][k]
        wrong = [f"the call at {name} is missing"] if None in both else list({re.sub(r"\d", "", t): f"call at {name}, {t}" for b in both for t in b.trouble}.values())      # once, even if a number differs
        if wrong:
            why += wrong
        elif c.stands_out() and c.right is None:
            why.append(f"call at {name}: nobody has typed the digits yet. Start trial.py again, and it will ask for them")
        elif c.stands_out() and not c.understood():
            excuses.append(f"call at {name}: the figures look good, but only {100 * c.right:.0f} % of the typed digits are right. Either the caller did not read from the sheet, or something else than the voice came up. If it happens again, the call counts as not understood")
        elif not c.stands_out() and c.restless > RESTLESS:
            excuses.append(f"call at {name}: hand, room and phone made {c.restless:.0f} dB more noise than the sensor by itself, and that hid the caller. Hold the phone still in a quiet room. If it happens again, the call counts as not understood")
    if why or (excuses and not hidden):
        return AGAIN, why + excuses, bool(excuses)
    normal, loud = (calls[clock][k].understood() for k in CALLS)
    if normal and not loud:
        return AGAIN, ["the caller could be understood at normal volume but not at full volume. Check the volume of both calls. If it happens again, take another phone"], False
    return (GO if normal else LOUD_ONLY if loud else NO_GO), [], False


def calls_at(t: Trial, clock: str) -> Dict[str, Optional[Call]]:
    """Both calls as they were recorded at one clock. None if a recording is missing."""
    r, end, out = t.recordings, "_slow" if clock == "slow" else "", {}
    output = output_now(t)                      # the lid was measured at the fast clock. In mg that holds for both, but only if this is known
    air = 0.0 if clock == "slow" and output is None else lid(t) or 0.0
    own = None if bad(t, "towel" + end) else usual(moments(r["towel" + end]))
    for k in CALLS:
        pause, voice = (r.get(f"{k}_{part}{end}") for part in ("pause", "voice"))
        out[k] = None if pause is None or voice is None else call(pause, voice, OUTPUT if clock == "slow" else output, own, air)
        if out[k] and not t.heard.get(k, True):
            out[k].trouble.append("you did not hear the caller clearly, or somebody spoke near the phone")
    return out


def both_clocks(t: Trial) -> Tuple[Dict[str, Dict[str, Optional[Call]]], str]:
    """The calls at each clock, and the clock at which the voice stands out more. Somebody types the digits for that one."""
    calls = {clock: calls_at(t, clock) for clock in CLOCK if t.slow or clock == "fast"}
    better = max(calls, key=lambda clock: sum(c.spare if c else -40 for c in calls[clock].values()))
    for k, typed in t.typed.items():
        if calls[better][k]:
            calls[better][k].right = made_out(typed, t.sheet)
    return calls, better


# ---- the open points ------------------------------------------------------------------------------------------------
def on_the_wire(wire: Dict[str, List[int]]) -> Dict[str, str]:
    """free: the wire follows the kit's weak resistor, so nobody drives it. driven: it reads the same with the resistor up and down."""
    out = {}
    for when, (up, down, reads) in wire.items():
        out[when] = "free" if up > 0.95 * reads and down < 0.05 * reads else "driven" if abs(up - down) < 0.2 * reads else "unclear"
    return out


def steps_used(r: Recording) -> Optional[float]:
    """Share of the whole numbers that occur in the sensor's track, between the smallest and the largest. A gain of 10 after the rounding leaves only every tenth."""
    x = r.sound[:, SENSOR]
    low, high = (int(v) for v in np.percentile(x, (0.1, 99.9)))
    return None if low == high else len(np.unique(x[(x >= low) & (x <= high)])) / (high - low + 1)


def output_now(t: Trial) -> Optional[float]:
    """The sensor's output at the fast clock in dBFS for 1 g, from the same tone at both clocks. None if the tone is missing or was not the same."""
    if bad(t, "tone_1", "tone_slow", "tone_2") or drift(t) > 6:
        return None
    first, slow, second = (level(t.recordings[k]) for k in ("tone_1", "tone_slow", "tone_2"))
    return OUTPUT + float(((first + second) / 2 - slow).mean())


def drift(t: Trial) -> float:
    """dB by which the tone changed from the first to the last of its three recordings."""
    return float(abs(level(t.recordings["tone_1"]) - level(t.recordings["tone_2"])).max())


def lid(t: Trial) -> Optional[float]:
    """How much the sensor hears through the air, in mg for 1 Pa. None if it was not measured."""
    if bad(t, "air"):
        return None
    output = output_now(t)
    return through_the_air(t.recordings["air"], OUTPUT if output is None else output)


def hole_is_open(t: Trial) -> bool:
    """Nobody can tell from mg that are not known. Then call() still notices a voice that came through the air."""
    return output_now(t) is not None and (lid(t) or 0) > OPEN


def board_first(t: Trial) -> List[str]:
    """What has to be put right on the board before any call counts."""
    out = [f"{title}: {b}" for name, title in FIRST.items() for b in bad(t, name)]
    if hole_is_open(t):
        out.append("the hole in the sensor's lid is not closed, so the sensor hears the air like a microphone. Close it again (step 2 in README.md), and start from the beginning")
    return out


def answers(t: Trial, calls: Dict[str, Dict[str, Optional[Call]]], clock: str) -> Tuple[List[Tuple[str, str]], List[str]]:
    """What the trial found out about the sensor, and what follows from it for the card."""
    r, out, todo = t.recordings, [], []
    fast, slow = (f"{khz} kHz" for khz in CLOCK.values())
    output, limit = output_now(t), pickup.NOISE[pickup.NEW]
    if not t.slow:
        out.append(("Clock for phone calls", f"this kit does not record at {slow}. The card has the same processor, so it has to use {fast}"))
    elif "towel_slow" in r:
        text = f"the kit records at {slow} as well as at {fast}"
        if all(c and not c.trouble for at in calls.values() for c in at.values()) and max(c.spare for c in calls[clock].values()) > -15:
            more = sum(calls["slow"][k].spare - calls["fast"][k].spare for k in CALLS) / len(CALLS)     # two readings differ by a dB or so in any case
            text += ". The voice stands out " + ("about equally well at both" if abs(more) < 2 else f"{abs(more):.0f} dB better at {CLOCK[clock]} kHz")
        out.append(("Clock for phone calls", text))
        if clock == "slow" and any(c and c.understood() and not (calls["fast"][k] and calls["fast"][k].stands_out()) for k, c in calls["slow"].items()):
            todo.append(f"The card's program has to record phone calls at {slow}. At {fast} the voice does not stand out enough")
    for name, title, o in (("towel_slow", f"Noise at {slow}", OUTPUT), ("towel", f"Noise at {fast}", output)):
        if o is not None and not bad(t, name):
            now = noise(r[name], o)
            worst = max(now[hz] / limit[hz] for hz in limit)            # the output is only known to 2 dB, which is a factor of 1.26
            out.append((title, " / ".join(f"{v:.1f}" for v in now.values()) + f" ug per root hertz at {' / '.join(map(str, now))} Hz. The datasheet promises at most {' / '.join(f'{v:g}' for v in limit.values())}: " + ("kept" if worst < 1.26 else f"{worst:.1f} times as much")))
    out.append((f"Output at {fast}", "not measured, so nothing can be given in mg for this clock, not even the noise" if output is None else f"{output:.1f} dBFS for 1 g, if it is {OUTPUT:.0f} at {slow} as the datasheet says, give or take {2 + drift(t) / 2:.0f}"))
    share = None if bad(t, "towel") else steps_used(r["towel"])
    if share is not None:
        out.append(("The gain acts before the rounding", "yes" if share > 0.9 else "no" if share < 0.3 else f"only partly, {100 * share:.0f} % of the steps are used"))
        if share <= 0.9 and clock == "fast" and (output is None or output < -20):
            todo.append(f"The gain comes too late to help a weak output. If the sensor gives little at {fast}, part of the voice is lost in the rounding")
    if t.wire:
        w = on_the_wire(t.wire)
        say = {"free": "yes", "driven": "NO, it holds the wire", "unclear": "not clear from this test"}
        out += [("Leaves the data wire alone before its first clock edge", say[w["before"]]), ("... and after its clock has stopped", say[w["after"]]),
                ("... and in the microphone's half of the clock", say[w["sensor_low"]] if w["sensor_high"] == "driven" else "not measured, because the sensor did not answer in this test")]
        if w["after"] == "driven":
            todo.append("The sensor disturbs the microphones in a meeting. The card needs a change before boards are ordered: a switch in the sensor's data wire or in its supply")
        elif w["before"] == "driven":
            todo.append("The card's program has to give the sensor a short clock each time after it switches the supply on. Otherwise the sensor disturbs the microphones in a meeting")
        if w["sensor_low"] == "driven":
            todo.append("The sensor and the left microphone cannot share a data wire. The card needs a change before boards are ordered")
    air = lid(t)
    if air is not None:
        out.append(("The hole in its lid", "not clear, because the output is not known" if output is None else f"{air:.1f} mg for 1 Pa of sound: " + ("OPEN, the sensor hears the air like a microphone" if hole_is_open(t) else "closed")))
    if not bad(t, "tone_2", "edge_1", "edge_2"):
        drop = [float((level(r["tone_2"]) - level(r[e])).mean()) for e in ("edge_1", "edge_2")]
        out.append(("Direction", f"{drop[0]:.0f} and {drop[1]:.0f} dB weaker with the board on edge 1 and on edge 2. " + ("This suggests that it feels up and down through the board, as the card needs it" if min(drop) > 10 else "This suggests that it also feels movement along the board")))
        if min(drop) < 0:
            todo.append("The sensor seems to feel movement along the board better than through it. Lying flat would not be its best position")
    if not bad(t, "tone_2", "magnet_1", "magnet_2"):
        change = max((abs(level(r[m]) - level(r["tone_2"])).max() for m in ("magnet_1", "magnet_2")))
        out.append(("A strong magnet beside the sensor", f"changes its output by {change:.1f} dB: " + ("no effect" if change < 1 else "a small effect" if change < 3 else "it disturbs the sensor")))
    if not bad(t, "phone", "towel"):
        more = more_noise(usual(moments(r["phone"])), usual(moments(r["towel"])))
        out.append(("This phone's magnets and electronics", f"{more:+.1f} dB of noise with the board on the silent phone: " + ("no effect" if more < 2 else "they disturb the sensor")))
    return out, todo


def volume(t: Trial, which: str) -> str:
    """Name of a call's volume, with its distance from full volume if somebody has counted it."""
    if which != "normal" or t.presses is None:
        return CALLS[which]
    return CALLS[which] + (f" ({t.presses} press{'es' * (t.presses != 1)} of the volume key below full volume)" if t.presses else " (the same as full volume)")


def judge(t: Trial) -> Tuple[str, str, Dict]:
    """Verdict, the report as text, and the figures."""
    calls, clock = both_clocks(t)
    why, hidden = board_first(t), False
    if why:
        verdict = AGAIN
    else:
        verdict, why, hidden = decide(calls, clock, t.hidden)
    text = {GO: f"on this phone the caller could be understood at normal volume and at full volume, with a clock of {CLOCK[clock]} kHz.",
            LOUD_ONLY: f"on this phone the caller could be understood at full volume, but not well enough at normal volume, with a clock of {CLOCK[clock]} kHz.",
            NO_GO: "on this phone the caller could not be understood well enough, not even at full volume" + (" and with the better of two clocks." if t.slow else "."), AGAIN: "this trial does not count, because"}[verdict]
    lines = ["REHEARSAL. Every recording is made up, and this report says nothing about the sensor." if t.made_up else f"Phone: {t.phone}, board {t.board}", "", f"{verdict}: {text}"] + [f"  - {w}" for w in why] + [""]
    for k, c in calls[clock].items():
        if c and not c.trouble:
            enough = f"That is {c.spare:.0f} dB more than it takes" if c.stands_out() else f"That is only {c.spare:.1f} dB more than it takes, and {MARGIN:.0f} are wanted because the next sensor may be weaker" if c.spare >= 0 else f"That is {-c.spare:.0f} dB too little" if c.spare > -30 else "That is far too little"
            mg = "an unknown number of" if c.mg is None else f"{c.mg:.2g}" if c.mg > 0.01 else "less than 0.01"
            lines.append(f"Call at {volume(t, k)}, clock {CLOCK[clock]} kHz: the voice shakes the sensor by {mg} mg. {enough} (index {c.index:.2f}, limit {pickup.INDEX_NEEDED}).")
            if c.right is not None:
                lines.append(f"  {100 * c.right:.0f} % of the typed digits are right." + (" People need less than a speech recogniser, and the limit is made for one." if c.right >= RIGHT and not c.stands_out() else ""))
            if c.restless > 1:
                lines.append(f"  Hand, room and phone made {c.restless:.0f} dB more noise than the sensor by itself.")
    if verdict == NO_GO:
        lines += ["", "Before you believe a NO GO, repeat the trial with your second board. A sensor that was damaged while it was soldered gives NO GO as well."]
    found, todo = answers(t, calls, clock)
    lines += ["", "What the trial found out about the sensor" + (f", measured with the phone {t.measured_with}:" if t.measured_with else ":")] + [f"  {a}: {b}" for a, b in found]
    if todo:
        lines += ["", "To do before VoxCard boards are ordered:"] + [f"  - {x}" for x in todo]
    lines += ["", "One phone does not speak for all of them. Repeat the calls with two other phones."]
    figures = {"phone": t.phone, "board": t.board, "made up": t.made_up, "verdict": verdict, "reasons": why, "something hid the caller": hidden, "clock kHz": CLOCK[clock], "presses below full volume": t.presses,
               "calls": {f"{k}, {CLOCK[at]} kHz": {"index": round(c.index, 3), "mg": None if c.mg is None else round(c.mg, 3), "spare dB": round(c.spare, 1), "digits right": None if c.right is None else round(c.right, 2), "voice in the room dB": round(c.room, 1), "restless dB": round(c.restless, 1), "trouble": c.trouble} for at in calls for k, c in calls[at].items() if c},
               "sensor": dict(found), "to do": todo}
    return verdict, "\n".join(lines) + "\n", figures


def to_listen(r: Recording) -> bytes:
    """The sensor's track alone, loud enough to hear, as 16-bit sound."""
    x = cut(r.track(SENSOR), r.rate, 140, 3600)
    return np.clip(x / (np.percentile(np.abs(x), 99.5) + 1e-9) * 22000, -32767, 32767).astype("<i2").tobytes()


def write_tracks(folder: Path, t: Trial) -> None:
    end = "_slow" if both_clocks(t)[1] == "slow" else ""
    for k in CALLS:
        if f"{k}_voice{end}" in t.recordings:
            r = t.recordings[f"{k}_voice{end}"]
            with wave.open(str(folder / f"listen_{k}.wav"), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(round(r.rate))
                w.writeframes(to_listen(r))


def finish(folder: Path, t: Trial) -> Tuple[str, str, Dict]:
    """Writes the report and the tracks to listen to."""
    verdict, text, figures = judge(t)
    write_tracks(folder, t)
    (folder / "report.txt").write_text(text, encoding="utf-8")
    (folder / "report.json").write_text(json.dumps(figures, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return verdict, text, figures


if __name__ == "__main__":
    if len(sys.argv) != 2 or not (Path(sys.argv[1]) / "notes.json").is_file():
        raise SystemExit(__doc__)
    print(finish(Path(sys.argv[1]), load(Path(sys.argv[1])))[1])
