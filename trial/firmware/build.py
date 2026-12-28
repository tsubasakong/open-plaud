#!/usr/bin/env python3
"""Compiles the kit's program again and saves it as voxtrial.hex, together with the licence texts of what is in it.

    python3 trial/firmware/build.py [folder with Zephyr, otherwise ~/voxcard-zephyr]

Only needed after a change to the program. firmware/bringup/README.md says how to set up Zephyr 4.5.1. voxtrial.json keeps
the checksums of the source and of the result, and trial/board/check.py refuses a program that does not belong to its source.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Dict, List

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "ecad"))
from revd import provenance  # noqa: E402

SOURCE = [f"trial/firmware/{f}" for f in ("CMakeLists.txt", "app.overlay", "prj.conf", "src/main.c")]
HEAD = """voxtrial.hex is the program in this folder, compiled together with parts of the software below. Whoever passes the file on
has to pass these texts on as well. The program itself, src/main.c, is under the MIT licence of this repository.

  Zephyr {zephyr}             Apache License 2.0, copyright the Zephyr Project contributors
  CMSIS 6                  Apache License 2.0, copyright Arm Limited
  nrfx                     BSD 3-Clause, copyright Nordic Semiconductor ASA
  getopt.c and fnmatch.c   BSD 3-Clause, copyright The Regents of the University of California
  picolibc                 several licences of the BSD kind, listed at the end
  libgcc                   GPL 3 with the GCC Runtime Library Exception, which sets no terms for a compiled program
"""


def c_library(texts: str, objects: List[str]) -> str:
    """Picolibc names the licence of each of its files. This picks the entries for the files that are in the program."""
    entries, licences = [], {}
    for block in re.split(r"\n\n(?=Files:|License:)", texts):
        if block.startswith("License:"):
            licences[block.split("\n", 1)[0][9:].strip()] = block.split("\n", 1)[1]
        elif block.startswith("Files:"):
            files, rest = block[6:].split("\nCopyright:", 1)
            owner, licence = rest.split("\nLicense:", 1)
            entries.append((files.split(), " ".join(owner.split()), licence.split("\n")[0].strip()))
    used: Dict[str, List[str]] = {}
    for o in objects:
        name = re.sub(r"^libc_[a-z]+_|\.o$", "", o)
        found = [(owner, licence) for files, owner, licence in entries for f in files if f.split("/")[-1].rsplit(".", 1)[0].split("-")[0] == name.rsplit(".", 1)[0] and re.search(r"libc/(string|errno|tinystdio|machine/arm)/", f)]
        for owner, licence in found or [(e[1], e[2]) for e in entries if e[0] == ["*"]]:
            used.setdefault(licence, [])
            used[licence] += [owner] if owner not in used[licence] else []
    return "\n\n".join("\n".join(f"Copyright {o}" for o in owners) + "\n\n" + re.sub(r"^ (\.$)?", "", licences[k], flags=re.M).strip("\n") for k, owners in used.items())


def main() -> None:
    home = Path(sys.argv[1] if len(sys.argv) > 1 else "~/voxcard-zephyr").expanduser().resolve()
    version = ".".join(re.search(rf"{k} = (\d+)", (home / "zephyr/VERSION").read_text())[1] for k in ("VERSION_MAJOR", "VERSION_MINOR", "PATCHLEVEL"))
    env = {**os.environ, "VIRTUAL_ENV": str(home / ".venv"), "PATH": f"{home / '.venv/bin'}:{os.environ['PATH']}"}
    with tempfile.TemporaryDirectory() as td:
        done = subprocess.run(["west", "build", "-p", "always", "-b", "nrf5340dk/nrf5340/cpuapp", "-d", td, str(HERE)], cwd=home, env=env, capture_output=True, text=True)
        log = done.stdout + done.stderr
        if done.returncode or "warning:" in log.lower():
            raise SystemExit(log[-4000:])
        out = Path(td) / "zephyr"
        if str(Path.home()).encode() in (out / "zephyr.bin").read_bytes():
            raise SystemExit("the compiled program contains the path of your home folder")
        program = (out / "zephyr.hex").read_text()
        linked = (out / "zephyr.map").read_text().split("Memory Configuration")[0].split("Discarded input sections")[0]
        print("\n".join(l for l in log.splitlines() if re.match(r"\s+(FLASH|RAM):", l)))
    objects = sorted(set(re.findall(r"/libc\.a\(([^)]*)\)", linked)))
    picolibc = next(home.glob("zephyr-sdk-*/gnu/arm-zephyr-eabi/share/licenses/picolibc/COPYING.picolibc")).read_text()
    nrfx = re.search(r"/\*(.*?)\*/", (home / "modules/hal/nordic/nrfx/drivers/src/nrfx_pdm.c").read_text(), re.S)[1]
    line = "\n\n" + "=" * 100 + "\n"
    (HERE / "LICENCES.txt").write_text(HEAD.format(zephyr=version) + line + "Apache License 2.0: Zephyr, CMSIS\n\n" + (home / "zephyr/LICENSE").read_text().strip("\n") + line + "BSD 3-Clause: nrfx. The same terms hold for getopt.c and fnmatch.c,\n"
                                       "Copyright (c) 1987, 1989, 1993, 1994 The Regents of the University of California\n\n" + re.sub(r"^ \* ?", "", nrfx, flags=re.M).strip() + line + "picolibc\n\n" + c_library(picolibc, objects) + "\n", encoding="utf-8")
    (HERE / "voxtrial.hex").write_text(program)
    (HERE / "voxtrial.json").write_text(json.dumps({"made_from": provenance.made_from(SOURCE), "zephyr": version, "sha256": hashlib.sha256(program.encode()).hexdigest()}, indent=2) + "\n")
    print(f"voxtrial.hex is ready, {len(program)} bytes")


if __name__ == "__main__":
    main()
