#!/usr/bin/env python3
# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy", "pyserial"]
# ///
"""Tests judge.py and trial.py with made-up recordings, good and bad ones. Exits with status 1 if anything is wrong.

    uv run trial/test_judge.py

made_up.py says how the recordings come about. No real sensor, phone or voice was used, so these tests show that the
judging is right about the recordings it gets. They do not show how the sensor behaves.
"""
from __future__ import annotations

import contextlib
import io
import itertools
import os
import pty
import re
import struct
import sys
import tempfile
import threading
import tty
import wave
import zlib
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import judge  # noqa: E402
import trial  # noqa: E402
from judge import AGAIN, GO, LOUD_ONLY, NO_GO, pickup  # noqa: E402
from made_up import MadeUpKit, World  # noqa: E402

ALL_CALLS = [p for which in trial.CALLS for s in trial.CALLS[which] for p in s.parts]
ALL_SENSOR = [p for s in trial.SENSOR for p in s.parts]
SHEET = ["".join(map(str, np.random.default_rng(i).integers(0, 10, 60))) for i in range(8)]


def record(world: World, leave_out: Tuple[str, ...] = (), slow: bool = True) -> judge.Trial:
    """Every step of trial.py, in the made-up world. slow: does the kit record at the slow clock?"""
    parts = [p for p in ALL_SENSOR + ALL_CALLS if p.name not in leave_out and (slow or p.clock == "fast")]
    return judge.Trial({p.name: world.record(p.name, p.seconds, p.clock, p.gain) for p in parts}, world.wire(), {k: True for k in judge.CALLS}, SHEET, {k: world.typed(SHEET) for k in judge.CALLS}, "x", slow=slow)


# ---- whole trials: what is made up, and what the report must say -------------------------------------------------------
STRONG, STRONG_IF_LOUD = dict(normal=0.36, loud=1.54), dict(normal=0.16, loud=0.67)               # mg. sim/phone_call/pickup.py says how many it takes
MIDDLE = pickup.shaking(79.0, 0.0, 0.67, 1e-3, 0.25, 1.0)                                         # the phone for which pickup.needed() works that out
VOICES = {"voice as at the ear": pickup.SHARE, "voice as in the calculation": MIDDLE / pickup.together(MIDDLE)}
WEAK = dict(normal=0.03, loud=0.05, leak=55.0)            # hardly shakes, but the microphone hears the caller well
FINE = ["the kit records at 768 kHz as well as at 1280 kHz", "kept", "rounding: yes", "clock edge: yes", "stopped: yes", "half of the clock: yes", "as the card needs it", "1 Pa of sound: closed", "by 0.0 dB: no effect", "silent phone: no effect"]
TRIALS: List[Tuple[str, Dict, str, List[str]]] = [
    ("a phone that shakes the sensor well", STRONG, GO, FINE + ["-15.0 dBFS", "about equally well at both"]),
    ("a phone that shakes it well only at full volume", STRONG_IF_LOUD, LOUD_ONLY, FINE),
    ("a phone that hardly shakes", dict(normal=0.03, loud=0.1), NO_GO, FINE + ["dB too little", "second board"]),
    ("a phone that does not shake at all", dict(normal=0.0, loud=0.0), NO_GO, FINE),
    ("a voice just above the limit, with nothing to spare", dict(normal=0.23, loud=0.23), NO_GO, ["That is only", "the next sensor may be weaker"]),
    ("a sensor with twice the promised noise", dict(noise=2.0, normal=0.6, loud=1.54), GO, ["2.0 times as much"]),
    ("the same on a weaker phone", dict(noise=2.0, normal=0.28, loud=1.0), LOUD_ONLY, []),
    ("16 dB less output at the fast clock", dict(output=-31.0, **STRONG), GO, ["-31.0 dBFS", "rounding: yes", "kept", "equally well"]),
    ("the same, and the gain acts after the rounding", dict(output=-31.0, gain_first=False, **STRONG_IF_LOUD), LOUD_ONLY, ["rounding: no", "dB better at 768 kHz"]),
    ("a fast clock that is too noisy", dict(noisier={"fast": 5.0}, **STRONG), GO, ["with a clock of 768 kHz", "dB better at 768 kHz", "has to record phone calls at 768 kHz"]),
    ("a slow clock that is too noisy", dict(noisier={"slow": 5.0}, **STRONG), GO, ["with a clock of 1280 kHz", "dB better at 1280 kHz"]),
    ("a kit that cannot record at the slow clock", dict(slow=False, **STRONG), GO, ["with a clock of 1280 kHz", "does not record at 768 kHz", "an unknown number of mg", "1280 kHz: not measured", "lid: not clear"]),
    ("the same with 16 dB less output, and the gain acts after the rounding", dict(slow=False, output=-31.0, gain_first=False, normal=0.6, loud=2.0), GO, ["The gain comes too late"]),
    ("the same, and the hole in the lid is open", dict(slow=False, output=-31.0, air=100.0, **WEAK), AGAIN, ["through the air"]),
    ("a knock at one of the two clocks", dict(knocks=("normal_voice_slow",), normal=0.05), AGAIN, ["normal volume, while the caller was reading: something knocked"]),
    ("the sensor does not answer", dict(answers=False), AGAIN, ["the sensor by itself: both tracks are the same", "1280 kHz: not measured"]),
    ("the microphone does not answer", dict(dead_mic=True), AGAIN, ["both tracks are the same"]),
    ("a sensor that answers but feels nothing", dict(feels=0.001), AGAIN, ["the sensor hardly feels the tone"]),
    ("the phone's loudspeaker is on", dict(normal=15.0, loud=40.0, leak=78.0), AGAIN, ["through the air"]),
    ("the person at the phone speaks", dict(talker=78.0, normal=0.05, loud=0.1), AGAIN, ["through the air"]),
    ("somebody speaks more quietly, on a phone that hardly shakes", dict(talker=67.0, normal=0.02, loud=0.03), AGAIN, ["through the air"]),
    ("somebody speaks in the next room", dict(talker=42.0, **STRONG), GO, []),
    ("the hole in the lid is open", dict(air=100.0, **WEAK), AGAIN, ["hole in the sensor's lid is not closed", "1 Pa of sound: OPEN"]),
    ("the hole in the lid is open, and the output is 16 dB less", dict(air=100.0, output=-31.0), AGAIN, ["hole in the sensor's lid is not closed"]),
    ("a knock while the caller is silent", dict(knocks=("loud_pause",)), AGAIN, ["full volume, while the caller was silent: something knocked"]),
    ("a knock while the caller reads", dict(knocks=("normal_voice",), normal=0.05), AGAIN, ["normal volume, while the caller was reading: something knocked"]),
    ("the sensor falls silent for three seconds of the reading", dict(drops=("loud_voice",), **WEAK), AGAIN, ["full volume, while the caller was reading: both tracks are the same"]),
    ("the sensor falls silent for moments, as with a loose joint", dict(flickers=("loud_voice",), **WEAK), AGAIN, ["full volume, while the caller was reading: both tracks are the same"]),
    ("the same for three seconds of silence", dict(drops=("normal_pause",), **WEAK), AGAIN, ["normal volume, while the caller was silent: both tracks are the same"]),
    ("pieces get lost on the way", dict(lost={"loud_voice": 3}), AGAIN, ["3 pieces"]),
    ("a call so strong that the track is cut off", dict(loud=900.0), AGAIN, ["cut off at the top"]),
    ("something rattles in time with the voice, but nobody hears digits", dict(words=0.0, **STRONG), AGAIN, ["normal volume: the figures look good", "full volume: the figures look good"]),
    ("a listener who gets three digits in four", dict(words=0.75, **STRONG), AGAIN, ["of the typed digits are right. Either"]),
    ("a listener with three mistakes in thirty digits", dict(words=0.9, **STRONG), GO, ["90 % of the typed digits are right"]),
    ("a hand that rubs the board, on a weak phone", dict(hand=6.0, normal=0.1, loud=0.5), AGAIN, ["normal volume: hand, room and phone made", "full volume: hand, room and phone made"]),
    ("a hand that rubs the board, and full volume is clear all the same", dict(hand=6.0, normal=0.36, loud=5.0), AGAIN, ["normal volume: hand, room and phone made"]),
    ("a hand that rubs the board, and the caller is clear all the same", dict(hand=3.0, normal=2.0, loud=5.0), GO, ["dB more noise than the sensor by itself"]),
    ("a hand that settles while the caller reads, on a weak phone", dict(settles=10.0, **WEAK), NO_GO, []),
    ("a hand that settles while the caller reads, on a good phone", dict(settles=10.0, normal=0.6, loud=1.54), GO, []),
    ("a hand that presses harder while the caller reads, on a weak phone", dict(hand_reading=1.0, **WEAK), NO_GO, []),
    ("a hand that relaxes while the caller reads, on a good phone", dict(hand=2.0, hand_reading=0.5, normal=0.5, loud=1.54), GO, []),
    ("the sensor holds the data wire until its first clock edge", dict(before="driven"), GO, ["clock edge: NO", "short clock each time"]),
    ("the sensor holds the data wire whenever its clock stands still", dict(before="driven", after="driven"), GO, ["stopped: NO", "The card needs a change"]),
    ("the check of the wire gives no clear answer", dict(before="unclear", after="unclear"), GO, ["clock edge: not clear", "stopped: not clear"]),
    ("a sensor that also feels along the board", dict(along=-3.0), GO, ["3 and 7 dB weaker", "also feels movement along the board"]),
    ("a sensor that feels mainly along the board", dict(along=8.0), GO, ["Lying flat would not be its best position"]),
    ("a magnet changes the output", dict(magnet=5.0), GO, ["by 5.0 dB: it disturbs the sensor"]),
    ("the phone's magnets add noise", dict(phone_noise=6.0), GO, ["dB of noise with the board on the silent phone: they disturb"]),
    ("the tone gets louder in between", dict(tone_change=4.0), GO, ["-15.0 dBFS", "give or take 4"]),
    ("the tone gets much louder in between", dict(tone_change=9.0), GO, ["1280 kHz: not measured"]),
]


def run(story: str, world: Dict, verdict: str, words: List[str]) -> List[str]:
    got, text, _ = judge.judge(record(World(**{k: v for k, v in world.items() if k != "slow"}), slow=world.get("slow", True)))
    missing = [w for w in words if w not in text]
    return [] if got == verdict and not missing else [f"{story}: {got} instead of {verdict}, missing: {missing}\n{text}"]


def expect(*pairs: Tuple[bool, str]) -> List[str]:
    return [text for ok, text in pairs if not ok]


# ---- measuring --------------------------------------------------------------------------------------------------------
def one_call(world: World, clock: str = "fast") -> judge.Call:
    """At normal volume, with the names and lengths of trial.py."""
    pause, voice = (next(p for p in step.parts if p.clock == clock) for step in trial.CALLS["normal"])
    return judge.call(world.record(pause.name, pause.seconds, clock), world.record(voice.name, voice.seconds, clock), judge.OUTPUT)


def same_measure() -> List[str]:
    """The index of a recording must be the index that sim/phone_call/pickup.py calculates for the same shaking. It comes out a
    little lower, because some voice is left between the words. It must never come out much higher. The figure in mg may be
    further off for a voice that is far too weak, because little of it rises above the noise."""
    bad = []
    for mg, clock, (name, bands) in itertools.product((0.05, 0.1, 0.18, 0.36, 1.0, 3.0), judge.CLOCK, VOICES.items()):
        c, want = one_call(World(normal=mg, bands=bands), clock), pickup.index(pickup.NEW, mg * bands)
        if not -0.08 < c.index - want < 0.02 or not -0.2 - 0.01 / mg < c.mg / mg - 1 < 0.1:
            bad.append(f"{name}, {mg} mg, {clock} clock: index {c.index:.3f} instead of {want:.3f}, and {c.mg:.3f} mg")
    return bad


def limit_is_kept() -> List[str]:
    """Ten made-up voices each, a little too weak and strong enough. pickup.py says how many mg are needed, and MARGIN comes on top."""
    need = pickup.needed(pickup.NEW) * 10 ** (judge.MARGIN / 20)
    got = {f: [one_call(World(normal=need * f, seed=s, bands=VOICES["voice as in the calculation"]), clock).stands_out() for s in range(10) for clock in judge.CLOCK] for f in (0.9, 1.4)}
    return [] if not any(got[0.9]) and all(got[1.4]) else [str(got)]


def output_is_found() -> List[str]:
    bad = []
    for output in (-12.0, -15.0, -22.0, -31.0):
        got = judge.output_now(record(World(output=output), leave_out=tuple(p.name for p in ALL_CALLS)))
        if got is None or abs(got - output) > 0.2:
            bad.append(f"{output} dBFS for 1 g comes out as {got}")
    return bad


def noise_is_found() -> List[str]:
    bad = []
    for factor, name, clock in ((0.5, "towel", "fast"), (1.0, "towel", "fast"), (3.0, "towel", "fast"), (1.0, "towel_slow", "slow"), (3.0, "towel_slow", "slow")):
        n = judge.noise(World(noise=factor).record(name, 10, clock), judge.OUTPUT)
        bad += [f"{name}, {hz} Hz: {got:.2f} instead of {factor * pickup.NOISE[pickup.NEW][hz]:.2f}" for hz, got in n.items() if abs(got / factor / pickup.NOISE[pickup.NEW][hz] - 1) > 0.12]
    return bad


def digits_are_counted() -> List[str]:
    line, rng = SHEET[5], np.random.default_rng(99)
    said = (line * 3)[50:80]                    # over the end of the line, where it begins again
    guesses = [judge.made_out("".join(map(str, rng.integers(0, 10, 20))), SHEET) for _ in range(300)]
    cases = {"all right": (said, 1.0), "two unclear": ("??" + said[2:], 28 / 30), "one missing": (said[:10] + said[11:], 28 / 29), "one too many": (said[:10] + "7" + said[10:], 30 / 31), "none": ("", 0.0)}
    return [f"{name}: {judge.made_out(typed, SHEET):.3f} instead of {want:.3f}" for name, (typed, want) in cases.items() if abs(judge.made_out(typed, SHEET) - want) > 0.001] + expect((max(guesses) < judge.RIGHT - 0.05, f"guessing gets {max(guesses):.2f}"))


# ---- cases that a single made-up world does not cover -----------------------------------------------------------------
def wire_comes_off_during_the_calls() -> List[str]:
    """The nastiest case: everything was fine, and then the sensor's track holds the caller's voice, copied from the microphone."""
    t, dead = record(World()), World(answers=False, leak=55.0)
    for p in ALL_CALLS:
        t.recordings[p.name] = dead.record(p.name, p.seconds, p.clock)
    verdict, text, _ = judge.judge(t)
    fooled = judge.call(t.recordings["loud_pause"], t.recordings["loud_voice"], judge.OUTPUT)
    return expect((verdict == AGAIN and "both tracks are the same" in text, text), (fooled.stands_out(), f"the case is not nasty enough: index {fooled.index:.2f}"))


def ears_count() -> List[str]:
    t, weak = record(World()), record(World(normal=0.1, loud=0.15))
    t.heard["loud"] = False
    a = judge.judge(t)[:2]
    t.heard["loud"] = True
    del t.typed["normal"]
    b = judge.judge(t)[:2]
    t.typed["normal"] = ""
    c = judge.judge(t)[:2]
    d = judge.judge(weak)[:2]
    return expect((a[0] == AGAIN and "did not hear" in a[1], a[1]), (b[0] == AGAIN and "nobody has typed the digits yet" in b[1], b[1]), (c[0] == AGAIN and "only 0 % of the typed digits" in c[1], c[1]),
                  (d[0] == NO_GO and d[1].count("People need less than a speech recogniser") == 2, d[1]))


def excused_only_once() -> List[str]:
    """What hides the caller a second time belongs to the answer."""
    out = []
    for world, second in ((dict(words=0.3, **STRONG), NO_GO), (dict(hand=6.0, normal=0.1, loud=0.5), NO_GO), (dict(hand=6.0, normal=0.36, loud=5.0), LOUD_ONLY), (dict(knocks=("normal_voice",), normal=0.05), AGAIN)):
        t = record(World(**world))
        first, _, figures = judge.judge(t)
        t.hidden += figures["something hid the caller"]
        got, text, _ = judge.judge(t)
        out += expect((first == AGAIN and got == second, f"{world}: {first}, then {got} instead of {second}\n{text}"))
    return out


def something_missing() -> List[str]:
    a = judge.judge(record(World(), leave_out=("loud_pause", "loud_voice")))
    one_clock = judge.judge(record(World(), leave_out=("normal_voice_slow",)))
    swapped = judge.judge(record(World(normal=1.5, loud=0.05)))
    without = {name: judge.judge(record(World(), leave_out=(name,))) for name in judge.FIRST}
    optional = judge.judge(record(World(), leave_out=("phone", "tone_slow", "magnet_1", "edge_2")))
    empty = judge.judge(judge.Trial())
    stopped = judge.judge(record(World(tone_stops=("edge_1",))))
    return expect((a[0] == AGAIN and "full volume is missing" in a[1], a[1]), (one_clock[0] == AGAIN and "normal volume is missing" in one_clock[1], one_clock[1]), (swapped[0] == AGAIN and "Check the volume" in swapped[1], swapped[1]), *((v == AGAIN and f"{judge.FIRST[name]}: nothing was recorded" in text, text) for name, (v, text, _) in without.items()),
                  (optional[0] == GO and "1280 kHz: not measured" in optional[1], optional[1]), (empty[0] == AGAIN, empty[1]), ("Direction" not in stopped[1], "a tone that has stopped counts as a direction the sensor does not feel"))


def files_come_back() -> List[str]:
    t = record(World(), leave_out=("magnet_1",))
    t.presses = 3
    with tempfile.TemporaryDirectory() as td:
        judge.save(Path(td) / "x", t)
        text = judge.finish(Path(td) / "x", judge.load(Path(td) / "x"))[1]
        names = {f.name for f in (Path(td) / "x").iterdir()}
    return expect((text == judge.judge(t)[1] and "(3 presses of the volume key below full volume)" in text, "the report changes when the trial is read back from its files"), ({"report.txt", "report.json", "notes.json", "listen_normal.wav", "listen_loud.wav"} <= names, f"files: {names}"))


def the_files_to_send() -> List[str]:
    with tempfile.TemporaryDirectory() as td:
        trial.make_tone(Path(td) / "tone.wav", minutes=1)
        with wave.open(str(Path(td) / "tone.wav"), "rb") as w:
            x, rate = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(float), w.getframerate()
        trial.make_sheet(Path(td) / "digits.txt")
        sheet = trial.read_sheet(Path(td) / "digits.txt")
    r = judge.Recording(np.stack([x, x], axis=1)[:rate * 10], rate, gain=0)
    return expect((np.ptp(judge.level(r)) < 0.1 and judge.tones(r).std(axis=0).max() < 0.1, f"the tones are not equal or not steady: {judge.level(r)}"), (np.abs(x).max() < 32700, "the tone file is cut off"), (len(x) == 60 * rate, "length"),
                  (len(set(sheet)) == len(trial.COLOURS) and all(len(l) == 60 and not re.search(r"(\d)\1", l + l[0]) for l in sheet), f"{sheet}"))


# ---- trial.py: the person ---------------------------------------------------------------------------------------------
class Clumsy(MadeUpKit):
    """Makes one mistake after the other in the recordings named here."""

    def __init__(self, world: World, mistakes: Dict[str, list]):
        super().__init__(world)
        self.mistakes, self.made = mistakes, []

    def record(self, name, seconds, clock="fast", gain=20.0):
        self.made.append(name)
        if self.mistakes.get(name):
            what = self.mistakes[name].pop(0)
            if isinstance(what, BaseException):
                raise what
            return World(**what).record(name, seconds, clock, gain)
        return super().record(name, seconds, clock, gain)


class Person:
    """Answers the questions. answers: part of the question -> what to say, one after the other. Otherwise yes, but one round of calls is enough."""

    def __init__(self, folder: str, phone: str = "Fox 7", board: str = "1", answers: Dict[str, List] = {}):
        self.folder, self.phone, self.board, self.answers, self.asked = Path(folder), phone, board, answers, []

    def __call__(self, question: str) -> str:
        self.asked.append(question)
        if len(self.asked) > 200:
            raise RuntimeError(f"the program asks without end: {question}")
        for part, says in self.answers.items():
            if part in question and says:
                says = says.pop(0)
                if isinstance(says, BaseException):
                    raise says
                return says
        if "Type at least" in question:
            return World().typed(trial.read_sheet(self.folder / "digits.txt"))
        return self.phone if "phone called" in question else self.board if "two boards" in question else "4" if "How many presses" in question else "n" if "both calls again" in question else "y" if "[y/n]" in question else ""

    def count(self, part: str) -> int:
        return sum(part in q for q in self.asked)


def play(kit: MadeUpKit, person: Person, *args: str) -> str:
    with contextlib.redirect_stdout(io.StringIO()) as shown:
        try:
            trial.main(list(args), person, person.folder, kit, lambda s: None)
        except KeyboardInterrupt:
            pass
    return shown.getvalue()


def names(parts) -> List[str]:
    return [p.name for p in parts]


def leads_through() -> List[str]:
    """First phone with mistakes and a stop in between, then a second phone, all as one evening."""
    with tempfile.TemporaryDirectory() as td:
        novice = Person(td)
        demo = play(None, novice, "--demo")
        first = Clumsy(World(), {"phone": [trial.KitError("the kit stopped sending"), dict(knocks=("phone",))], "normal_voice": [KeyboardInterrupt()]})
        me = Person(td)
        a = play(first, me)
        made = len(first.made)
        b = play(first, Person(td, "fox 7"))
        second = Clumsy(World(**STRONG_IF_LOUD), {})
        c = play(second, Person(td, "Owl 3"))
        resumed = Clumsy(World(), {})
        d = play(resumed, Person(td, "Owl 3"))
        reports = {f.parent.name[11:]: f.read_text() for f in Path(td).glob("20*/report.txt")}
        rehearsal = (Path(td) / "rehearsal/report.txt").read_text()
    return expect(
        (rehearsal.startswith("REHEARSAL") and "GO: on this phone" in rehearsal and demo.count("The rehearsal has typed this by itself") == 3, rehearsal),
        ("Read each step and press Enter. Where it says [y/n], type y" in demo.split("1. The sensor")[0] and all("Press Enter when" in q or "[y/n]" in q for q in novice.asked), f"the rehearsal does not say at its start what to press, or asks for more: {novice.asked}"),
        ("the kit stopped sending" in a and "something knocked" in a and me.count("repeat this step") == 2, "mistakes are not explained, or the step is not repeated"),
        ("measured before" not in "".join(me.asked), "the recordings of a rehearsal are offered for a real trial"),
        (first.made[made:] == names(ALL_CALLS), f"after a stop in the middle of a call it goes on with {first.made[made:]}"),
        ("GO: on this phone" in b and reports.get("fox-7_board-1", "").startswith("Phone: Fox 7, board 1"), f"{list(reports)}: {b[-1500:]}"),
        (second.made == ["phone"] + names(ALL_CALLS) and LOUD_ONLY in c and "measured with the phone Fox 7" in c and "-15.0 dBFS" in c, f"second phone: {second.made}\n{c[-1500:]}"),
        (resumed.made == [] and LOUD_ONLY in d, f"a finished trial is made again: {resumed.made}"))


def repeats_calls() -> List[str]:
    """At once or the next time, after TRY AGAIN and after a result."""
    speaks = dict(talker=80.0)
    with tempfile.TemporaryDirectory() as td:
        kit = Clumsy(World(), {"normal_voice": [speaks, speaks]})
        a = play(kit, Person(td, answers={"both calls again": ["y", "n"]}))
        once = kit.made.count("loud_voice")
        b = play(kit, Person(td, answers={"both calls again": ["y", "y", "n"]}))
    return expect((a.count("TRY AGAIN: this trial") == 2 and once == 2, f"{once} calls\n{a[-1500:]}"), (b.count("TRY AGAIN: this trial") == 1 and b.count("GO: on this phone") == 2 and kit.made.count("loud_voice") == 4 and kit.made.count("towel") == 1, f"{kit.made}\n{b[-1500:]}"))


def volume_is_set_by_ear() -> List[str]:
    """The person counts once how far the comfortable volume is below full volume. A call that is made again gets the same volume, also with the other board."""
    said, by_ear = "({} presses of the volume key below full volume)".format, "sounds comfortable, neither loud nor faint"
    with tempfile.TemporaryDirectory() as td:
        def go(phone: str, counted: List[str], mistakes: Dict[str, list] = {}, board: str = "1", rounds: List[str] = ["y", "n"]) -> Tuple[str, int]:
            me = Person(td, phone, board, {"How many presses": list(counted), "both calls again": list(rounds)})
            return " ".join(play(Clumsy(World(), mistakes), me).split()), me.count("How many presses")

        a, asked_a = go("Fox 7", ["four", "21", "5"], {"loud_pause": [dict(knocks=("loud_pause",))]})
        b, asked_b = go("Fox 7", [], board="2", rounds=["n"])
        c, asked_c = go("Owl 3", ["", ""])
        d, asked_d = go("Elk 1", ["0"])
        go("Bat 4", ["2"], {"loud_pause": [KeyboardInterrupt()]})
        e, asked_e = go("Bat 4", [], rounds=["n"])
    return expect((asked_a == 3 and a.count("not a number from 0 to 20") == 2 and a.count(said(5)) == 2 and a.count(by_ear) == 1 and "press the volume-down key 5 times. That sounded comfortable last time." in a, f"counted 5, asked {asked_a} times\n{a[-2500:]}"),
                  (asked_b == 0 and by_ear not in b and "press the volume-down key 5 times" in b and said(5) in b, f"other board, asked {asked_b} times\n{b[-1500:]}"),
                  (asked_c == 2 and c.count(by_ear) == 2 and "of the volume key below" not in c, f"not counted, asked {asked_c} times\n{c[-1500:]}"),
                  (asked_d == 1 and d.count("(the same as full volume)") == 2 and "Turn the volume up all the way. That sounded comfortable last time." in d, f"full volume is comfortable, asked {asked_d} times\n{d[-1500:]}"),
                  (asked_e == 0 and said(2) in e, f"stopped after counting, asked {asked_e} times\n{e[-1500:]}"))


def noise_is_excused_once() -> List[str]:
    with tempfile.TemporaryDirectory() as td:
        person = Person(td, answers={"both calls again": ["y", "n"]})
        a = play(Clumsy(World(hand=6.0, normal=0.1, loud=0.5), {}), person)
    return expect((a.count("TRY AGAIN: this trial") == 1 and a.count("NO GO: on this phone") == 1, a[-2500:]))


def asks_for_digits() -> List[str]:
    """Too few digits, letters, and digits in another script. Then a stop, and only the digits are left."""
    with tempfile.TemporaryDirectory() as td:
        kit = Clumsy(World(), {})
        a = play(kit, Person(td, answers={"Type at least": ["1234", "hello there, this is no digit", KeyboardInterrupt()]}))
        made = len(kit.made)
        right = World().typed(trial.read_sheet(Path(td) / "digits.txt"))
        b = play(kit, Person(td, answers={"Type at least": [" ".join(right).translate(str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")), ""]}))
    return expect((a.count("at least 20 are needed") == 2, a[-800:]), (len(kit.made) == made, f"records again: {kit.made[made:]}"), ("100 % of the typed digits are right" in b and "only 0 % of the typed digits are right" in b, b[-1500:]))


def gives_up() -> List[str]:
    """Steps for the open questions can be left out, and are not offered again. The others cannot: the trial ends there, with a report."""
    with tempfile.TemporaryDirectory() as td:
        quiet = Clumsy(World(tone_stops=("magnet_1", "edge_1", "edge_2")), {"normal_pause": [KeyboardInterrupt()]})
        a = play(quiet, Person(td, answers={"go on without it": ["s", "s", "s"]}))
        made = len(quiet.made)
        b = play(quiet, Person(td))
        deaf = Clumsy(World(feels=0.001), {})
        c = play(deaf, Person(td, "Owl 3", "2", answers={"stop here": ["", "s"]}))
    return expect((quiet.made[made:] == names(ALL_CALLS) and "GO: on this phone" in b and "Direction" not in b, f"{quiet.made[made:]}\n{b[-1500:]}"),
                  (deaf.made == ["towel", "towel_slow", "phone"] + 2 * ["tone_1", "tone_slow", "tone_2"] and "TRY AGAIN" in c and "take your second board" in c, f"{deaf.made}\n{c[-1500:]}"))


def keeps_trials_apart() -> List[str]:
    """Names in any script, two boards, and a new start for the same phone. Every trial has a folder of its own."""
    with tempfile.TemporaryDirectory() as td:
        for person in (Person(td, "小米 14"), Person(td, "Телефон"), Person(td, "Fox/7"), Person(td, "Fox 7"), Person(td, "Fox 7", "2"), Person(td, "Fox 7", answers={"Go on with them": ["n"]})):
            shown = play(Clumsy(World(), {}), person)
        found = {f.parent.name[11:]: judge.load(f.parent) for f in Path(td).glob("*/notes.json")}
    want = {"小米-14_board-1": "小米 14", "телефон_board-1": "Телефон", "fox-7_board-1": "Fox/7", "fox-7_board-1_2": "Fox 7", "fox-7_board-2": "Fox 7", "fox-7_board-1_3": "Fox 7"}
    return expect(({k: t.phone for k, t in found.items()} == want, f"{ {k: t.phone for k, t in found.items()} }"), (found["fox-7_board-2"].measured_with == "", "takes the first board's recordings for the second board"), ("GO: on this phone" in shown, shown[-1500:]))


def open_hole_is_noticed_at_once() -> List[str]:
    with tempfile.TemporaryDirectory() as td:
        a = play(Clumsy(World(air=100.0), {}), Person(td, answers={"stop here": ["", "s"]}))
        kit = Clumsy(World(), {})
        b = play(kit, Person(td))
    return expect((a.count("the hole in the sensor's lid is not closed. If a second try") == 2 and "TRY AGAIN" in a, a[-1500:]), (kit.made == names(ALL_SENSOR + ALL_CALLS) and "everything is recorded again" in b and "GO: on this phone" in b, f"{kit.made}\n{b[-1500:]}"))


def slow_clock_may_fail() -> List[str]:
    """Nordic does not list the slow clock. If the kit cannot use it, the trial goes on without, and so does the next phone."""
    fast = names(p for p in ALL_CALLS if p.clock == "fast")
    with tempfile.TemporaryDirectory() as td:
        silent = Clumsy(World(), {"towel_slow": [trial.KitError("the kit says: error the sound port does not start")] * 9})
        a = play(silent, Person(td, answers={"go on without the clock of 768 kHz": ["", "s"]}))
        next_phone = Clumsy(World(), {})
        play(next_phone, Person(td, "Owl 3"))
        garbled = Clumsy(World(), {"tone_slow": [dict(feels=0.001)] * 9})
        b = play(garbled, Person(td, "Fox 7", "2", answers={"go on without the clock of 768 kHz": ["", "s"]}))
    return expect((silent.made == 2 * ["towel", "towel_slow"] + ["phone", "tone_1", "tone_2"] + names(ALL_SENSOR)[6:] + fast and a.count("the sound port does not start") == 2 and "GO: on this phone" in a and "does not record at 768 kHz" in a, f"{silent.made}\n{a[-2000:]}"),
                  (next_phone.made == ["phone"] + fast, f"next phone: {next_phone.made}"), (garbled.made[-len(fast):] == fast and garbled.made.count("tone_slow") == 2 and "does not record at 768 kHz" in b, f"{garbled.made}\n{b[-2000:]}"))


def wire_check_does_not_block() -> List[str]:
    """If the check of the wires gives no answer, the recordings decide."""
    with tempfile.TemporaryDirectory() as td:
        a = play(Clumsy(World(after="unclear"), {}), Person(td, answers={"go on without this check": ["", "s"]}))
    return expect((a.count("the rest of the result is not clear") == 2 and "GO: on this phone" in a and "stopped: not clear" in a, a[-1500:]))


# ---- trial.py: the wire to the kit ------------------------------------------------------------------------------------
class FarEnd(threading.Thread):
    """The other end of a serial line, which behaves like trial/firmware/src/main.c. faults: one for each recording."""

    def __init__(self, faults: List[str], greeting: str = "ok voxcard-trial 1 samples 1600 ticks 32768"):
        super().__init__(daemon=True)
        self.line, end = pty.openpty()
        tty.setraw(end)
        self.path, self.faults, self.greeting, self.sound = os.ttyname(end), faults, greeting, World().record("loud_voice", 3).sound
        self.start()

    def say(self, data: bytes) -> None:
        while data:
            data = data[os.write(self.line, data[:4096]):]

    def run(self) -> None:
        typed = b""
        while True:
            try:
                typed += os.read(self.line, 100)
            except OSError:
                return
            while b"\n" in typed:
                line, typed = typed.split(b"\n", 1)
                if line:
                    self.command(line.decode("ascii", "replace"))

    def command(self, line: str) -> None:
        if line == "info":
            self.say(self.greeting.encode() + b"\n")
        elif line == "wire":
            self.say("".join(f"wire {k} {' '.join(map(str, v))}\n" for k, v in World().wire().items()).encode() + b"ok\n")
        elif m := re.fullmatch(r"record (1280|768) 40 \d+ 1 (\d+)", line):
            self.record(int(m[1]), int(m[2]), self.faults.pop(0) if self.faults else "")
        else:
            self.say(b"error unknown command\n")

    def record(self, khz: int, count: int, fault: str) -> None:
        if fault == "refuses":
            return self.say(b"error a number is out of range\n")
        self.say(b"sound %d\n" % count)
        rate = next(judge.RATE[clock] for clock in judge.CLOCK if judge.CLOCK[clock] == khz)
        number, sent, start = 0, 0, 2 ** 32 - 9000              # the tick counter runs over in the middle
        while number < count:
            sound = self.sound[sent * 1600:(sent + 1) * 1600].astype("<i2").tobytes()
            check = zlib.crc32(sound) ^ (fault == "damaged" and sent == 15)
            ticks = (start + round((number + 1) * 1600 * 32768 / rate)) % 2 ** 32
            self.say(b"VXT1" + struct.pack("<3I", number, ticks, check) + (sound[:1000] if fault == "stops" and sent == 12 else sound))
            if fault == "stops" and sent == 12:
                return
            sent, number = sent + 1, number + (4 if fault == "slow computer" and sent == 20 else 1)
            if fault == "gives up" and sent == 14:
                return self.say(b"error the computer stopped listening\n")
        self.say(b"ok\n")


class Unplugged:
    """A port whose cable has come off. Clearing it raises an error that is no OSError, as on some systems."""
    in_waiting = 0

    def reset_input_buffer(self) -> None:
        raise ValueError("the cable is gone")


def talks_to_the_kit() -> List[str]:
    far = FarEnd(["", "damaged", "slow computer", "stops", "", "gives up", "refuses", ""])
    kit, got = trial.Kit(far.path, patience=0.4), []
    wire = kit.wire()
    for _ in range(8):
        try:
            got.append(kit.record("x", 2, "fast", 20.0))
        except trial.KitError as e:
            got.append(str(e))
    fine = [g for g in (got[0], got[4], got[7]) if isinstance(g, judge.Recording) and g.lost == 0 and g.sound.shape == (32000, 2) and (g.sound == far.sound[16000:48000]).all() and abs(g.rate - 16000) < 1]
    slow = kit.record("x", 2, "slow", 0.0)
    lost = [g.lost if isinstance(g, judge.Recording) else g for g in got[1:3]]
    said = []
    kit.port = Unplugged()
    for k in (kit, trial.Kit(FarEnd([], "ok some other program").path, patience=0.2)):
        try:
            k.wire()
            said.append("no error")
        except trial.KitError as e:
            said.append(str(e))
    again = kit.wire()
    return expect((wire == again == World().wire(), f"wire: {wire}, {again}"), (len(fine) == 3, f"good recordings: {len(fine)} of 3\n{[g if isinstance(g, str) else (g.lost, g.rate, g.sound.shape) for g in got]}"), (lost == [1, 3], f"one damaged and three lost blocks come out as {lost}"),
                  (got[3] == "the kit stopped sending", f"stops: {got[3]}"), ("stopped listening" in str(got[5]) and "out of range" in str(got[6]), f"{got[5]}, {got[6]}"), (abs(slow.rate - 12000) < 1, f"slow clock: {slow.rate}"),
                  (said == ["the kit was gone for a moment", trial.CHECK], f"cable off, and a stranger: {said}"))


def speaks_the_same_language() -> List[str]:
    """The words that both programs use must be the same in the kit's program."""
    c = (HERE / "firmware/src/main.c").read_text(encoding="utf-8")
    want = ['"ok voxcard-trial 1 samples %u ticks %u\\n"', "#define SAMPLES 1600 ", '"VXT1"', '"sound %u\\n"', '"wire %s %u %u %u\\n"', '"wire %s_high %u %u %u\\n"', '"wire %s_low %u %u %u\\n"', 'say("ok\\n")', '"error %s\\n"',
            'watch_at_rest("before")', 'watch_at_rest("after")', 'watch_with_clock("sensor", false)', 'watch_with_clock("both", true)', "crc32_ieee", "value[0] != 1280 && value[0] != 768", "NRF_PDM_RATIO_80X : NRF_PDM_RATIO_64X",
            "char mark[4];\n\tuint32_t number;", "uint32_t ticks;", "uint32_t crc;", "int16_t sound[2 * SAMPLES];"]
    return [f"main.c no longer says {w}" for w in want if w not in c]


SINGLE = [same_measure, limit_is_kept, output_is_found, noise_is_found, digits_are_counted, wire_comes_off_during_the_calls, ears_count, excused_only_once, something_missing, files_come_back, the_files_to_send,
          leads_through, repeats_calls, volume_is_set_by_ear, noise_is_excused_once, asks_for_digits, gives_up, keeps_trials_apart, open_hole_is_noticed_at_once, slow_clock_may_fail, wire_check_does_not_block, talks_to_the_kit, speaks_the_same_language]


def attempt(f, *args) -> List[str]:
    try:
        return f(*args)
    except Exception as e:
        import traceback
        return [f"{e!r}\n{traceback.format_exc()}"]


def main() -> None:
    bad = 0
    with ProcessPoolExecutor(min(4, os.cpu_count() or 1)) as pool:
        jobs = [(f.__name__.replace("_", " "), pool.submit(attempt, f)) for f in SINGLE] + [(f"{t[2]}: {t[0]}", pool.submit(attempt, run, *t)) for t in TRIALS]
        for name, job in jobs:
            problems = job.result()
            bad += bool(problems)
            print(("WRONG " if problems else "ok    ") + name + "".join(f"\n      {p}" for p in problems))
    print(f"{len(jobs) - bad} of {len(jobs)} tests passed")
    raise SystemExit(1 if bad else 0)


if __name__ == "__main__":
    main()
