# VoxCard: an open-source voice recorder, designed by an AI agent

VoxCard is a voice recorder the size of a bank card that sticks to the back of a phone. VoxDock is its USB-C charging
dock. The idea comes from card recorders such as Plaud Note, but the design is independent, and this project is **not
affiliated with Plaud Inc.** ([NOTICE](NOTICE)).

The question behind it: **how far can an AI agent take a hardware product?** The schematics, circuit boards, case,
simulations and checks here were all made by one.

> [!WARNING]
> **Rev D is designed and checked on the computer. It has not been built, and there is no product firmware.**
> Order test boards if you want to help find the mistakes, but no metal cases yet.
> The download `v0.3.0-rev-c` is an older design that would not have worked. Do not build it.

![VoxCard in its dock](mcad/exports/voxdock_with_card.png)

## Where it stands

| Part | State |
|---|---|
| Schematics and circuit boards | Done. All checks pass, none are switched off |
| Factory files, parts lists | Done. The board maker still has to confirm the card's layer stack |
| Case and dock | Done, ready for a first 3D print |
| Heat, strength, antenna, supplies | Simulated |
| Built and measured | **No** |
| Product firmware | **None.** There is a [plan with all the pins](firmware/ARCHITECTURE.md) |
| Test program for the first boards | [Written](firmware/bringup/README.md), but it has never run on one |
| Phone calls through the vibration sensor | **Untested idea.** The biggest open question |

## What the simulations say

Nothing below has been measured. How far to trust each number is in the
[verification report](docs/VERIFICATION_REPORT.md).

| | Rev D |
|---|---|
| Size of the card | 85.6 × 54 × 3.4 mm |
| Battery | about 210 mAh, a custom cell |
| Recording time | 15 to 37 hours |
| Storage | 1 GB, about 149 hours |
| Radio power that leaves the card | 35 %, against 72 % on the antenna maker's own test board |
| Warmest spot while charging | 12 °C above the room |
| Force before the card stays bent | at least 122 N, about 12 kg |

## What went wrong before, and what it taught

Rev C was called "build-ready". A review then found that it could not charge, its lid could not close, its light could
not light, and its metal case blocked the radio. Its checks had passed because they could not fail: every pin was
typed "passive", and the schematic was generated from the board it was compared with.

Rev D fixes [all of that](docs/REV_D_CHANGES.md) and changes how the design is checked:

- Facts from the makers' datasheets are kept apart from the design and compared with the finished files.
- Every check is tested with a planted fault: 51 in all, and all are caught.
- The case is built from the board file, so holes and heights cannot drift apart.
- Every saved result carries a checksum of the files it came from. The release script refuses old results, and packs nothing unless [the gate](docs/rev_d_quality_gate.json) says `"passed": true`.

## Look at it

| Card, top | Card, underside |
|:---:|:---:|
| ![Card board, top](ecad/voxcard_main/exports/voxcard_main_pcb_3d.png) | ![Card board, underside](ecad/voxcard_main/exports/voxcard_main_pcb_bottom_3d.png) |

| Every part of the card | The card without its lid |
|:---:|:---:|
| ![Exploded view](mcad/exports/voxcard_exploded_views.png) | ![Inside](mcad/exports/voxcard_inside_view.png) |

- Boards: open `ecad/voxcard_main/voxcard_main.kicad_pro` or `ecad/voxdock/voxdock.kicad_pro` in KiCad 10.
- Case: open the STEP files in [mcad/exports](mcad/exports) in any CAD program.
- Website with a 3D view: https://tsubasakong.github.io/open-plaud/

## Build one

Follow the [assembly guide](docs/ASSEMBLY_GUIDE.md). It covers ordering, printing, testing each board, putting the card
together, the first charge, and what to measure.

## Change it

Needs KiCad 10 and [uv](https://docs.astral.sh/uv/).

```bash
python3 ecad/generate_rev_d.py
```

```bash
uv run mcad/fit_check.py --json docs/rev_d_fit_check.json
```

```bash
python3 scripts/check_rev_d.py --kicad --write
```

The first draws both boards from the connection list and writes the factory files. The second checks that everything
fits together. The third is the gate. After that, `uv run mcad/export_case.py` writes the case files,
[sim/README.md](sim/README.md) lists the simulations, and `uv run scripts/build_release.py` packs the download and refreshes
the website. It names every step that still has to be run again.

To change a connection, edit [circuits.py](ecad/revd/circuits.py). To change a part, edit [parts.py](ecad/revd/parts.py).
Do not edit the board in KiCad: the next run would overwrite it.

## What is where

| Folder | What is in it |
|---|---|
| [docs](docs) | [how it works](docs/ARCHITECTURE.md), [what changed](docs/REV_D_CHANGES.md), [what was checked](docs/VERIFICATION_REPORT.md), [how to build it](docs/ASSEMBLY_GUIDE.md) |
| [ecad](ecad) | both circuit boards, factory files, and the scripts that draw them |
| [mcad](mcad) | case and dock, print files, fit check, [list of non-electronic parts](mcad/case_parts.csv) |
| [sim](sim) | heat, strength, antenna and circuit simulations |
| [firmware](firmware) | the firmware plan, and the test program for the first boards |
| [scripts](scripts) | the gate and the release builder |
| `site` | the website |
| `archive` | Rev A to C files that Rev D replaced |

## What comes next

1. Try the vibration sensor on development kits: can it pick up a phone call?
2. Order five boards, run the [test program](firmware/bringup/README.md) on them, print the case.
3. Write the product firmware, then measure charging, sleep, radio, sound and dock contacts.
4. Fix what turns up, then order one metal case.

Licence: [MIT](LICENSE) for the original work. KiCad library parts keep their own licence, see [NOTICE](NOTICE).
