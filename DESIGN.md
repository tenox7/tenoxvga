# TenoxVGA v2 — Design

Status: draft 1, 2026-11-29. Local only. Not committed.

## 1. Goal

Convert Atari TT TT-HIGH (1280×960 mono, ECL) to HDMI.
Pixel perfect. Lag ≈ 0. Strong noise rejection.

## 2. Requirements

| # | Requirement |
|---|---|
| R1 | Use both ECL+ and ECL− (differential). Priority. |
| R2 | HDMI out, pixel perfect. |
| R3 | Lag < 2 ms. No full-frame buffer in the default path. |
| R4 | Reject TT noise. No "contrast 100%" trick needed. |
| R5 | PC monitors only. TVs not required. |
| R6 | VGA out: optional (footprint, not fitted). |
| R7 | No scope available → board must measure itself. |
| R8 | Factory assembly OK. FPGA in TQFP-144 (no BGA). |
| R9 | Plugs into TT port directly, like v1. No TT mods, no drivers. |

## 3. Input signal (TT-HIGH)

Source: TTM195 service manual (`research/eclvga.pdf`), TT030 service manual.

| Item | Value |
|---|---|
| Pixel clock | 128.86 MHz (7.76 ns), tolerance ±0.1 % |
| Line | 1792 px total, 1280 active, HSYNC 192 px, front porch −60 px |
| Frame | 1004 lines total, 960 active, VSYNC 4 lines |
| H / V | 71.908 kHz / 71.622 Hz |
| Video | 1 bit, balanced ECL, 120 Ω |
| Sync | separate TTL, negative |

TT port (DE-15) pins used:

| Pin | Signal | v2 use |
|---|---|---|
| 4 | Mono out + (ECL) | receiver + |
| 15 | Mono out − (ECL) | receiver − |
| 13 | HSYNC | Schmitt → FPGA |
| 14 | VSYNC | Schmitt → FPGA |
| 9 | Mono detect | 100 Ω to GND (forces TT-HIGH) |
| 5, 10 | GND | GND |
| 1–3, 6–8, 11, 12 | RGB, returns, open | not connected |

TT PSU has −5 V (0.4 A). The TT ECL driver part is not known (scanned schematic).

## 4. Architecture

```
            ┌────────────── TT DE-15 male ──────────────┐
ECL+ (4) ───┤ term 120Ω→−2V ─┐                           │
ECL− (15) ──┤ term 120Ω→−2V ─┴─► SN65LVDS34 ─► VID ──┐   │
HSYNC (13) ─┤ 10k↑ ─► 74LVC2G17 ─► HS ───────────────┤   │
VSYNC (14) ─┤ 10k↑ ─► 74LVC2G17 ─► VS ───────────────┤   │
Pin 9 ──────┤ 100Ω → GND                             │   │
            └────────────────────────────────────────┼───┘
                                                     ▼
 25 MHz ─► Si5351A ─► PIXCLK 128.86 MHz ─────► ECP5 LFE5U-25F ─► TFP410 ─► TPD12S016 ─► HDMI
              ▲ I2C                               ▲ SPI  │                    ▲ DDC/HPD
              └──────────── RP2040 ───────────────┘      ├─► VGA option (DNP)  │
                                                         └─► PSRAM (60 Hz)      │
                              │ USB (power, update, diag) ─────────────────────┘ EDID
 USB-C 5V ─► 3.3 V buck ─► 2.5 V, 1.8 V LDOs; 1.1 V buck;  TPS60400 −5 V (termination only)
```

Split of work:
- FPGA: all fast logic. Capture, timing, line buffer, output, OSD.
- RP2040: all slow logic. Clock lock loop, EDID, mode select, USB, FPGA config.

## 5. ECL input (fixes R1)

Why v1 dropped ECL−: v1 uses a single-ended analog amp (AD8009). Both lines need a fast difference amp with matched resistors, gain and offset trim, at −1.3 V common mode. Hard to control.

v2: no analog amp. A differential receiver makes the 1/0 decision from (ECL+ − ECL−). Nothing to trim.

Termination (both lines identical, copy of TTM195 load, proven on v1 ECL+):

| Part | Value | Net |
|---|---|---|
| R_a (each line) | 200 Ω 1 % | line → GND |
| R_b (each line) | 300 Ω 1 % | line → −5 V |
| Result | 120 Ω to −2 V | |
| R_diff | 120 Ω, DNP | across pair (option) |
| CM choke | footprint, 0 Ω links fitted | option |

- TT driver: DP8516, 100K ECL open-emitter outputs on −5 V, no pull-downs in the TT (TT030 schematic sheet 12). So the termination is required: with JP201/JP202 cut there is no video. Keep them bridged.
- Solder jumpers let you change termination without a new board.
- Put termination at the receiver pins. Route ECL± as a coupled pair.
- ESD on ECL lines must be **bidirectional** (signals are negative). Unidirectional diodes to GND will clamp the signal.
- Current from −5 V: about 12 mA per line, 25 mA total.

Receiver: TI SN65LVDS34 (dual) or SN65LVDS33 (quad).
- Common mode −4 … +5 V (ECL is −0.9 / −1.7 V).
- Threshold ±50 mV, hysteresis 50 mV.
- 3.3 V supply, LVTTL out, 400 Mbps (need 129 Mbps).
- Do not use the LVDT variant (built-in 110 Ω termination).
- Unused channel: 2A and 2B both to GND (a 3.3 V differential input is above the limit).

## 6. Sync and mono detect

- HSYNC, VSYNC: 10 kΩ pull-up to 3.3 V, 100 Ω series, SN74LVC2G17 (Schmitt, 5 V tolerant inputs).
- FPGA checks each sync pulse: width and period must fit a window. Bad pulses are ignored. Counters keep running ("flywheel") if a pulse is missing.
- v1 needed a one-shot to fix the −60 px front porch. v2 regenerates all output sync in the FPGA, so this is not needed.
- Pin 9: 100 Ω to GND, as v1.

## 7. Clock lock (genlock)

Goal: one clock that is exactly the TT pixel clock, in phase with the TT pixels. Then output timing is an exact ratio of it.

1. Si5351A (25 MHz crystal) makes PIXCLK ≈ 128.86 MHz. CLK0 MultiSynth = 6 (integer), VCO ≈ 773 MHz (range 600–900). PLL-A feedback is fractional: step 3.97 Hz (0.031 ppm), with sigma-delta for finer steps. The RP2040 writes it once per TT frame (I2C).
2. Frequency: the FPGA counts capture clocks per TT frame. Target: 1792 × 1004 = 1799168. The RP2040 averages 4, then 16, then 64 frames and sets the frequency.
3. Phase: 2 samples per pixel (DDR). q0 is the data sample. The other sample is half a pixel away, on the edge. At each video edge the FPGA says if it saw the old pixel ('early') or the new one ('late'). Counts per frame: registers 0x0A, 0x0B.
4. RP2040 PI loop on p = (late − early) / (late + early). Si5351 higher = samples earlier. kp 3 Hz, ki 0.15 Hz per frame. When the loop holds the edge sample on the edge, q0 is in the centre of the eye.
5. Clock slip (frame count ≠ 1799168) adds a frequency term. So the loop can not stay one pixel off.
6. Pairing: Lattice documents Q0 = positive-edge data, Q1 = negative-edge data, but not which negative edge (before or after) pairs with Q0. So the edge sample is q1 of this pixel or of the one before (ctrl[7]). With the wrong one, p does not swing to both signs during a small frequency offset. The firmware tries both, keeps the right one and saves it in flash.
7. No picture detail (few edges): hold, follow drift with the frame count. Lock again only after 16 frames with detail.
8. Model in `fw/test/test_host.c`: jitter, TT drift, crystal error, blank screen, both pairings. Locks in 183–239 frames (2.6–3.3 s). q0 stays ≥ 0.31 pixel from the edges (0.5 = centre).

Phase scan (diagnostic, `eye` command): the ECP5 PLL steps the sample clock (1/8 VCO period, ≈ 0.19 ns; 40 steps per pixel). Shows early, late and disagree per step.

Output clock: ECP5 PLL from PIXCLK with a fixed ratio. Output frame time = TT frame time, exactly. No drift, no dropped frames, no tearing.

## 8. Output modes

Modes 0–2: frame locked to the TT, about 0 lag. Modes 3, 4: 60 Hz with a frame buffer, only for monitors that reject 71.6 Hz. Image 1:1, black border where needed.

| # | Mode | Ratio | Total | Pixel clock | H | Lag | Buffer |
|---|---|---|---|---|---|---|---|
| 0 | 1280×960 @ 71.6 (TT timing) | 1 | 1792×1004 | 128.860 MHz | 71.91 kHz | 23 µs | 2 lines |
| 1 | 1280×1024 @ 71.6 | 33/32 | 1757×1056 | 132.887 MHz | 75.63 kHz | 0.68 ms → 0.03 ms | 49 lines |
| 2 | 1920×1080 @ 71.6 | 5/4 | 2008×1120 | 161.075 MHz | 80.22 kHz | 1.41 ms → 0.03 ms | 101 lines |
| 3 | 1280×1024 @ 60 (VESA DMT) | free | 1688×1066 | 108.000 MHz | 63.98 kHz | 0.6–16 ms | PSRAM, 2 frames |
| 4 | 1920×1080 @ 60 (CEA-861) | free | 2200×1125 | 148.500 MHz | 67.50 kHz | 0.6–16 ms | PSRAM, 2 frames |

Lag = time from a TT pixel on the DE-15 to the same pixel on the TFP410 pins, top row → bottom row. Measured in the full-frame simulation (`make sim-full`).

- Lag changes from top row to bottom row. Output lines are shorter than TT lines, so the output catches up during the frame.
- 1 frame = 13.96 ms. Worst lag = 1/10 frame.
- Line buffer worst case: 101 × 1280 bit = 16 KB. ECP5-25F has 126 KB block RAM (56 × 18 kbit).
- All clocks < 165 MHz (TFP410 limit). The TFP410 bus is SSTL18 (ECP5 limit 400 MHz, not the 150 MHz of LVCMOS33).
- vreset (register 0x13) sets the lag. It depends on v_start: firmware must recompute it when v_start changes (see REVIEW.md).
- 4K monitors with integer scaling of 1080p also give 1:1 (2×).
- The monitor's own lag adds on top. Use game mode.
- Mode select: auto from EDID (native size, V range ≥ 72 Hz, H range). No 71.6 Hz mode fits: mode 4 (native width ≥ 1920) or mode 3. Button override (auto, 0–4). Saved in flash.

60 Hz modes (3, 4), `fpga/rtl/fb60.v`, `psram.v`:

- Output clock: Si5351 CLK2 from PLL B (108 / 148.5 MHz), not locked to the TT. Capture is genlocked as in the other modes (CLK0, PLL A).
- PSRAM APS6404L (8 MB), QPI, SCK = capture clock / 2 = 64.4 MHz. Two frame buffers, A and B. Each TT frame goes into the other one. Each row = 2 bursts of 80 bytes; CE# low 2.7 µs (limit 4 µs). PSRAM busy about 67 %.
- Each output frame, in its vertical blanking, the reader chooses: the buffer being written, if 8 or more rows are in it; else the last full one. The writer is faster (71.6 > 60) and stays ahead, so each output frame is one whole TT frame: no tearing. About 1 in 6 TT frames is not shown.
- The reader keeps 4 rows ahead in block RAM (out_buf). Register 0x16 counts rows shown before they came from the PSRAM (want 0).
- Lag 0.6–16 ms, about 8 ms on average.

## 9. FPGA (ECP5 LFE5U-25F-6TG144C)

Modules:

| Module | Function |
|---|---|
| ecl_capture | DDR sample, edge phase detector (early/late), disagree count |
| tt_timing | H/V counters on PIXCLK, sync window check, flywheel |
| lock_meas | clocks per line, HSYNC edge phase, line period vs 25 MHz |
| line_buf | dual-port BRAM ring, 128 × 1280 bit |
| fb60, psram | 60 Hz modes: frame buffer in the PSRAM (QPI controller), out_buf (4 rows) |
| out_timing | per-mode totals, DE/HS/VS, frame offset to TT VSYNC |
| osd | text overlay (8×16 font), diagnostics and menu |
| tfp410_if | 24-bit single-edge bus (12 pins, each drives 2 TFP410 inputs), differential IDCK, DE, HS, VS |
| vga_if | option: 1-bit → resistor DAC, sync (DNP) |
| spi_regs | registers for RP2040 |

- Config: slave SPI from RP2040. No separate FPGA flash.
- Toolchain: Yosys + nextpnr-ecp5 (open source), YosysHQ OSS CAD Suite in Docker (`fpga/docker`).
- Pixel data is 1 bit, so the TFP410 bus gets the same bit on all lines (OSD may use grey).
- Package: TQFP-144, 0.5 mm pitch. 99 I/O. 12F and 25F share the pinout; pin 32 is GND on both.

Pin plan (VCCIO = 3.3 V, except bank 2 = 1.8 V). Generated into `fpga/tenoxvga2.lpf` by `kicad/gen/lpf.py`:

| Bank | Pins | Use |
|---|---|---|
| 6 | 24, 26, 28 | VID, HS_IN, VS_IN (near the input). 27 is unused: it is the pair pin of 26 |
| 6 | 37 (LLC_GPLL0T_IN) | PIXCLK_A from Si5351 CLK0 |
| 3 | 69 (LRC_GPLL0T_IN) | PIXCLK_B from Si5351 CLK2 |
| 0 | 128 (PCLKT0_0) | REFCLK from Si5351 CLK1 |
| 8 | 54, 47, 46, 48, 49 | Config slave SPI: CCLK, MOSI, MISO, SN, HOLDN |
| 8 | 57, 55, 56 | PROGRAMN, INITN, DONE (4.7k pull-ups) |
| 8 | 58, 59, 62 | CFG_2, CFG_1 = 330 Ω to GND; CFG_0 = 4.7k to 3.3 V → slave SPI |
| 8 | 39, 41, 40, 44, 45 | Register SPI (SCK, MOSI, MISO, CSN) + IRQ to RP2040 (after config) |
| 8 | 60, 61, 63, 64 | JTAG header (DNP). TDI/TMS/TDO 4.7k up, TCK 4.7k down |
| 2 (1.8 V) | 88–95, 97, 99, 102–108 | TFP410, SSTL18: VS, HS, DE, D0–D11, IDCK pair 99/97 (98 unused) |
| 3 | 72 | FPGA LED |
| 1 | 110–114 | VGA option R, G, B, HS, VS |
| 1 | 115–120 | PSRAM CLK, CS, D0–D3 (8 mA, fast slew). CS 1k pull-up: high while the FPGA is not configured (ECP5 pulls down up to 150 µA). CLK 22 Ω series. D0–D3 pull-down (modes 0–2) |

Power filter (Lattice FPGA-TN-02038): VCC 2 × 10 µF + 100 nF per pin; VCCAUX 120 Ω bead + 10 µF + 100 nF per pin; VCCIO 10 µF + 100 nF per pin (VCCIO2: 1 µF + 100 nF). Bulk is limited by the TLV62569 (10–47 µF per rail).

## 10. RP2040

- Holds FPGA bitstream + firmware in its QSPI flash (W25Q16 or larger).
- Configures ECP5 (slave SPI, PROGRAMN, INITN, DONE).
- Si5351 setup and lock loop (I2C).
- Reads EDID over DDC (through TPD12S016).
- USB device on the USB-C port: CDC serial for diagnostics, UF2 for firmware + bitstream update.
- Button: short = test pattern, long (1 s) = next mode (auto, 0–4).
- LEDs: power, lock, status.

GPIO map:

| GPIO | Signal | GPIO | Signal |
|---|---|---|---|
| 0, 1 | UART TX, RX (debug header) | 16, 17 | Si5351 I2C SDA, SCL |
| 2–5 | FPGA config SPI0: SCK, MOSI, MISO, CSN | 18, 19 | DDC SDA, SCL |
| 6, 7, 8 | PROGRAMN, INITN, DONE | 20, 21, 22 | HDMI HPD, CT_HPD, LS_OE |
| 9 | TFP410 PD (low = off) | 23 | Button |
| 10–13 | Register SPI1: SCK, MOSI, MISO, CSN | 24, 25 | LED lock, LED status |
| 14 | FPGA IRQ | 26 (ADC0) | Sense 1.1 V |
| 15 | TFP410 MSEN | 27 | spare |
| | | 28, 29 (ADC2, ADC3) | Sense −5 V, sense VBUS |

## 11. Power

Input: USB-C, 5 V. 5.1 kΩ CC pull-downs. Data lines to RP2040. SMF5V0A TVS on VBUS. 0.75 A polyfuse (0.5 A holds only 0.39 A at 50 °C).

| Rail | Source | Loads | Est. current |
|---|---|---|---|
| 3.3 V | buck from 5 V | ECP5 VCCIO, TFP410, RP2040, Si5351, LVDS34, LVC | 400 mA |
| 1.1 V | buck from 5 V, EN from 3.3 V | ECP5 core | 200 mA |
| 2.5 V | ME6211 LDO from 3.3 V | ECP5 VCCAUX | 30 mA |
| 1.8 V | TLV75518 LDO from 3.3 V | ECP5 VCCIO2 + TFP410 VREF (SSTL18 bus) | 20 mA |
| −5 V | TPS60400 inverter from 5 V (no enable: always on) | ECL termination only | 25 mA |
| 5 V HDMI | TPD12S016 load switch | HDMI pin 18 | 55 mA |

Estimate: 0.34 A typical, 0.54 A worst case from VBUS (1.7–2.6 W). Use a USB-C charger or a USB 3 port: USB 2.0 ports give 0.5 A.

- Sequence: the 1.1 V buck EN comes from 3.3 V, so VCCIO is up before VCC (Lattice rule).
- RP2040 ADC reads VBUS (100k/100k), −5 V (10k to 3.3 V / 20k to −5 V → 0.53 V at −5 V) and 1.1 V.
- TPS60400 output is about −4.6 V at 25 mA (15 Ω). Termination becomes 120 Ω to −1.84 V: no problem for a differential receiver.

## 12. HDMI output

- TFP410 (DVI 1.0, 25–165 MHz, 3.3 V). Pin-strapped, I2C not used.
- Input mode: 24-bit single-edge (BSEL = 1, EDGE = 1), low swing (VREF = 0.86 V from 1.8 V), differential IDCK (DSEL = 1).
  12-bit DDR failed at 161 MHz: the ECP5 gives 0.88 ns data valid, the TFP410 needs 0.9 / 1.0 ns.
  Now: 3.1 ns − 0.67 ns each side, the TFP410 needs 1.2 / 1.3 ns.
- The picture is 1 bit, so DATA[n+12] is tied to DATA[n]: 12 FPGA pins drive all 24 inputs.
- IDCK = clk inverted (ODDR), so its rising edge is in the middle of the data eye. 22 Ω series on the pair.
- TPD12S016 VCC5V from VBUS (before the polyfuse): less drop on HDMI 5 V (spec 4.8–5.3 V). TFP410 PD has a pull-down (off until firmware).
- TPD12S016: ESD on TMDS, DDC level shift 3.3↔5 V, HPD, current-limited 5 V out.
- HDMI type A receptacle. DVI signalling over HDMI: PC monitors accept it.

## 13. Diagnostics (no scope)

Shown on USB serial (OSD: not yet):
- H freq, V freq, measured pixel clock, lines per frame, clocks per line.
- Lock state, loop error, Si5351 trim value.
- Eye map (early, late, disagree per phase step).
- Disagree count, bad lines per frame.
- Selected mode, EDID summary.

Test pattern mode: FPGA makes its own 1280×960 pattern (checkerboard, 1-px lines) without a TT.

## 14. PCB

- 4 layers: SIG / GND / PWR / SIG. Solid GND under all fast signals.
- ECL±: coupled pair, short, termination at receiver.
- TMDS: 100 Ω diff pairs, length matched, short to connector.
- Plugs straight into the TT, no cable. v1 needed a short VGA cable: no room at the TT port, and the cables pulled it out.
- Outline: no larger than a VGA cable plug in cross-section: width ≤ 33 mm (J201 flange 30.8 mm), all parts on the top side,
  ≤ 12 mm tall. Length about 100 mm. J201 (right angle) one end; HDMI + USB-C other end, cables go away from the TT.
- Fixing: J201 hex posts removed. 2 × 4-40 thumb screws (as on a VGA cable, about 15 mm) go through the J201 flange holes
  (25.0 mm apart) into the TT posts. Keep-out behind each flange hole: no parts, room for fingers. Not in the JLC BOM.
- 3D-printed case: slim shell, open at the thumb screws, strain relief for the HDMI and USB cables.
- ECP5 TQFP-144, 0.5 mm pitch. Factory assembly (JLCPCB / PCBWay). 4 layers still recommended (GND plane, TMDS, 1.1 V).

## 15. BOM (first pick; full list with LCSC numbers: `kicad/bom.csv`)

| Ref | Part | Note |
|---|---|---|
| FPGA | Lattice LFE5U-25F-6TG144C | TQFP-144, open toolchain |
| MCU | Raspberry Pi RP2040 + W25Q16JV + 12 MHz XTAL | |
| CLK | Skyworks/SiLabs Si5351A-B-GT + 25 MHz XTAL | |
| RX | TI SN65LVDS34 | wide CM receiver |
| SYNC | TI SN74LVC2G17 | Schmitt |
| TX | TI TFP410PAP | DVI 165 MHz |
| HDMI ESD | TI TPD12S016 | |
| NEG | TI TPS60400 | −5 V, 60 mA (LM2776 is not at LCSC) |
| PWR | 2 × TLV62569 buck, ME6211 2.5 V LDO, TLV75518 1.8 V LDO | |
| J1 | DE-15 male, right angle: Connfly DS1038-15MBNSIA74-0CC | Footprint rows 2.54 mm apart (drawing). Remove its 2 hex posts: they hit the TT posts. Plugs straight into the TT, no cable |
| J2 | HDMI type A | |
| J3 | USB-C receptacle (USB 2.0) | |
| PSRAM | AP Memory APS6404L-3SQR-SN, 8 MB QSPI | 60 Hz frame buffer (C5333729) |
| Option | VGA DE-15 | DNP |

## 16. Risks and open items

| # | Risk | Plan |
|---|---|---|
| 1 | TT ECL driver: DP8516, 100K ECL, open emitters, no pull-downs in the TT | Termination required, jumpers stay bridged; eye map shows result |
| 2 | Exact TT pixel clock unknown (±0.1 %) | Measured at run time |
| 3 | Si5351 trim during run may glitch | Prototype. Plan B: VCXO + PWM DAC. Plan C: 4× oversampling, all digital |
| 4 | Monitor rejects 72 Hz | EDID check; 60 Hz modes 3, 4 (PSRAM frame buffer, lag up to 16 ms) |
| 5 | ECP5 phase-step size, PLL limits | Check Lattice TN-02200 |
| 6 | TFP410 rated 0–70 °C | OK for desk use |
| 7 | LFE5U-25F-6TG144C is not stocked at LCSC | JLC global sourcing from Mouser (REVIEW.md decision 1) |
| 8 | Monitors with a 60 Hz or 80 kHz limit (mode 2 is 80.2 kHz) | Mode 1 is inside the 1280×1024 @ 75 Hz limits (132.9 MHz, 75.6 kHz). Others: 60 Hz modes |

## 17. Bring-up (no scope)

1. Power rails, USB enumerates, RP2040 runs.
2. RP2040 loads FPGA. FPGA test pattern on HDMI (no TT).
3. Connect TT. Read H/V freq on USB serial.
4. Lock loop: check 1792 clocks per line, stable.
5. Genlock: pairing found and saved (`s`). `eye` shows the eye.
6. Picture. Check disagree counter = 0 for minutes.
7. Do not cut JP201/JP202 (no video without termination). Optional: fit R_diff 120 Ω, keep it if the eye is wider.
8. Test each output mode on 2–3 monitors.

## 18. Next steps

1. ~~KiCad project, 5 sheets~~ done: `kicad/` (see section 19).
2. ~~Check every part against its datasheet~~ done (REVIEW.md).
3. ~~LCSC part numbers~~ done: `kicad/bom.csv`.
4. ~~FPGA HDL~~ done: `fpga/`, timing met in all 5 modes, pixel-perfect simulation.
5. ~~FPGA source~~ done: TQFP-144 via JLC global sourcing from Mouser (REVIEW.md decision 1).
6. Schematic review (REVIEW.md). Fix findings in `gen/design.py`.
7. ~~RP2040 firmware~~ done: `fw/` (section 21). Builds, host tests pass. Not run on hardware.
8. PCB layout: 4 layers, about 85 × 41 mm, TMDS pairs matched, ECL coupled pair.
9. Update the 3D-printed case.
10. Order 5 assembled prototypes (JLCPCB).
11. Bring-up (section 17). Calibrate h_start on a real TT.

Option before layout: test the clock lock (risk 3) on an ECP5 dev board (e.g. ULX3S) with a Si5351 breakout.

## 19. KiCad project (`kicad/`)

- KiCad 10. Open `kicad/tenoxvga2.kicad_pro`.
- Sheets: Power, TT input, FPGA, Clock + MCU, HDMI. Nets connect by label name; global labels go across sheets.
- Custom symbols in `tenoxvga2.kicad_sym`: LFE5U-25F-6TG144C (5 units, from the Lattice pinout CSV), SN65LVDS34D, TPD12S016PW.
- Made by `gen/build.py` from the netlist in `gen/design.py`. Regenerate: `python3 gen/build.py . gen/ecp5u25.csv`. This overwrites the .kicad_sch files, so hand edits are lost. Use the generator until the netlist is stable, then edit in KiCad only.
- Parts are auto-placed in function blocks (`block()` in design.py), one dashed box per circuit.
- `gen/check.py`: ERC (0 errors, 0 warnings), KiCad netlist = `gen/design.py` (800 pins, 0 differences), every pin on a footprint pad.
- `gen/export.py`: `tenoxvga2.pdf` and `bom.csv` (JLCPCB format, LCSC numbers from `gen/parts.py`).
- `gen/lpf.py`: FPGA pin file from the same netlist, so the pins can not disagree.
- Ref numbers: sheet number × 100 (R1xx power, R2xx input, R3xx FPGA, R4xx clock/MCU, R5xx HDMI).

## 20. FPGA (`fpga/`)

- `rtl/`: top.v (mode table, registers), ecl_capture (IDDR), tt_timing (capture counters, ring write),
  line_buf (16 × DP16KD, output register), out_timing (6-stage pipeline), tfp410_if, spi_regs, PLLs,
  fb60 + psram (60 Hz modes).
- One bitstream per output mode (MODE 0–4). The RP2040 loads the one it needs.
- `make` builds all 5 in Docker. Timing (nextpnr, speed 6), max / needed:
  output clock 192 / 128.9, 186 / 132.9, 175 / 161.1, 181 / 108, 198 / 148.5 MHz.
  Capture 137–161 MHz for 128.9 MHz (lowest in the 60 Hz modes). About 1570 LUT, 16 of 56 BRAM
  (60 Hz modes: 1950 LUT, 32 BRAM).
- `make sim`: short-frame simulation, mode 0. `make sim-60`: same for mode 3, with a PSRAM model
  (`tb/psram_model.v`: QPI commands, tACLK 5 ns, checks tCEM, tCPH, tPU, SCK ≤ 84 MHz).
  `make sim-full`: real 1792×1004 TT frames, all 5 modes. `make sim-gate`: `sim` and `sim-60` on the
  synthesized netlist (Yosys ECP5 cell models). All: 0 wrong pixels, no tearing, registers read back over SPI.
- `h_start` = clocks from the HSYNC edge to pixel 0 (572 from TT documents; calibrate on the real TT).

## 21. Firmware (`fw/`)

- RP2040, Pico SDK 2.1.1, C. The 5 bitstreams are linked in: one UF2 updates all. 992 KB of 2 MB.
- Start: Si5351 on, EDID → mode, FPGA load (slave SPI, 25 MHz), registers. TFP410 on when the output PLL is locked.
- 60 Hz modes: CLK2 from Si5351 PLL B (108 / 148.5 MHz), set before the FPGA load. Back to PLL A for modes 0–2.
- Each TT frame (FPGA IRQ): read the measurements, genlock step (section 7), Si5351 write.
- Learns, saves in flash: the pairing (ctrl[7]); the sync edge. If lines change length, it samples HSYNC/VSYNC on the other clock edge (ctrl[6]).
- Registers: header of `fpga/rtl/top.v`.
- USB serial and UART: `help`, `s` status, `w` watch, `eye`, `edid`, `mode`, `h`, `v`, `inv`, `pat`, `reg`, `save`, `boot`.
- Files: main.c, fpga.c (config, register SPI), si5351.c, genlock.c, edid.c (mode choice), modes.c (vreset), settings.c (last flash sector).
- `make` builds the UF2 in Docker; needs `make -C ../fpga`. `make test`: host tests.
- Not run on hardware yet.
