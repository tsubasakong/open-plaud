# VoxCard Rev A — Launch Video Production Plan (for Launch Video Studio)

This blueprint prepares **VoxCard** for immediate 9:16 vertical or 16:9 horizontal commercial launch film generation inside `launch-video-studio` once the GitHub repository is published (or previewed locally).

---

## 1. Story Positioning & Messaging Guardrails

- **Core Hook**: *"We open-sourced an ultra-slim 3.4 mm magnetic AI voice recorder — PCB, CNC shell, magnetic dock, SPICE, and thermal FEA included."*
- **Authenticity & Legal Framing**: Never imply affiliation with Plaud; celebrate **"Clean-Room Open Hardware — Fork It, Mill It, Flash Your Own AI"**.
- **Hero Visual Assets Generated Directly from Real Engineering Kernels**:
  - Real KiCad 4-layer PCB top/bottom SVG & 3D renders (`ecad/voxcard_main/exports/`)
  - Real Build123d multi-part CNC aluminum enclosure + quarter cross-section + exploded renders (`mcad/exports/`)
  - Real Ngspice power-rail & LDO PSRR waveform plots (`sim/spice/exports/`)
  - Real CalculiX steady-state charging temperature contour on the aluminum shell (`sim/thermal_fea/exports/`)

---

## 2. 30-Second Vertical (9:16) 5-Act Anti-PPT Shot List

| Act / Time | Polarity & Shot Scale | Visual Anchor (100% Real Assets) | Kinetic Stomp Copy (<= 12 words) | Audio / SFX Beat |
| :--- | :--- | :--- | :--- | :--- |
| **Act 1: Hook** (`0.0–5.0s`) | Dark Obsidian (`#090D16`) • Full-Bleed Stomp + 3D Hero | Rotating/settled **VoxCard 3D CNC Shell + PEEK RF Window** render with `3.40 mm` tabular odometer callout | **"OPEN-SOURCE AI VOICE HARDWARE. 3.4 MM THIN."** | Sub-drop + crisp metallic click |
| **Act 2: X-Ray Cutaway** (`5.0–12.0s`) | Dark -> **PolarityWipe** -> Daylight Hairline (`#F8FAFC`) | **Quarter Cross-Section + SplitCompareWipe**: Top CNC shell vs Internal Side-by-Side Battery + 4-Layer PCB stackup | **"DUAL MEMS + BONE VPU. ZERO PROPRIETARY LOCK-IN."** | WhipPanIn whoosh + tactile switch snap |
| **Act 3: Real ECAD Proof** (`12.0–18.5s`) | Dark Blueprint (`#0B1120`) • Macro-Viewport PCB | Real **KiCad 4-Layer PCB** top/bottom macro view + `0 DRC ERRORS` / `140 HR OPUS` odometer | **"4-LAYER KICAD. 0 DRC ERRORS. JLCPCB READY."** | Crisp PCB relay tick + dataflow rail pulse |
| **Act 4: Thermal & SPICE Proof** (`18.5–24.5s`) | Daylight Technical (`#F8FAFC`) • Dual-Stage Telemetry | **CalculiX Thermal FEA Contour** (`T_max` skin temp) + **Ngspice 75 dB LDO PSRR** waveform | **"NOT JUST A CONCEPT. SPICE & THERMAL VERIFIED."** | Clean synth swell + telemetry chime |
| **Act 5: Dock + CTA** (`24.5–30.0s`) | Dark Obsidian (`#090D16`) • PortalZoomOut | **VoxCard + VoxDock Magnetic USB-C Dock** side-by-side + MIT / GitHub badge | **"MIT LICENSE. FORK THE REPO. BUILD YOUR OWN."** | Magnetic snap SFX + resolving chord |

---

## 3. Ready-to-Run Command in Launch Video Studio

Once ready to produce the MP4 + Cover PNG, run in `/Users/frankhe/launch-video-studio`:
1. Point the capture/asset importer at `/Users/frankhe/open-ai-recorder/` exports (`ecad/`, `mcad/`, `sim/`).
2. Prompt: `"竖版 中文 基于 /Users/frankhe/open-ai-recorder 开源硬件 VoxCard 的真工程资产生成 30 秒发布片"`.
