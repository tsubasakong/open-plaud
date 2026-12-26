"""Every saved result carries the checksum of the files it was made from, so that old results can be refused."""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Dict, Sequence

ROOT = Path(__file__).resolve().parent.parent.parent


def made_from(files: Sequence[str]) -> Dict:
    """files: paths from the main folder."""
    return {"files": list(files), "sha256": hashlib.sha256(b"".join((ROOT / f).read_bytes() for f in files)).hexdigest()}


def is_current(result: Dict) -> bool:
    """False if one of the files behind the result has changed since, or if the result does not say where it came from."""
    m = result.get("made_from")
    return isinstance(m, dict) and bool(m["files"]) and all((ROOT / f).is_file() for f in m["files"]) and m == made_from(m["files"])
