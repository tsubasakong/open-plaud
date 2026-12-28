#!/usr/bin/env python3
# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy", "pyserial"]
# ///
"""Leads you through the trial step by step, makes the recordings and judges them.

    uv run trial/trial.py            with the development kit
    uv run trial/trial.py --demo     a rehearsal without any hardware. Every recording in it is made up

README.md beside this file says what to buy and how to put it together. The recordings stay on this computer, in
trial/results. They hold the voice of the person who calls you, so ask before you pass them on.
"""
from __future__ import annotations

import datetime
import random
import re
import struct
import sys
import textwrap
import time
import wave
import zlib
from pathlib import Path
from typing import Callable, Dict, List, NamedTuple, Optional, Tuple

import numpy as np

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import judge  # noqa: E402

SAMPLES = 1600                                  # of both tracks in one block from the kit
USB = (0x2FE3, 0x0004)                          # what the kit's program calls itself on USB
WATCHED = {"before", "sensor_high", "sensor_low", "after", "both_high", "both_low"}
CHECK = """The kit does not answer. Check that
  - both USB cables are plugged in, one into each USB socket of the kit
  - the kit's power switch is on ON, and a light on the kit is lit
  - voxtrial.hex is on the kit (step 4 in README.md)
  - no other program is using the kit
Then switch the kit off and on again, and wait a few seconds."""


# ---- the kit --------------------------------------------------------------------------------------------------------
class KitError(Exception):
    pass


class Kit:
    """Talks to the program in trial/firmware over the kit's USB socket. If the cable comes off, the next command looks for the kit again."""

    def __init__(self, name: Optional[str] = None, patience: float = 3.0):
        self.name, self.patience, self.port = name, patience, None     # name: only for the tests

    def find(self) -> None:
        import serial
        from serial.tools import list_ports
        for name in [self.name] if self.name else [p.device for p in list_ports.comports() if (p.vid, p.pid) == USB]:
            try:
                self.port = serial.Serial(name, 115200, timeout=self.patience, write_timeout=self.patience)
                if self.answers():
                    return
                self.port.close()
            except OSError:
                pass
            self.port = None
        raise KitError(CHECK)

    def answers(self) -> bool:
        """Is the trial's program there, and is it waiting for a command? Skips whatever an interrupted recording has left in the wire."""
        try:
            self.port.reset_input_buffer()
        except Exception as e:                  # if the cable came off, this can be a termios.error, which is no OSError
            raise OSError(str(e)) from e
        self.port.write(b"\ninfo\n")            # the first line break ends a command that was cut off
        seen, patient_until = b"", time.monotonic() + 2
        while data := self.port.read(max(1, self.port.in_waiting)):
            seen = (seen + data)[-200:]
            if re.search(rb"ok voxcard-trial 1 samples 1600 ticks 32768\r?\n$", seen):
                return True
            if time.monotonic() > patient_until:
                print("   The kit is still busy with an earlier recording. Wait half a minute ...", flush=True)
                patient_until = float("inf")
        return False

    def command(self, line: str) -> None:
        try:
            if self.port is None or not self.answers():
                self.find()
            self.port.write(line.encode() + b"\n")
        except OSError:
            self.port = None
            raise KitError("the kit was gone for a moment")

    def read(self, size: int) -> bytes:
        try:
            data = self.port.read(size)
        except OSError:
            self.port, data = None, b""
        if len(data) < size:
            raise KitError("the kit stopped sending")
        return data

    def line(self) -> str:
        text = b""
        while not text.endswith(b"\n"):
            text += self.read(1)
        return text.decode("ascii", "replace").strip()

    def wire(self) -> Dict[str, List[int]]:
        self.command("wire")
        out: Dict[str, List[int]] = {}
        while (line := self.line()) != "ok":
            if not (m := re.fullmatch(r"wire (\w+) (\d+) (\d+) (\d+)", line)):
                raise KitError(f"the kit says: {line}")
            out[m[1]] = [int(n) for n in m.groups()[1:]]
        if out.keys() != WATCHED:
            raise KitError("the check of the wires is incomplete")
        return out

    def record(self, name: str, seconds: float, clock: str = "fast", gain: float = 20.0) -> judge.Recording:
        """One second more than asked for, because the parts need a moment to settle. That second is thrown away."""
        count = int(np.ceil((seconds + 1) * judge.RATE[clock] / SAMPLES))
        self.command(f"record {judge.CLOCK[clock]} 40 {40 + round(2 * gain)} 1 {count}")
        if (line := self.line()) != f"sound {count}":
            raise KitError(f"the kit says: {line}")
        blocks = []
        while (start := self.read(3)) == b"VXT":        # not four letters at once, because the last line is only "ok" and a line break
            number, ticks, check = struct.unpack("<x3I", self.read(13))
            sound = self.read(SAMPLES * 4)
            if zlib.crc32(sound) == check:
                blocks.append((number, ticks, sound))
        if start != b"ok\n":
            raise KitError(f"the kit says: err{self.line()}" if start == b"err" else "the recording arrived damaged")
        if len(blocks) < 5:
            raise KitError("the recording is nearly empty")
        (n0, t0, _), (n1, t1, _) = blocks[0], blocks[-1]
        rate = (n1 - n0) * SAMPLES * 32768 / ((t1 - t0) % 2 ** 32)
        sound = np.frombuffer(b"".join(s for n, _, s in blocks if n * SAMPLES > 0.99 * rate), "<i2").reshape(-1, 2)
        return judge.Recording(sound, rate, clock, gain, max(count, n1 + 1) - len(blocks))


# ---- the steps ------------------------------------------------------------------------------------------------------
class Part(NamedTuple):
    name: str                                   # judge.KIND says what it has to be like
    seconds: int
    clock: str = "fast"
    gain: int = 20


class Step(NamedTuple):
    title: str
    text: str
    parts: List[Part]
    optional: bool = False                      # answers an open question, and the verdict does not need it


ON_THE_PHONE = Step("On the silent phone", "Lay the phone on the towel, screen down and without its case. Let the board snap onto the back of the phone, parts up.", [Part("phone", 10)], True)
SENSOR = [
    Step("The sensor by itself", "Lay the board on a folded towel, parts up. Leave the phone aside. Do not touch the table.", [Part("towel", 10), Part("towel_slow", 10, "slow")]),
    ON_THE_PHONE,
    Step("A steady tone", "Play tone.wav on the phone at about half volume, through its loudspeaker. Lay the phone back on the towel, screen down, with the board on it. If the tone stops when the screen goes dark, switch off the phone's automatic lock.",
         [Part("tone_1", 5, "fast", 0), Part("tone_slow", 5, "slow", 0), Part("tone_2", 5, "fast", 0)]),
    Step("A strong magnet", "Leave the tone on and the board where it is. Tape the small magnet to the end of a wooden or plastic ruler. Hold it over the sensor, about a pencil's thickness above it. It must not touch.",
         [Part("magnet_1", 5, "fast", 0)], True),
    Step("The magnet's other side", "Tape the magnet to the ruler the other way round, and hold it over the sensor again.", [Part("magnet_2", 5, "fast", 0)], True),
    Step("The hole in the sensor's lid", "Leave the tone on. If it has ended, start it again. Take the board off the phone and lay it on the towel by itself, parts up. Hold the phone in your hand, a hand's width above the board.", [Part("air", 5)]),
    Step("Standing on edge 1", "Leave the tone on. Lay the phone on the towel, screen down. Stand the board upright on the lower end of the phone, away from the phone's magnets, on the edge marked 'edge 1'. Press it down firmly with two fingers.",
         [Part("edge_1", 5, "fast", 0)], True),
    Step("Standing on edge 2", "The same on the edge marked 'edge 2'.", [Part("edge_2", 5, "fast", 0)], True),
]


def call_steps(which: str, title: str, text: str) -> List[Step]:
    both = lambda part, seconds: [Part(f"{which}_{part}", seconds), Part(f"{which}_{part}_slow", seconds, "slow")]
    return [Step(f"{title}, the caller is silent", f"{text} Ask the caller to be silent for half a minute. Do not touch the board, and keep still until both recordings have ended.", both("pause", 10)),
            Step(f"{title}, the caller reads", "Say: 'Please read the {colour} line.' The caller reads its digits aloud, again and again without a break, until you say 'stop'. "
                 "As soon as you hear the first digits, press Enter. Then nobody else speaks, not even you, until both recordings have ended.", both("voice", 20))]


CALLS = {
    "normal": call_steps("normal", "Call at normal volume", "Stop the tone. Let the board snap onto the back of the phone, without a case in between. Ask somebody in another place to call you. Both of you need a quiet room. Hold the phone to your ear as in any call, with its loudspeaker off. {volume}"),
    "loud": call_steps("loud", "Call at full volume", "Stay in the call, or ask for a new one. {volume} Hold the phone to your ear as before, with its loudspeaker off."),
}


def set_volume(which: str, presses: Optional[int]) -> str:
    """By calculation, nothing matters more than how loud the call is, and half volume is something else on every phone. So the ear decides. A call that is made again gets the same volume."""
    if which == "loud":
        return "Press the volume-up key until the volume is all the way up" + (", and count the presses." if presses is None else ".")
    if presses is None:
        return "Let the caller talk for a moment, and set the volume so that the voice sounds comfortable, neither loud nor faint."
    down = f", then press the volume-down key {presses} time{'s' * (presses != 1)}" if presses else ""
    return f"Turn the volume up all the way{down}. That sounded comfortable last time."


class Session:
    """One phone with one board. ask and wait are replaced in the tests."""

    def __init__(self, kit, folder: Path, trial: judge.Trial, ask: Callable[[str], str], wait: Callable[[int], None]):
        self.kit, self.folder, self.trial, self.ask, self.wait = kit, folder, trial, ask, wait
        self.count, self.colours = 0, []

    def save(self) -> None:
        judge.save(self.folder, self.trial)

    def yes(self, question: str) -> bool:
        return yes(self.ask, question)

    def wires(self) -> None:
        print("\nChecking the five wires. Leave the board alone for a few seconds.")
        while True:
            try:
                self.trial.wire = self.kit.wire()
                found = judge.on_the_wire(self.trial.wire)
                if found["sensor_high"] == "driven" and "unclear" not in found.values():
                    print("   The sensor answers.")
                    return
                print("   The sensor does not answer. Compare the five wires with the names printed on both boards." if found["sensor_high"] != "driven" else "   The sensor answers, but the rest of the result is not clear.")
            except KitError as e:
                print(f"   {e}")
            if self.ask("   Press Enter to check again, or type s and Enter to go on without this check. ").strip().lower() == "s":
                return

    def parts(self, step: Step) -> List[Part]:
        return [p for p in step.parts if self.trial.slow or p.clock == "fast"]

    def trouble(self, step: Step) -> List[str]:
        """What is wrong with the recordings of a step. A recording that is missing counts as well."""
        out = judge.bad(self.trial, *(p.name for p in self.parts(step)))
        if step.parts[0].name == "air" and judge.hole_is_open(self.trial):
            out.append("the hole in the sensor's lid is not closed. If a second try says the same, stop here, close the hole again (step 2 in README.md), and start from the beginning")
        return out

    def step(self, step: Step) -> bool:
        """Returns False if the person gives up a step that the verdict needs."""
        self.count += 1
        if not self.trouble(step) or step.title in self.trial.skipped:
            return True                         # done before the program was stopped
        if "{colour}" in step.text:
            self.colours = self.colours or random.sample(COLOURS, len(COLOURS))
            step = step._replace(text=step.text.format(colour=self.colours.pop()))
        count = "count the presses" in step.text
        while True:
            print(f"\n{self.count}. {step.title}\n" + textwrap.fill(step.text, 100, initial_indent="   ", subsequent_indent="   ", break_on_hyphens=False))
            if count:
                self.presses()
                count = False                   # if the step has to be repeated, the volume is up already
            self.ask("   Press Enter when you are ready. ")
            self.wait(5)
            for p in step.parts:
                self.trial.recordings.pop(p.name, None)
            errors: List[str] = []
            for i, p in enumerate(self.parts(step), 1):
                print(f"   Recording {i} of {len(self.parts(step))}, {p.seconds} seconds. A light on the kit is on ...", flush=True)
                try:
                    self.trial.recordings[p.name] = self.kit.record(p.name, p.seconds, p.clock, p.gain)
                except KitError as e:
                    errors.append(str(e))
            self.save()
            wrong = list(dict.fromkeys(errors)) + [w for w in self.trouble(step) if not errors or w != "nothing was recorded"]
            if not wrong:
                print("   Done.")
                return True
            print("   This did not work:\n" + "\n".join(f"   - {w}" for w in wrong))
            # Nordic does not list the slow clock, so a kit may be unable to use it. That shows in the first steps.
            useless = [p.clock for p in self.parts(step) if judge.bad(self.trial, p.name)]
            only_slow = step in SENSOR and set(useless) == {"slow"}
            way_out = "type s and Enter to go on without it" if step.optional else f"if it has failed three times, type s and Enter to go on without the clock of {judge.CLOCK['slow']} kHz" if only_slow else "type s and Enter to stop here"
            if self.ask(f"   Press Enter to repeat this step, or {way_out}. ").strip().lower() == "s":
                if step.optional:
                    self.trial.skipped.append(step.title)
                elif only_slow:
                    self.trial.slow = False
                    self.trial.recordings = {k: r for k, r in self.trial.recordings.items() if r.clock == "fast"}
                self.save()
                return step.optional or only_slow

    def presses(self) -> None:
        """How far the comfortable volume was below full volume."""
        while answer := self.ask("   How many presses did it take? If you have not counted them, just press Enter: ").strip():
            if answer.isdecimal() and int(answer) <= 20:
                self.trial.presses = int(answer)
                self.save()                     # after a stop the volume is up already, and nobody could count again
                return
            print("   This is not a number from 0 to 20.")

    def forget(self, which: str) -> None:
        for name in [n for n in self.trial.recordings if n.split("_")[0] == which]:
            del self.trial.recordings[name]
        self.trial.heard.pop(which, None)
        self.trial.typed.pop(which, None)

    def call(self, which: str) -> bool:
        if which not in self.trial.heard:
            self.forget(which)                  # the program was stopped in the middle of this call, and a pause from another moment does not fit the reading
        volume = set_volume(which, self.trial.presses)
        if not all(self.step(s._replace(text=s.text.replace("{volume}", volume))) for s in CALLS[which]):
            return False
        if which not in self.trial.heard:
            self.trial.heard[which] = self.yes("   Say 'stop'. Did you hear the caller clearly the whole time, and did nobody else speak near you?")
            self.save()
        return True

    def digits(self, which: str) -> None:
        """Somebody types what can be heard in the sensor's track."""
        print(f"\nPlay this file, as often as you like: {self.folder / f'listen_{which}.wav'}")
        while True:
            answer = self.ask(f"   Type at least {judge.ENOUGH} digits in a row that you hear, with a ? for each one that you cannot make out.\n   If you hear no digits at all, just press Enter: ")
            typed = "".join(str(int(c)) if c.isdecimal() else c for c in answer if not c.isspace() and c not in ",.;-")
            if not typed or (len(typed) >= judge.ENOUGH and re.fullmatch(r"[0-9?]+", typed)):
                break
            print(f"   These are {len(typed)} signs, and at least {judge.ENOUGH} are needed, only digits and ?.")
        self.trial.typed[which] = typed
        self.save()

    def run(self) -> bool:
        """Every step that is still missing. Returns False if the person has given up."""
        self.count = 0
        steps = [ON_THE_PHONE] if self.trial.measured_with else SENSOR
        if judge.board_first(self.trial) or not set(CALLS) <= self.trial.heard.keys():
            self.wires()
        if not all(self.step(s) for s in steps) or not all(self.call(k) for k in CALLS):
            return False
        judge.write_tracks(self.folder, self.trial)
        if not set(CALLS) <= self.trial.typed.keys():
            print("\nThe recordings are complete. You may hang up. Now somebody has to listen to what the sensor felt, best of all\nsomebody who has not heard the call. Do not look at the caller's sheet with the digits.")
        for k in CALLS:
            if k not in self.trial.typed:
                self.digits(k)
        return True


def yes(ask: Callable[[str], str], question: str) -> bool:
    while (answer := ask(f"{question} [y/n] ").strip().lower()[:1]) not in ("y", "n"):
        pass
    return answer == "y"


def countdown(seconds: int) -> None:
    for left in range(seconds, 0, -1):
        print(f"   {left} ", end="\r", flush=True)
        time.sleep(1)


# ---- files ----------------------------------------------------------------------------------------------------------
def make_tone(path: Path, minutes: int = 15, rate: int = 8000) -> None:
    """The three tones that the phone plays, as one sound file."""
    at = np.arange(rate) / rate                 # one second. Every tone fits into it a whole number of times
    second = (0.3 * 32767 * sum(np.sin(2 * np.pi * hz * at) for hz in judge.TONES)).astype("<i2").tobytes()
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(second * 60 * minutes)


COLOURS = ("red", "blue", "green", "yellow", "white", "black", "orange", "brown")       # easier to tell apart on the phone than letters or numbers


def make_sheet(path: Path) -> None:
    """Digits for the caller. The same digit never comes twice in a row, because that is hard to hear."""
    chance, lines = random.SystemRandom(), []
    while len(lines) < len(COLOURS):
        line = [chance.randrange(10)]
        while len(line) < 60:
            line.append((line[-1] + chance.randrange(1, 10)) % 10)
        if line[0] != line[-1]:
            text = "".join(map(str, line))
            lines.append(f"{COLOURS[len(lines)]:8}" + " ".join(text[i:i + 5] for i in range(0, 60, 5)))
    path.write_text("For the person who calls. You need this on paper or on a second screen during the call.\n\nYou will be asked to read one of these lines. Read its digits aloud, one after the other, at your normal speed.\n"
                    "At the end of the line, start it again at once, and go on without a break until you hear 'stop'.\n\n" + "\n\n".join(lines) + "\n", encoding="utf-8")


def read_sheet(path: Path) -> List[str]:
    return [re.sub(r"\D", "", l) for l in path.read_text(encoding="utf-8").splitlines() if l.split(" ")[0] in COLOURS]


def earlier(results: Path) -> List[Tuple[Path, judge.Trial]]:
    """All trials so far, the latest first. Rehearsals do not count."""
    notes = sorted(results.glob("*/notes.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    return [(n.parent, t) for n in notes if not (t := judge.load(n.parent)).made_up]


def new_folder(results: Path, phone: str, board: str) -> Path:
    """A folder of its own for every trial, so that no recording is lost."""
    name = re.sub(r"\W+", "-", phone).strip("-").lower()[:40] or "phone"
    first = results / f"{datetime.date.today()}_{name}_board-{board}"
    folder, n = first, 1
    while folder.exists():
        n += 1
        folder = first.with_name(f"{first.name}_{n}")
    return folder


def main(args: List[str], ask: Callable[[str], str] = input, results: Path = HERE / "results", kit=None, wait: Callable[[int], None] = countdown) -> None:
    if args not in ([], ["--demo"]):
        raise SystemExit(__doc__)
    demo, tone, sheet = args == ["--demo"], results / "tone.wav", results / "digits.txt"
    results.mkdir(exist_ok=True)
    if not tone.exists():
        make_tone(tone)
    if not sheet.exists():
        make_sheet(sheet)
    print("Can the vibration sensor pick up a phone call? The first phone takes about half an hour, every further one ten minutes.\n"
          f"Before you start, send\n  - {tone} to your phone, by AirDrop or e-mail\n  - {sheet} to the person who will call you. They need it on paper or on a second screen")
    if demo:
        import made_up
        print("\nREHEARSAL: there is no sensor and no phone, and every recording is made up.\n"
              "You do not have to send or prepare anything. Read each step and press Enter. Where it says [y/n], type y and press Enter.")
        kit, wait, ask = made_up.MadeUpKit(made_up.World()), lambda seconds: None, made_up.listener(ask, read_sheet(sheet))
        folder, trial = results / "rehearsal", judge.Trial(phone="none", made_up=True)
    else:
        kit = kit or Kit()
        phone = ask("\nWhat is the phone called? ").strip() or "phone"
        board = re.sub(r"\D", "", ask("Which of your two boards is it? Type the number that you wrote on it: ")) or "1"
        folder, trial, old = new_folder(results, phone, board), judge.Trial(phone=phone, board=board), earlier(results)
        same = next(((f, t) for f, t in old if (t.phone.casefold(), t.board) == (phone.casefold(), board)), None)
        if same and judge.hole_is_open(same[1]):
            print("Last time the hole in the sensor's lid was open, so everything is recorded again.")
        elif same and yes(ask, f"There are recordings of the phone {same[1].phone} with board {board} from {same[0].name[:10]}. Go on with them?"):
            folder, trial = same
        last = next((t for _, t in old if t.board == board and "air" in t.recordings), None)
        if not trial.recordings and last and not judge.board_first(last) and yes(ask, f"Board {board} was measured before, with the phone {last.phone}. Has nothing on it changed since? Then only the calls are left"):
            trial.recordings = {k: r for k, r in last.recordings.items() if k != "phone" and k.split("_")[0] not in CALLS}
            trial.measured_with, trial.slow = last.measured_with or last.phone, last.slow
        if trial.presses is None:               # both boards get the same volume on the same phone
            trial.presses = next((t.presses for _, t in old if t.phone.casefold() == phone.casefold() and t.presses is not None), None)
    trial.sheet += [line for line in read_sheet(sheet) if line not in trial.sheet]
    session = Session(kit, folder, trial, ask, wait)
    while True:
        complete = session.run()
        verdict, report, figures = judge.finish(folder, trial)
        print(f"\n{report}\nThis report is also in {folder / 'report.txt'}")
        if demo or not complete or not session.yes("Make both calls again now?" if verdict == judge.AGAIN else "Make both calls again, to see whether the result stays the same?"):
            return
        trial.hidden += figures["something hid the caller"]
        for which in CALLS:
            session.forget(which)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (KeyboardInterrupt, EOFError):
        print("\nStopped. Start again with the same phone and board to go on.")
