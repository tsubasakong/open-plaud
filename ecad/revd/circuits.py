"""Connection list for both boards: reference designator -> part, sheet position and pin-to-net map.

This is the only place connections are written down. The schematic is drawn from it, and the
circuit board takes its nets from the netlist KiCad exports out of that schematic.
A pin mapped to None is deliberately unconnected and gets a no-connect mark.
Reference circuits followed:
  nRF5340 QKAA configuration 2   https://docs.nordicsemi.com/r/bundle/ps_nrf5340/page/chapters/ref_circuitry.html
  nPM1300 QFN32 configuration 1  https://docs.nordicsemi.com/r/bundle/ps_npm1300/page/chapters/hw_layout/ref_circuitry/frontpage.html-qfn32
"""
from __future__ import annotations

from typing import Dict, List, NamedTuple, Optional, Tuple


class Item(NamedTuple):
    ref: str
    part: str
    x: float           # sheet position in 2.54 mm steps
    y: float
    nets: Dict[str, Optional[str]]
    note: str = ""


class Circuit(NamedTuple):
    title: str
    items: List[Item]
    flags: List[str]                                 # nets that need a "power comes from here" mark for ERC
    frames: List[Tuple[float, float, float, float, str]]
    notes: List[Tuple[float, float, str]]


V18, V30, AV18, GND = "VDD_1V8", "VDD_3V0", "AVDD_1V8", "GND"


def main() -> Circuit:
    it: List[Item] = []

    def add(ref, part, x, y, nets, note=""):
        it.append(Item(ref, part, x, y, nets, note))

    def two(ref, part, x, y, a, b=GND, note=""):
        add(ref, part, x, y, {"1": a, "2": b}, note)

    # ---- Processor -----------------------------------------------------------------------------
    u1: Dict[str, Optional[str]] = {p: V18 for p in
        "A19 B8 B28 E31 N31 AJ31 AL25 AL17 AL11 AL7 AL3 AG1 AC1 U1 L1 E1 C1".split()}
    u1.update({
        "EP": GND, "J31": GND,
        "A5": "NRF_VBUS", "B2": "USB_DP", "B4": "USB_DM", "B6": "DECUSB",
        "A13": "DECA", "A23": "DECN", "A15": "DECD", "B10": "DCCD", "A21": "DCC", "A27": "DECR", "G31": "DECR",
        "J1": None,  # DCCH: the high-voltage converter is not used because VDDH is fed at 1.8 V
        "L31": "RF_ANT", "C31": "XC1", "B30": "XC2", "N1": "XL1", "R1": "XL2",
        "W31": "SWDCLK", "AA31": "SWDIO", "AC31": "NRESET",
        "AH2": "NAND_SCK_SRC", "AJ1": "NAND_MOSI", "AK2": "NAND_MISO", "AK4": "NAND_CS0", "AL5": "NAND_CS1",
        "AE1": "I2C_SDA", "AF2": "I2C_SCL", "AL9": "PMIC_INT",
        "AD2": "PDM_CLK", "AB2": "PDM_DATA", "V2": "MIC_PWR_EN", "AL13": "CALL_SEL", "Y2": "HAPT_EN", "AE31": "SW_MODE",
    })
    add("U1", "NRF5340", 110, 88, u1)
    # Decoupling values and pins as drawn in Nordic configuration 2.
    two("C10", "C1U", 34, 24, V18, note="pin A19")
    two("C11", "C1U", 42, 24, V18, note="pin B8")
    for i, (ref, note) in enumerate([("C19", "C1 E1"), ("C20", "U1 L1"), ("C21", "AC1 AG1"), ("C22", "AL3 AL7"),
                                     ("C23", "AL11 AL17"), ("C24", "AL25"), ("C25", "AJ31 N31"), ("C26", "E31 B28")]):
        two(ref, "C100N", 50 + 8 * i, 24, V18, note=note)
    two("C12", "C1U", 34, 44, "DECA", note="pin A13")
    two("C14", "C100N_0201", 42, 44, "DECN", note="pin A23")
    two("C13", "C1U", 50, 44, "DECD", note="pin A15")
    two("L5", "L_DCC", 58, 44, "DCCD", "DECD")
    two("L4", "L_DCC", 66, 44, "DCC", "DECR")
    two("C15", "C1U", 74, 44, "DECR", note="pin A27")
    two("C16", "C2N2", 82, 44, "DECR", note="pin G31")
    two("C17", "C4U7", 34, 64, "DECUSB", note="pin B6")
    two("R5", "R2R2", 42, 64, "VBUSOUT", "NRF_VBUS")
    two("C18", "C4U7_0603", 50, 64, "NRF_VBUS", note="pin A5")
    add("Y1", "X32M", 62, 64, {"1": "XC1", "3": "XC2", "2": GND, "4": GND})
    add("Y2", "X32K", 78, 64, {"1": "XL1", "2": "XL2"})

    two("R15", "R10K", 90, 64, V18, "NRESET", "steadies reset against static hits on the metal case")

    # ---- Radio ---------------------------------------------------------------------------------
    two("C27", "C0P7", 160, 24, "RF_ANT", note="ground through pin J31 only")
    two("L6", "L_RF", 168, 24, "RF_ANT", "RF_50R")
    two("C28", "C_DNP", 176, 24, "RF_50R")
    two("C29", "C_DNP", 184, 24, "RF_50R")
    two("R10", "R0", 192, 24, "RF_50R", "ANT_FEED")
    two("C30", "C_DNP", 200, 24, "ANT_FEED")
    add("ANT1", "ANT", 218, 24, {"1": "ANT_FEED", "2": GND, "3": GND, "4": GND})

    # ---- Power ---------------------------------------------------------------------------------
    add("U2", "NPM1300", 200, 78, {
        "21": "VBUS_5V", "22": "VBUSOUT", "19": "VBAT", "18": "NTC_BAT", "20": "VSYS", "4": "VSYS",
        "3": "BUCK1_SW", "1": V18, "2": "PVSS1", "5": "BUCK2_SW", "32": V30, "6": "PVSS2",
        "12": V18, "13": "I2C_SDA", "14": "I2C_SCL", "15": "BTN_REC", "17": "VSET1", "16": "VSET2",
        "10": "PMIC_INT", "25": "LED_RED_K", "26": "LED_GRN_K", "33": GND,
        # Nordic grounds the load-switch pins when they are not used (configuration 3).
        "28": GND, "29": GND, "30": GND, "31": GND,
        "23": None, "24": None, "7": None, "8": None, "9": None, "11": None, "27": None})
    two("L1", "L_BUCK", 160, 110, "BUCK1_SW", V18)
    two("C1", "C10U", 168, 110, V18, "PVSS1", "first buck output")
    two("C3", "C10U", 176, 110, "VSYS", "PVSS1", "buck input, side 1")
    add("NT1", "NT", 186, 110, {"1": "PVSS1", "2": GND})
    two("L2", "L_BUCK", 198, 110, "BUCK2_SW", V30)
    two("C2", "C10U", 206, 110, V30, "PVSS2", "second buck output")
    two("C4", "C10U", 214, 110, "VSYS", "PVSS2", "buck input, side 2")
    add("NT2", "NT", 224, 110, {"1": "PVSS2", "2": GND})
    two("C5", "C10U", 160, 128, "VSYS", note="pin 20")
    two("C6", "C1U", 168, 128, "VBUS_5V", note="pin 21")
    two("C7", "C2U2", 176, 128, "VBAT", note="pin 19")
    two("C8", "C1U", 184, 128, "VBUSOUT", note="pin 22")
    two("C9", "C100N", 192, 128, V18, note="pin 12")
    two("R1", "R47K", 200, 128, "VSET1", note="1.8 V")
    two("R2", "R150K", 208, 128, "VSET2", note="3.0 V")
    two("R3", "R4K7", 216, 128, V18, "I2C_SDA")
    two("R4", "R4K7", 224, 128, V18, "I2C_SCL")
    add("D1", "LED2", 210, 146, {"1": "VSYS", "2": "LED_RED_K", "4": "VSYS", "3": "LED_GRN_K"}, "anodes on VSYS as Nordic draws them")

    # ---- Battery, motor, dock contacts -----------------------------------------------------------
    add("J1", "J_CARD", 246, 40, {"1": "VBUS_5V", "2": "USB_DM", "3": "USB_DP", "4": GND})
    add("U8", "USBLC6", 276, 40, {"1": "USB_DP", "6": "USB_DP", "3": "USB_DM", "4": "USB_DM", "5": "VBUS_5V", "2": GND})
    add("J2", "J_BATT", 246, 62, {"1": "VBAT", "2": "NTC_BAT", "3": GND, "4": "MOTOR_P", "5": "MOTOR_N"})
    add("BT1", "PACK", 280, 60, {"1": "VBAT", "2": "NTC_BAT", "3": GND}, "off board")
    add("M1", "MOTOR", 280, 70, {"1": "MOTOR_P", "2": "MOTOR_N"}, "off board")

    # ---- Controls --------------------------------------------------------------------------------
    add("SW1", "BTN", 248, 86, {"1": "BTN_REC", "2": GND}, "record / wake")
    add("D2", "TVS", 268, 86, {"1": "BTN_REC", "2": GND})
    add("SW2", "SLIDE", 250, 100, {"2": "SLIDE_COM", "1": GND, "3": "SLIDE_HI", "SH": GND}, "recording mode")
    two("R7", "R10K", 268, 100, V18, "SLIDE_HI")
    add("D3", "TVS", 280, 96, {"1": "SLIDE_COM", "2": GND})
    two("R6", "R1K", 288, 104, "SLIDE_COM", "SW_MODE")

    # ---- Storage ---------------------------------------------------------------------------------
    for ref, part, y, cs, cap, pull in (("U3", "GD5F8GM8", 146, "NAND_CS0", "C31", "R9"), ("U4", "NAND_DNP", 166, "NAND_CS1", "C32", "R11")):
        add(ref, part, 58, y, {"1": cs, "6": "NAND_SCK", "5": "NAND_MOSI", "2": "NAND_MISO",
                               "3": "NAND_HOLD_WP", "7": "NAND_HOLD_WP", "8": V18, "4": GND, "9": GND})
        two(cap, "C100N", 82, y, V18)
        two(pull, "R100K", 90, y, V18, cs)
    two("R12", "R10K", 98, 146, V18, "NAND_HOLD_WP", "single-line SPI: both pins held high")
    two("R13", "R22", 106, 150, "NAND_SCK_SRC", "NAND_SCK", "at the processor")
    two("C33", "C4U7", 98, 166, V18, note="bulk")

    # ---- Sound -------------------------------------------------------------------------------------
    add("U5", "TPS7A2018", 140, 166, {"4": V30, "3": "MIC_PWR_EN", "1": AV18, "2": GND, "5": GND})
    two("C34", "C1U", 156, 166, V30)
    two("C35", "C1U", 164, 166, AV18)
    two("R8", "R100K", 172, 166, "MIC_PWR_EN", note="off until firmware asks")
    add("MK1", "SPK0641HT4H", 140, 186, {"2": "PDM_CLK", "3": GND, "1": "PDM_DATA", "4": AV18, "5": GND, "6": GND, "7": GND, "8": GND}, "left channel")
    two("C36", "C100N", 158, 186, AV18)
    add("MK2", "SPK0641HT4H", 176, 186, {"2": "PDM_CLK_R", "3": AV18, "1": "PDM_DATA", "4": AV18, "5": GND, "6": GND, "7": GND, "8": GND}, "right channel in a meeting")
    two("C37", "C100N", 194, 186, AV18)
    # The left microphone always gets the clock. The switch sends it on to one part on the right channel. The other one's
    # clock is held low, and with a still, low clock a part on the right channel sleeps and leaves the data line alone.
    add("U9", "LVC3157", 252, 123, {"4": "PDM_CLK", "3": "PDM_CLK_R", "1": "PDM_CLK_CALL", "6": "CALL_SEL", "5": AV18, "2": GND}, "low: meeting, high: call")
    two("C39", "C100N", 270, 123, AV18, note="at U9")
    two("R16", "R100K", 278, 123, "CALL_SEL", note="meeting until firmware asks")
    two("R17", "R100K", 286, 123, "PDM_CLK_R", note="holds a cut-off clock low")
    two("R18", "R100K", 294, 123, "PDM_CLK_CALL", note="holds a cut-off clock low")
    add("U6", "SDV01", 252, 136, {"2": "PDM_CLK_CALL", "3": "PDM_DATA", "5": AV18, "1": AV18, "4": GND, "6": GND}, "right channel in a phone call")
    two("C38", "C100N", 270, 136, AV18, note="at U6")
    add("U7", "DRV2605L", 254, 158, {"3": "I2C_SDA", "2": "I2C_SCL", "4": GND, "5": "HAPT_EN", "1": "HAPT_REG", "6": V30, "10": V30,
                                     "8": GND, "7": "MOTOR_P", "9": "MOTOR_N"})
    two("C40", "C1U", 272, 156, "HAPT_REG")
    two("C41", "C1U", 280, 156, V30)
    two("R14", "R100K", 288, 156, "HAPT_EN", note="off until firmware asks")

    # ---- Bring-up --------------------------------------------------------------------------------
    add("J3", "SWD", 238, 182, {"1": V18, "2": "SWDIO", "3": "NRESET", "4": "SWDCLK", "5": GND, "6": None})
    for i, net in enumerate(["VSYS", V18, V30, AV18, "VBAT", GND]):
        add(f"TP{i + 1}", "TP", 254 + 7 * i, 184, {"1": net}, net)
    for i in range(3):
        add(f"FID{i + 1}", "FID", 34 + 6 * i, 200, {})
    for i in range(4):
        add(f"H{i + 1}", "MH", 56 + 6 * i, 200, {})

    frames = [(28, 14, 150, 134, "Processor (Nordic nRF5340, reference configuration 2)"),
              (154, 14, 234, 36, "Radio matching and antenna"),
              (154, 40, 234, 152, "Power (Nordic nPM1300, reference configuration 1)"),
              (238, 30, 300, 76, "Dock contacts, battery, motor"), (238, 80, 300, 112, "Buttons"),
              (28, 138, 122, 176, "Recording storage (SPI NAND, plain SPI)"), (126, 156, 204, 200, "Microphones"),
              (238, 114, 300, 143, "Vibration sensor for phone calls, and its clock switch"), (238, 146, 300, 170, "Motor driver"),
              (208, 174, 300, 194, "Programming and bring-up"),
              (28, 180, 122, 204, "Power flags for the electrical check, fiducials, pillar holes")]
    notes = [(30, 128, "VDD and VDDH both sit at 1.8 V from the first buck.\\nDECR feeds pin A27 and the radio supply pin G31 together."),
             (156, 148, "The record button goes only to SHPHLD (battery voltage).\\nThe processor reads it over I2C after PMIC_INT."),
             (275, 131, "CALL_SEL low: MK1 left, MK2 right (meeting).\\nCALL_SEL high: MK1 left, U6 right (phone call).\\nThe part without a clock sleeps.")]
    return Circuit("VoxCard main board", it, [GND, V18, V30, "PVSS1", "PVSS2", "NRF_VBUS"], frames, notes)


def dock() -> Circuit:
    it: List[Item] = []

    def add(ref, part, x, y, nets, note=""):
        it.append(Item(ref, part, x, y, nets, note))

    def two(ref, part, x, y, a, b=GND, note=""):
        add(ref, part, x, y, {"1": a, "2": b}, note)

    usb: Dict[str, Optional[str]] = {p: GND for p in ("A1", "A12", "B1", "B12", "SH")}
    usb.update({p: "VBUS_IN" for p in ("A4", "A9", "B4", "B9")})
    usb.update({"A5": "CC1", "B5": "CC2", "A6": "USB_DP", "B6": "USB_DP", "A7": "USB_DM", "B7": "USB_DM", "A8": None, "B8": None})
    add("J1", "USBC", 40, 50, usb)
    two("R1", "R5K1", 64, 40, "CC1")
    two("R2", "R5K1", 72, 40, "CC2")
    add("D1", "SMBJ5", 82, 40, {"1": "VBUS_IN", "2": GND})
    two("C1", "C10U", 94, 40, "VBUS_IN")
    add("U1", "USBLC6", 84, 62, {"1": "USB_DP", "6": "USB_DP", "3": "USB_DM", "4": "USB_DM", "5": "VBUS_IN", "2": GND})
    add("U2", "TPS2552", 116, 42, {"1": "VBUS_IN", "3": GND, "5": "ILIM", "6": "VBUS_5V", "4": "FAULT_N", "2": GND})
    two("R3", "R43K", 104, 58, "ILIM", note="about 0.6 A")
    two("R5", "R10K", 112, 58, "VBUS_IN", "FAULT_N")
    two("C2", "C1U", 134, 42, "VBUS_5V")
    two("R4", "R2K2", 142, 42, "VBUS_5V", "LED_A")
    add("D2", "LED", 152, 42, {"2": "LED_A", "1": GND})
    add("J2", "PINS", 132, 62, {"1": "VBUS_5V", "2": "USB_DM", "3": "USB_DP", "4": GND})
    for i in range(4):
        add(f"H{i + 1}", "MH", 40 + 6 * i, 78, {})
    for i in range(3):
        add(f"FID{i + 1}", "FID", 88 + 5 * i, 78, {})
    add("TP1", "TP", 72, 78, {"1": "VBUS_5V"}, "VBUS_5V")
    add("TP2", "TP", 80, 78, {"1": GND}, "GND")
    frames = [(28, 30, 98, 74, "USB-C input, surge and static protection"), (100, 30, 160, 74, "Current-limited 5 V to the card"),
              (28, 74, 104, 84, "Mounting and test")]
    return Circuit("VoxDock", it, [GND, "VBUS_IN"], frames,
                   [(108, 80, "The current limit stays above the 0.4 A the card can draw\\nand protects the exposed pins from a short.")])
