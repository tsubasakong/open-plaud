"""A made-up sensor, phone and caller. trial.py --demo uses them for a rehearsal, and test_judge.py to test the judging.

Nothing here comes from a real recording. The voice is noise with the spectrum of speech from ANSI S3.5-1997, in
syllables and sentences, and the sensor's noise is the maximum in its datasheet.
"""
from __future__ import annotations

import zlib
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

import numpy as np

import judge
from judge import pickup


@dataclass
class World:
    output: float = -15.0                       # dBFS for 1 g at the fast clock. At the slow one, the datasheet's, it is -15
    noise: float = 1.0                          # times the datasheet's maximum
    noisier: Dict[str, float] = field(default_factory=dict)     # how much more than that at one of the clocks
    normal: float = 0.36                        # mg by which the caller shakes the sensor, with the usual share through the air
    loud: float = 1.54
    bands: np.ndarray = field(default_factory=lambda: pickup.SHARE)     # how that is spread over the bands. Usually as at the ear
    words: float = 1.0                          # share of the digits that a listener makes out
    gain_first: bool = True                     # does the sound port's gain act before the rounding?
    answers: bool = True                        # does the sensor answer at all?
    feels: float = 1.0                          # share of the shaking that a damaged sensor still feels
    before: str = "free"                        # data wire before the first clock edge, and after the clock has stopped
    after: str = "free"
    along: float = -30.0                        # dB: movement along the board against movement through it
    magnet: float = 0.0                         # dB that a strong magnet changes the sensor's output
    phone_noise: float = 0.0                    # dB of noise added by the phone it lies on
    tone: float = 10.0                          # mg, each of the three tones
    tone_change: float = 0.0                    # dB between the first and the last recording of the tone
    tone_stops: tuple = ()                      # recordings in which the tone is no longer playing
    air: float = judge.ROOM                     # mg for 1 Pa of sound. Far more if the hole in the sensor's lid is open
    hand: float = 0.0                           # noise in the calls, times the sensor's own
    hand_reading: Optional[float] = None        # the same while the caller reads, if it is different
    settles: float = 0.0                        # noise at the start of each part of a call, gone after a few seconds
    drops: tuple = ()                           # recordings in which the sensor falls silent for three seconds
    flickers: tuple = ()                        # recordings in which it does so for a tenth of a second, three times a second
    dead_mic: bool = False
    leak: float = 45.0                          # dB of the caller's voice that the microphone hears through the air
    talker: float = 0.0                         # dB of somebody speaking in the room while the caller reads
    knocks: tuple = ()                          # recordings in which something knocks
    lost: Dict[str, int] = field(default_factory=dict)
    seed: int = 1

    def wire(self) -> Dict[str, List[int]]:
        states = {"free": [2000, 0, 2000], "driven": [0, 0, 2000], "bits": [1012, 994, 2000], "unclear": [1700, 200, 2000]}
        speaks = states["bits" if self.answers else "free"]
        return {"before": states[self.before], "sensor_high": speaks, "sensor_low": states["free"], "after": states[self.after], "both_high": speaks, "both_low": states["bits"]}

    def record(self, name: str, seconds: float, clock: str = "fast", gain: float = 20.0) -> judge.Recording:
        rng = np.random.default_rng([self.seed, zlib.crc32(name.encode())])
        rate = float(judge.RATE[clock])
        n = int(seconds * rate)
        f = np.maximum(np.fft.rfftfreq(n, 1 / rate), 1.0)
        time = np.arange(n) / rate
        shaped = lambda per_root_hz: np.fft.irfft(np.fft.rfft(rng.standard_normal(n)) * per_root_hz * np.sqrt(rate / 2), n)
        what, part = name.split("_")[0], name.removesuffix("_slow").split("_")[-1]

        own = pickup.noise(pickup.NEW, f) * self.noise * self.noisier.get(clock, 1.0)
        hiss = shaped(own * 10 ** (self.phone_noise / 20 if what == "phone" else 0))                # mg
        shakes = np.zeros(n)                                                                        # mg
        air = shaped(np.where((f > 100) & (f < 8000), 1.0, 0.0))                                    # Pa, a quiet room of 38 dB
        air *= 2e-5 * 10 ** (38 / 20) / air.std()
        if what in ("tone", "magnet", "edge", "air") and name not in self.tone_stops:
            tones = sum(np.sqrt(2) * np.sin(2 * np.pi * hz * time + hz) for hz in judge.TONES)
            change = {"tone_slow": self.tone_change / 2, "tone_2": self.tone_change, "edge_1": self.along, "edge_2": self.along - 4}
            shakes += (self.tone * 10 ** (change.get(name, 0.0) / 20) if name != "air" else 0) * tones + 0.03 * self.air * tones
            air += 0.03 * tones
        if what in judge.CALLS:
            rubs = self.hand if part == "pause" or self.hand_reading is None else self.hand_reading
            shakes += shaped(own * rubs) + shaped(own * self.settles) * np.exp(-time / 2) + 5 * np.sin(2 * np.pi * 9 * time)     # the hand also trembles
            if part == "voice":
                caller = aloud(rng, shaped(spectrum(self.bands, f)), rate)
                somebody = aloud(rng, shaped(spectrum(pickup.SHARE, f)), rate) * 2e-5 * 10 ** (self.talker / 20)
                shakes += getattr(self, what) * caller + self.air * somebody + (self.air - judge.ROOM) * 2e-5 * 10 ** (self.leak / 20) * caller
                air += 2e-5 * 10 ** (self.leak / 20) * caller + somebody
        if name in self.knocks:
            at = int(n * 0.4)
            shakes[at:at + 800] += 60 * rng.standard_normal(800) * np.exp(-np.arange(800) / 150)

        felt = np.fft.irfft(np.fft.rfft(hiss + self.feels * shakes) * judge.response(np.maximum(f, 100)) * np.minimum(f / 100, 1), n)
        output = (self.output if clock == "fast" else judge.OUTPUT) + {"magnet_1": self.magnet, "magnet_2": self.magnet / 2}.get(name, 0.0)
        left = air * judge.counts(judge.MIC_OUTPUT, 0)
        right = felt * judge.counts(output, 0) / 1000 if self.answers else left
        silent = (name in self.drops) & (abs(time - seconds / 2) < 1.5) | (name in self.flickers) & (time % 0.33 < 0.1)
        right = np.where(silent, left, right)   # the wire keeps the microphone's last bit
        if self.dead_mic:
            left = right                        # nobody speaks in the microphone's half of the clock, and the wire keeps the sensor's last bit
        factor = 10 ** (gain / 20)
        right = np.round(right * factor) if self.gain_first else np.round(right) * factor
        sound = np.clip(np.stack([np.round(left), right], axis=1), -32768, 32767).astype(np.int16)
        return judge.Recording(sound, rate, clock, gain, self.lost.get(name, 0))

    def typed(self, sheet: List[str]) -> str:
        """What somebody types who gets the share `words` of the digits right."""
        digits = [int(d) for d in (sheet[0] * 2)[7:37]]
        for i in np.random.default_rng(self.seed).permutation(30)[round(30 * self.words):]:
            digits[i] = (digits[i] + 5) % 10
        return "".join(map(str, digits))


def spectrum(bands: np.ndarray, f: np.ndarray) -> np.ndarray:
    """Per root hertz, for a voice on a phone line of which each band gets this much."""
    shape = np.exp(np.interp(np.log(f), np.log(judge.F), np.log(bands / np.sqrt(judge.WIDTH))))
    return np.where((f > judge.EDGES[0, 0]) & (f < judge.EDGES[-1, 1]), shape, 0.0)


def aloud(rng: np.random.Generator, x: np.ndarray, rate: float) -> np.ndarray:
    """Turns steady noise into syllables, about four a second, with a short stop after each sentence."""
    knots = np.arange(0, len(x) / rate + 0.3, 0.12)
    loudness = np.interp(np.arange(len(x)) / rate, knots, rng.normal(0, 6, len(knots)) - 40 * (knots % 3.6 > 3.1))
    x = x * 10 ** (loudness / 20)
    return x / x.std()


class MadeUpKit:
    """Stands in for the development kit."""

    def __init__(self, world: World):
        self.world = world

    def wire(self) -> Dict[str, List[int]]:
        return self.world.wire()

    def record(self, name: str, seconds: float, clock: str = "fast", gain: float = 20.0) -> judge.Recording:
        return self.world.record(name, seconds, clock, gain)


def listener(ask: Callable[[str], str], sheet: List[str]) -> Callable[[str], str]:
    """Answers what nobody can know in a rehearsal: the digits, and how far the volume was from the top. All other questions go to the person."""
    known = {"Type at least": World().typed(sheet), "How many presses": "4"}

    def answer(question: str) -> str:
        says = next((a for part, a in known.items() if part in question), None)
        if says is None:
            return ask(question)
        print(f"{question}{says}\n   The rehearsal has typed this by itself.")
        return says
    return answer
