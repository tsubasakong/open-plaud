#!/usr/bin/env python3
"""
VoxCard Rev A — Single-Body Thermal Enclosure Model for CalculiX / Gmsh 3D Heat-Transfer FEA

Fuses Bottom_Tray_Al6061 + Top_Lid_Al6061 (excluding the PEEK RF window cutout) with the
internal thermal partition rib and PMIC TIM contact boss at U2 (X=+14.75, Y=-8.00) into
one clean manifold 6061-T6 aluminum solid for quadratic C3D10 tetrahedral thermal meshing.
"""

from build123d import *

CARD_LEN = 85.60
CARD_WID = 54.00
CARD_THK = 3.40
CARD_R = 3.20
WALL = 1.80
FLOOR = 0.50
LID = 0.50
RIB_X0, RIB_X1 = 1.20, 2.70

RF_X0, RF_X1 = 26.50, 40.50
RF_Y0, RF_Y1 = 13.00, 24.80

with BuildPart() as th_bp:
    # Full aluminum outer shell envelope
    with BuildSketch(Plane.XY):
        RectangleRounded(CARD_LEN, CARD_WID, CARD_R)
    extrude(amount=CARD_THK)

    # Subtract internal Left Battery/Actuator Cavity (leaving 0.50 mm bottom & 0.50 mm top skins)
    lx0, lx1 = -CARD_LEN / 2 + WALL, RIB_X0
    ly0, ly1 = -CARD_WID / 2 + WALL, CARD_WID / 2 - WALL
    with BuildSketch(Plane.XY.offset(FLOOR)):
        with Locations(((lx0 + lx1) / 2.0, 0.0)):
            RectangleRounded(lx1 - lx0, ly1 - ly0, 1.80)
    extrude(amount=CARD_THK - FLOOR - LID, mode=Mode.SUBTRACT)

    # Subtract internal Right PCB Cavity (leaving 0.50 mm bottom & 0.50 mm top skins)
    rx0, rx1 = RIB_X1, CARD_LEN / 2 - WALL
    with BuildSketch(Plane.XY.offset(FLOOR)):
        with Locations(((rx0 + rx1) / 2.0, 0.0)):
            RectangleRounded(rx1 - rx0, ly1 - ly0, 1.80)
    extrude(amount=CARD_THK - FLOOR - LID, mode=Mode.SUBTRACT)

    # Subtract Top-Lid RF Window Cutout (PEEK dielectric is thermally insulating vs Al 6061!)
    with BuildSketch(Plane.XY.offset(CARD_THK - LID - 0.05)):
        with Locations(((RF_X0 + RF_X1) / 2.0, (RF_Y0 + RF_Y1) / 2.0)):
            RectangleRounded(RF_X1 - RF_X0, RF_Y1 - RF_Y0, 1.50)
    extrude(amount=LID + 0.10, mode=Mode.SUBTRACT)

    # Add conductive PMIC TIM contact pad boss at U2 (+14.75, -8.00) on inner lid roof (Z=2.45..2.90)
    with Locations((14.75, -8.00, 2.45 + 0.225)):
        Box(5.0, 5.0, 0.45, mode=Mode.ADD)

thermal_shell = th_bp.part.solid()
thermal_shell.label = "VoxCard_Al6061_Thermal_Shell"
thermal_shell.color = Color(0.60, 0.63, 0.68)
result = thermal_shell
