# VoxCard Rev A — Open-Source Firmware Architecture (Zephyr RTOS / nRF Connect SDK)

> **License**: MIT / Apache-2.0 compatible with Zephyr RTOS.
> **Target SoC**: Nordic Semiconductor `nRF5340` (Dual-Core Arm Cortex-M33: `128 MHz` Application Core + `64 MHz` Network Core).

---

## 1. Dual-Core Responsibility Split

| Core | Clock / Power State | Responsibilities |
| :--- | :--- | :--- |
| **Application Core (`cpuapp`)** | `64 MHz` active / `128 MHz` Opus burst / System OFF sleep | PDM (`2× ICS-41350`) & TDM (`LIS25BA`) DMA audio capture, fixed-point **Opus 16 kbps / 24 kbps** encoding, LittleFS / ring-buffer QSPI NAND (`2× W25N04KW`) storage, `nPM1300` PMIC I2C fuel-gauge & charger telemetry, `DRV2605L` haptic cues, USB 2.0 MSC/CDC offload when docked |
| **Network Core (`cpunet`)** | `64 MHz` duty-cycled BLE 5.4 | Low-energy BLE GATT control service (start/stop, battery SoC, mode telemetry), high-throughput BLE 2M PHY chunked audio transfer (with CRC32 + resume offset), OTA DFU via MCUboot |

---

## 2. Recording Pipeline & State Machine

```
[DEEP SLEEP (<3 uA)]
    |-- Long-press SW1 (0.6s) / BLE START_REC --> [HAPTIC PULSE (1x sharp click)]
                                                        |
                                                        v
                                           [CHECK SW2 MODE SLIDER]
                                            /                   \
                             SW2 = AMBIENT /                     \ SW2 = CALL_VPU
                                          v                       v
                         Enable 2x ICS-41350 PDM         Enable ST LIS25BA TDM
                         (16kHz Stereo -> Beamform)      (16kHz Mono Bone-Conduction)
                                          \                       /
                                           v                     v
                                  [DSP Front-End: HPF 80Hz + AGC + VAD]
                                                    |
                                                    v
                                  [Opus Encoder: 16 kbps Wideband (20ms frames)]
                                                    |
                                                    v
                                  [64 KB RAM Ring Buffer -> QSPI NAND Burst Write]
                                                    |
    |-- Long-press SW1 / Dock Insert / Low Batt --> [FLUSH + CLOSE OGG/OPUS + HAPTIC (2x pulse)]
```

### 2.1 Why RAM-Buffered Burst Writes Matter for Battery Life
Writing continuously to NAND flash keeps flash charge pumps active. Buffering `64 KB` in `nRF5340` SRAM (`512 KB` total) accumulates **`32 seconds`** of `16 kbps` Opus audio before waking `W25N04KW` for a single `< 15 ms` QSPI page-program burst — keeping average flash power under `0.4 mW`.

---

## 3. Host Sync & Open AI Transcription Integration (BYO Cloud or Local)

VoxCard intentionally decouples hardware from proprietary subscriptions:
- **USB-C Dock Mode (Fastest)**: Snapping VoxCard onto **VoxDock** enumerates as a standard **USB Mass Storage (`.opus` files) + CDC-ACM JSON CLI** device. A 10-hour recording (`~72 MB`) transfers in `< 70 seconds` over USB 2.0 Full-Speed (`12 Mbps`).
- **BLE Mobile Sync**: Open GATT protocol (`UUID 0x5643xxxx`, documented JSON-over-GATT + L2CAP CoC bulk channel) pairs with any open-source iOS/Android/macOS companion app.
- **Pluggable AI Pipeline**: `.opus` recordings feed directly into local **Whisper.cpp / SenseVoice / FunASR** or cloud LLMs (Gemini / OpenAI / Claude) for speaker diarization, chapter summaries, and action items — **zero mandatory cloud lock-in**.

---

## 4. Proposed Repository Layout for Firmware Bring-Up (`Rev A -> Rev B`)

```text
firmware/
├── ARCHITECTURE.md            # This document
├── CMakeLists.txt             # (Planned) Zephyr west application root
├── prj.conf                   # (Planned) CONFIG_AUDIO_DMIC, CONFIG_OPUS, CONFIG_USB_DEVICE_STACK
├── boards/arm/voxcard_reva/
│   ├── voxcard_reva_cpuapp.dts  # Pinmux matching KiCad Rev A netlist
│   └── voxcard_reva_cpunet.dts
└── src/
    ├── audio_capture.c        # PDM + LIS25BA TDM switcher
    ├── opus_storage.c         # 64 KB ring buffer -> W25N04KW QSPI NAND
    ├── pmic_npm1300.c         # I2C0 charger, fuel gauge, thermal throttle (>42°C)
    └── ble_sync_service.c     # GATT control + L2CAP bulk offload
```
