# Rev A to Rev C, kept for reference

**Do not build from these files.** Rev C passed its own checks but would not have worked: the reasons are in
[docs/REV_D_CHANGES.md](../../docs/REV_D_CHANGES.md).

These are the scripts, case exports and simulation inputs that Rev D replaced, in the folders they used to live in.
The complete Rev C is commit `635b4a6`, and the Rev C download in `releases/` is unchanged.

The three old generators (`ecad/generate_ecad.py`, `ecad/generate_rev_c.py`, `scripts/build_rev_c_libs.py`) now stop
with a message, because they would write over the Rev D boards. Nothing else in the files was changed.
