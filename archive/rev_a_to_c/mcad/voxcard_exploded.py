#!/usr/bin/env python3
"""
VoxCard Rev C — Exploded Presentation Assembly (Build123d / OpenCASCADE)

Separates each physical Z-stackup layer along Z (including the new Bottom PEEK RF Window,
6-Layer 0.80 mm POFV PCB, T-flange retained side controls, and shear-registered Top Lid).
"""

from build123d import *
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import voxcard_assembly as vc

# Explode offsets along Z (mm)
Z_OFFSETS = {
    "MagSafe_Steel_Ring": -9.0,
    "Pogo_Bezel_PEEK": -5.0,
    "RF_Window_PEEK_Bot": -5.0,
    "Bottom_Tray_Al6061": 0.0,
    "VPU_Silicone_Acoustic_Coupler": 4.0,
    "LiPo_Battery_203840": 6.5,
    "Coin_LRA_Haptic": 6.5,
    "Dock_Magnet_N52_L": 6.5,
    "Dock_Magnet_N52_R": 6.5,
    "Main_PCB_6L_FR4": 8.0,
    "Record_Button_Al": 8.0,
    "Mode_Slider_Al": 8.0,
    "Battery_Poron_Pad": 12.5,
    "PMIC_Thermal_TIM_Pad": 13.5,
    "Acoustic_Gasket_MK1": 14.5,
    "Acoustic_Gasket_MK2": 14.5,
    "Top_Lid_Al6061": 18.0,
    "RF_Window_PEEK": 23.0,
}

exploded_children = []
for s in vc.all_solids:
    lbl = getattr(s, "label", "")
    # ICs move rigidly with Main_PCB_6L_FR4
    dz = Z_OFFSETS.get(lbl, 8.0)
    moved = s.move(Location((0, 0, dz)))
    moved.label = lbl
    moved.color = getattr(s, "color", None)
    exploded_children.append(moved)

model = Compound(children=exploded_children, label="VoxCard_RevC_Exploded")
result = model
