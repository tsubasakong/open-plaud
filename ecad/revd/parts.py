"""Every part used on the two boards: exact order code, land pattern and worst-case height.

`h` is the maximum body height in mm from the maker's drawing (nominal plus tolerance).
The case is checked against these numbers, so change them only from a datasheet.
`alt` names order codes that may be bought instead: same size and pads, ratings at least as good, no taller than `h`.
Whether each code is still made is recorded in ecad/parts_status.csv. scripts/check_rev_d.py refuses a code that is not in it.
"""
from __future__ import annotations

from typing import Dict, NamedTuple


class Part(NamedTuple):
    sym: str
    fp: str
    value: str
    mpn: str
    maker: str
    desc: str
    h: float
    url: str = ""
    fitted: bool = True
    on_board: bool = True
    by_hand: bool = False                                    # on the board, but nobody's machine places it
    alt: str = ""


_C = "https://www.murata.com/en-us/products/productdetail?partno="


def _cap(value: str, mpn: str, size: str, desc: str, h: float, alt: str = "", maker: str = "Murata", url: str = "") -> Part:
    fp = {"0201": "C_0201_0603Metric", "0402": "C_0402_1005Metric", "0603": "C_0603_1608Metric"}[size]
    return Part("C", fp, value, mpn, maker, desc, h, url or _C + mpn, alt=alt)


def _res(value: str, mpn: str, desc: str, fp: str = "R_0402_1005Metric", h: float = 0.40) -> Part:
    return Part("R", fp, value, mpn, "Yageo", desc, h, "https://www.yageo.com/en/Product/Index/rchip/thick_film")


MAIN: Dict[str, Part] = {
    "NRF5340": Part("NRF", "Nordic_AQFN-94-1EP_7x7mm_P0.4mm", "nRF5340-QKAA", "NRF5340-QKAA-R", "Nordic",
                    "Dual Cortex-M33 Bluetooth LE processor, aQFN-94", 0.85, "https://docs.nordicsemi.com/bundle/ps_nrf5340"),
    "NPM1300": Part("PMIC", "QFN-32-1EP_5x5mm_P0.5mm_EP3.6x3.6mm", "nPM1300-QEAA", "NPM1300-QEAA-R", "Nordic",
                    "Li-ion charger and dual buck power chip, QFN-32", 0.90, "https://docs.nordicsemi.com/bundle/ps_npm1300"),
    "GD5F8GM8": Part("NAND", "WSON-8-1EP_8x6mm_P1.27mm_EP3.4x4.3mm", "GD5F8GM8REYIG", "GD5F8GM8REYIGR", "GigaDevice",
                     "8 Gbit SPI NAND flash, 1.8 V, WSON-8 8x6 mm", 0.80, "https://www.gigadevice.com/product/flash/spi-nand-flash/gd5f8gm8re"),
    "NAND_DNP": Part("NAND", "WSON-8-1EP_8x6mm_P1.27mm_EP3.4x4.3mm", "DNP", "", "", "Place for a second flash chip, left empty", 0.0, "", False),
    "TPS7A2018": Part("LDO", "Texas_X2SON-4_1x1mm_P0.65mm", "TPS7A2018PDQN", "TPS7A2018PDQNR", "Texas Instruments",
                      "1.8 V 300 mA low-noise regulator for the microphones, X2SON-4", 0.40, "https://www.ti.com/lit/ds/symlink/tps7a20.pdf"),
    "SDV01": Part("VIB", "Goertek_LGA-6_3.5x2.65mm_SDV01-003", "SDV01-003", "SDV01-003", "Goertek Microelectronics",
                  "Voice vibration sensor with digital sound output (PDM), 3.5x2.65 mm. Datasheet 1.2, with six pads", 1.40,
                  "https://mm.digikey.com/Volume0/opasdata/d220001/medias/docus/6255/SDV01_003.pdf"),
    "LVC3157": Part("CLKSW", "SOT-563", "SN74LVC1G3157", "SN74LVC1G3157DRLR", "Texas Instruments",
                    "Two-way analog switch for the sound clock, SOT-563", 0.60, "https://www.ti.com/lit/ds/symlink/sn74lvc1g3157.pdf"),
    "DRV2605L": Part("HAPTIC", "MSOP-10_3x3mm_P0.5mm", "DRV2605LDGS", "DRV2605LDGSR", "Texas Instruments",
                     "Vibration motor driver, VSSOP-10", 1.10, "https://www.ti.com/lit/ds/symlink/drv2605l.pdf"),
    "USBLC6": Part("ESD_USB", "SOT-666", "USBLC6-2P6", "USBLC6-2P6", "STMicroelectronics",
                   "USB static-discharge protection, SOT-666", 0.62, "https://www.st.com/resource/en/datasheet/usblc6-2.pdf"),
    "SPK0641HT4H": Part("MIC", "Syntiant_LGA-8_3.0x4.0mm_SPK0641HT4H-1", "SPK0641HT4H-1", "SPK0641HT4H-1", "Syntiant",
                        "Microphone with digital sound output (PDM), sound hole on top, 4x3 mm. Formerly sold by Knowles", 1.10,
                        "https://mm.digikey.com/Volume0/opasdata/d220001/medias/docus/8310/SPK0641HT4H-1.pdf"),
    "ANT": Part("ANT", "Johanson_2450AT18D0100_4pad", "2450AT18D0100", "2450AT18D0100001E", "Johanson Technology",
                "2.4 GHz chip antenna, 3.2x1.6 mm", 1.40, "https://www.johansontechnology.com/datasheets/2450AT18D0100/2450AT18D0100.pdf"),
    "X32M": Part("XTAL4", "Crystal_SMD_2016-4Pin_2.0x1.6mm", "32MHz 8pF", "ECS-320-8-37B-CKY-TR", "ECS",
                 "32 MHz crystal, 8 pF load, 10 ppm, 50 ohm, 2.0x1.6 mm", 0.55, "https://ecsxtal.com/store/pdf/ecx-1637b.pdf"),
    "X32K": Part("XTAL2", "Crystal_SMD_2012-2Pin_2.0x1.2mm", "32.768kHz 9pF", "FC-12M 32.7680KA-AC3", "Epson",
                 "32.768 kHz crystal, 9 pF load, 20 ppm, 2.05x1.2 mm", 0.60, "https://www.digikey.ca/en/products/detail/epson/FC-12M-32-7680KA-AC3/5259892"),
    "L_BUCK": Part("L", "L_Murata_DFE201610P", "2.2uH", "DFE201610E-2R2M=P2", "Murata", "Buck inductor, 2.2 uH 20 %, 2.0x1.6 mm", 1.00, _C + "DFE201610E-2R2M"),
    "L_DCC": Part("L", "L_0603_1608Metric", "10uH", "CBMF1608T100K", "Taiyo Yuden", "Processor DC/DC inductor, 10 uH 10 %, 0.47 ohm max", 1.00,
                  "https://www.digikey.com/en/products/detail/taiyo-yuden/CBMF1608T100K/1007994", alt="LSQNB160808T100K (the maker's new number for the same part)"),
    "L_RF": Part("L", "L_0402_1005Metric", "2.2nH", "LQG15HS2N2S02D", "Murata", "Radio matching inductor, 2.2 nH", 0.55, _C + "LQG15HS2N2S02D"),
    "C10U": _cap("10uF 10V", "GRM188R61A106ME69D", "0603", "10 uF 10 V X5R 0603", 1.00, "CL10A106KP8NNNC (Samsung)"),
    "C4U7_0603": _cap("4.7uF 25V", "GRM188R61E475KE11D", "0603", "4.7 uF 25 V X5R 0603", 0.95, "CL10A475KA8NQNC (Samsung)"),
    "C4U7": _cap("4.7uF 10V", "GRM155R61A475MEAAD", "0402", "4.7 uF 10 V X5R 0402", 0.70, "CL05A475KP5NRNC (Samsung)"),
    "C2U2": _cap("2.2uF 25V", "GRM155R61E225KE11D", "0402", "2.2 uF 25 V X5R 0402", 0.70, "CL05A225KP5NSNC (Samsung, 10 V)"),
    "C1U": _cap("1uF 25V", "GRM155R61E105KA12D", "0402", "1 uF 25 V X5R 0402", 0.55),
    "C100N": _cap("100nF", "GRM155R71C104KA88D", "0402", "100 nF 16 V X7R 0402", 0.55),
    "C100N_0201": _cap("100nF", "GRM033R61A104KE15D", "0201", "100 nF 10 V X5R 0201", 0.33),
    "C2N2": _cap("2.2nF", "GRM155R71H222KA01D", "0402", "2.2 nF 50 V X7R 0402", 0.55),
    "C0P7": _cap("0.7pF", "GJM0335C1ER70WB01D", "0201", "0.7 pF 0.05 pF C0G 0201, radio matching", 0.33),
    "C_DNP": Part("C", "C_0402_1005Metric", "DNP", "", "", "Tuning pad for radio matching, left empty until measured", 0.0, "", False),
    "R0": _res("0R", "RC0402JR-070RL", "0 ohm link, replaced when the antenna is tuned"),
    "R2R2": _res("2.2R", "RC0402FR-072R2L", "2.2 ohm 1 %"),
    "R22": _res("22R", "RC0402FR-0722RL", "22 ohm 1 %"),
    "R1K": _res("1k", "RC0402FR-071KL", "1 k 1 %"),
    "R4K7": _res("4.7k", "RC0402FR-074K7L", "4.7 k 1 %"),
    "R10K": _res("10k", "RC0402FR-0710KL", "10 k 1 %"),
    "R47K": _res("47k 1%", "RC0402FR-0747KL", "47 k 1 %, sets the first buck to 1.8 V"),
    "R100K": _res("100k", "RC0402FR-07100KL", "100 k 1 %"),
    "R150K": _res("150k 1%", "RC0402FR-07150KL", "150 k 1 %, sets the second buck to 3.0 V"),
    "TVS": Part("TVS", "D_SOD-882", "PESD5V0U1UL", "PESD5V0U1UL,315", "Nexperia", "One-way static-discharge diode, 5 V, SOD-882, 1.0x0.6 mm", 0.50,
                "https://assets.nexperia.com/documents/data-sheet/PESD5V0U1UL.pdf", alt="TPD1E05U06DPYR (Texas Instruments)"),
    "LED2": Part("LED2", "LED_Kingbright_APHBM2012_2x1.25mm", "APHBM2012SURKCGKC", "APHBM2012SURKCGKC", "Kingbright",
                 "Red and green status LED, 2.0x1.25 mm", 0.45, "https://www.kingbrightusa.com/images/catalog/SPEC/APHBM2012SURKCGKC.pdf"),
    "BTN": Part("SW_PUSH", "SW_SPST_EVQP7A", "EVQP7J01P", "EVQP7J01P", "Panasonic", "Side-push switch, 1.6 N, 3.5x2.9 mm", 1.55,
                "https://industrial.panasonic.com/cdbs/www-data/pdf/ATK0000/ATK0000C378.pdf"),
    "SLIDE": Part("SW_SLIDE", "SW_SPDT_Shouhan_MSK12C02", "MSK12C02", "MSK12C02", "Shou Han", "Two-position slide switch, side actuator", 1.50,
                  "https://www.lcsc.com/product-detail/C431540.html"),
    "J_CARD": Part("J_CARD", "POGO_Target_4P_2.54mm_Bottom", "Dock contacts", "", "", "Hard-gold contact pads on the board underside", 0.0),
    "J_BATT": Part("J_BATT", "PAD_5P_2.0mm", "Battery and motor pads", "", "", "Solder pads, 2.0 mm pitch", 0.60),
    "SWD": Part("SWD", "Tag-Connect_TC2030-IDC-NL_2x03_P1.27mm_Vertical", "TC2030-NL", "", "Tag-Connect",
                "Programming contacts for a Tag-Connect TC2030-IDC-NL cable", 0.0, "https://www.tag-connect.com/product/tc2030-idc-nl"),
    "TP": Part("TP", "TestPoint_Pad_D1.0mm", "Test pad", "", "", "1 mm bring-up test pad on the underside", 0.0),
    "FID": Part("FID", "Fiducial_1mm_Mask2mm", "Fiducial", "", "", "1 mm fiducial for the assembly machine", 0.0),
    "MH": Part("MH", "MountingHole_2.5mm_Pillar", "Pillar hole", "", "", "2.5 mm hole for a case pillar", 0.0),
    "NT": Part("NT", "NetTie-2_SMD_Pad0.4mm", "Net tie", "", "", "Joins a buck's local ground to the ground plane at one point", 0.0),
    "PACK": Part("PACK", "", "3.7V 210mAh with NTC", "CUSTOM 2.0x37.5x38", "", "Lithium-polymer pack, at most 2.0x37.5x38 mm with tape and label, about 210 mAh, protection and 10 k NTC, custom order", 2.0, "", True, False),
    "MOTOR": Part("MOTOR", "", "VCLP0820B004L", "VCLP0820B004L", "Vybronics", "Coin vibration motor, 8 mm wide, 2.1 mm thick plus 0.1 mm tape, 3 V, 35 mA", 2.3,
                  "https://www.digikey.com/en/products/detail/vybronics-inc/VCLP0820B004L/10285889", True, False),
}

DOCK: Dict[str, Part] = {
    "USBC": Part("USBC", "USB_C_Receptacle_HRO_TYPE-C-31-M-12", "TYPE-C-31-M-12", "TYPE-C-31-M-12", "Korean Hroparts", "USB-C receptacle, USB 2.0, 16 pin", 3.31,
                 "https://www.lcsc.com/product-detail/C165948.html"),
    "TPS2552": Part("SWITCH", "SOT-23-6", "TPS2552DBV", "TPS2552DBVR", "Texas Instruments", "Current-limited USB power switch", 1.45, "https://www.ti.com/lit/ds/symlink/tps2553.pdf"),
    "USBLC6": Part("ESD_USB", "SOT-23-6", "USBLC6-2SC6", "USBLC6-2SC6", "STMicroelectronics", "USB static-discharge protection", 1.45, "https://www.st.com/resource/en/datasheet/usblc6-2.pdf"),
    "SMBJ5": Part("TVS", "D_SMB", "SMBJ5.0A", "SMBJ5.0A-TR", "STMicroelectronics", "VBUS surge clamp", 2.65, "https://www.st.com/resource/en/datasheet/cd00001366.pdf",
                  alt="SMBJ5.0A-13-F (Diodes Inc.), SMBJ5.0A (Littelfuse)"),
    "PINS": Part("PINS", "MillMax_0908_4P_2.54mm", "4x 0908-1", "0908-1-15-20-75-14-11-0", "Mill-Max", "Spring pin, 6.99 mm tall, 60 g at 0.70 mm travel (4 per dock)", 7.14,
                 "https://www.mill-max.com/products/datasheet/0908-1-15-20-75-14-11-0", by_hand=True),
    "C10U": _cap("10uF 16V", "GRM188R61C106MA73D", "0603", "10 uF 16 V X5R 0603", 1.0, "CL10A106MA8NRNC (Samsung, 25 V)"),
    "C1U": _cap("1uF 25V", "GCM188R71E105KA64D", "0603", "1 uF 25 V X7R 0603", 1.0),
    "R5K1": _res("5.1k 1%", "RC0603FR-075K1L", "5.1 k 1 %", "R_0603_1608Metric", 0.55),
    "R43K": _res("43k 1%", "RC0603FR-0743KL", "43 k 1 %, sets the current limit", "R_0603_1608Metric", 0.55),
    "R2K2": _res("2.2k", "RC0603FR-072K2L", "2.2 k 1 %", "R_0603_1608Metric", 0.55),
    "R10K": _res("10k", "RC0603FR-0710KL", "10 k 1 %", "R_0603_1608Metric", 0.55),
    "LED": Part("LED", "LED_0603_1608Metric", "Green", "APT1608LZGCK", "Kingbright", "Green power LED 0603", 0.90, "https://www.kingbrightusa.com/images/catalog/SPEC/APT1608LZGCK.pdf"),
    "MH": Part("MH", "MountingHole_2.2mm_M2", "M2 hole", "", "", "2.2 mm hole for an M2 screw", 0.0),
    "TP": Part("TP", "TestPoint_Pad_D1.5mm", "Test pad", "", "", "1.5 mm test pad", 0.0),
    "FID": Part("FID", "Fiducial_1mm_Mask2mm", "Fiducial", "", "", "1 mm fiducial for the assembly machine", 0.0),
}
