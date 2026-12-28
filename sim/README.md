# Simulations of Rev D

Sizes come from the case model and, through it, from the board files, so a simulation cannot drift away from the
design. What the results mean, and how far to trust them, is in
[docs/VERIFICATION_REPORT.md](../docs/VERIFICATION_REPORT.md).

| Question | Run | Takes | Results |
|---|---|---|---|
| How warm does the card get while charging? | `thermal_fea/heat.py` | 30 s | [numbers](thermal_fea/exports/results.json), [picture](thermal_fea/exports/voxcard_thermal_contour.png) |
| How much bending and pressing does it stand? | `structural_fea/bending.py` | 30 s | [numbers](structural_fea/exports/results.json), [picture](structural_fea/exports/voxcard_static_bending_contour.png) |
| Does the antenna line have 50 Ω? | `rf/line_impedance.py` | 10 s | [numbers](rf/line_impedance.json) |
| How much radio power leaves the case? | `rf/antenna.py` | 80 s | [numbers](rf/antenna.json), [picture](rf/antenna_efficiency.png) |
| Can the vibration sensor pick up a phone call? | `phone_call/pickup.py` | 5 s | [numbers](phone_call/pickup.json), [picture](phone_call/pickup.png) |
| Is the antenna solver right? | `rf/fdtd.py` | 20 s | printed: two textbook antennas |
| Are the supplies and the shared bus clean? | `spice/run.py` | 5 s | [numbers](spice/exports/results.json), [supplies](spice/exports/buck_rails.png), [bus](spice/exports/i2c_rise.png) |

Times are from an 8-core Mac doing nothing else. Needs CalculiX (`ccx`), ngspice and [uv](https://docs.astral.sh/uv/). On a Mac:
`brew install ngspice calculix-ccx uv`. Then, from the main folder:

```bash
uv run sim/thermal_fea/heat.py
```

`uv` fetches the right Python version and packages by itself, so the first run takes a few minutes longer. Any other run in the table starts the same way.

The Rev A to C inputs are in `archive/rev_a_to_c`. Do not quote their results.
