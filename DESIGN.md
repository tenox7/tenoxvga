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
              └──────────── RP2040 ───────────────┘      └─► VGA option (DNP)  │
                              │ USB (power, update, diag) ─────────────────────┘ EDID
 USB-C 5V ─► 3.3 V buck ─► 2.5 V LDO, 1.1 V buck;  LM2776 −5 V (termination only)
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

- Solder jumpers let you change termination without a new board.
- Put termination at the receiver pins. Route ECL± as a coupled pair.
- ESD on ECL lines must be **bidirectional** (signals are negative). Unidirectional diodes to GND will clamp the signal.
- Current from −5 V: about 12 mA per line, 25 mA total.

Receiver: TI SN65LVDS34 (dual) or SN65LVDS33 (quad).
- Common mode −4 … +5 V (ECL is −0.9 / −1.7 V).
- Threshold ±50 mV, hysteresis 50 mV.
- 3.3 V supply, LVTTL out, 400 Mbps (need 129 Mbps).
- Do not use the LVDT variant (built-in 110 Ω termination).
- Tie unused channel inputs to a defined state.

## 6. Sync and mono detect

- HSYNC, VSYNC: 10 kΩ pull-up to 3.3 V, 100 Ω series, SN74LVC2G17 (Schmitt, 5 V tolerant inputs).
- FPGA checks each sync pulse: width and period must fit a window. Bad pulses are ignored. Counters keep running ("flywheel") if a pulse is missing.
- v1 needed a one-shot to fix the −60 px front porch. v2 regenerates all output sync in the FPGA, so this is not needed.
- Pin 9: 100 Ω to GND, as v1.

## 7. Clock lock (genlock)

Goal: one clock that is exactly the TT pixel clock. Then output timing is an exact ratio of it.

1. Si5351A (25 MHz crystal) makes PIXCLK ≈ 128.86 MHz. CLK0 MultiSynth = 6 (integer), VCO ≈ 773 MHz (range 600–900). PLL-A feedback is fractional: fine trim.
2. FPGA counts PIXCLK per TT line. Target: exactly 1792.
3. FPGA measures phase of the TT HSYNC edge against its line counter.
4. RP2040 reads the error (SPI), runs a PI loop, writes Si5351 PLL-A numerator (I2C).
5. Start-up: FPGA measures line period with the 25 MHz reference. RP2040 sets the first frequency. Then the fine loop locks.
6. Lock = 1792 clocks per line and 1004 lines per frame, stable for N frames.

Sample point:
- ECP5 PLL makes the sample clock from PIXCLK with dynamic phase steps (≈ 1/8 VCO period, ≈ 0.2 ns; ≈ 40 steps per pixel).
- RP2040 scans all phase steps and counts errors per step → eye map → picks centre.
- 2 samples per pixel (DDR). Disagreement counter = quality meter.

Output clock: ECP5 PLL from PIXCLK with a fixed ratio. Output frame time = TT frame time, exactly. No drift, no dropped frames, no tearing.

## 8. Output modes

All modes: frame locked to the TT. Image 1:1, black border where needed.

| Mode | Ratio | Total | Pixel clock | H | Lag | Line buffer |
|---|---|---|---|---|---|---|
| 1280×960 @ 71.6 (TT timing) | 1 | 1792×1004 | 128.860 MHz | 71.91 kHz | ≈ 0 | 2 lines |
| 1280×1024 @ 71.6 | 19/16 | 2008×1064 | 153.021 MHz | 76.21 kHz | 0–0.75 ms | 56 lines |
| 1920×1080 @ 71.6 | 5/4 | 2008×1120 | 161.075 MHz | 80.22 kHz | 0–1.38 ms | 101 lines |

- Lag changes from top row to bottom row. Output lines are shorter than TT lines, so the output catches up during the frame.
- 1 frame = 13.96 ms. Worst lag = 1/10 frame.
- Line buffer worst case: 101 × 1280 bit = 16 KB. ECP5-25F has 126 KB block RAM (56 × 18 kbit).
- All clocks < 165 MHz (TFP410 limit).
- 4K monitors with integer scaling of 1080p also give 1:1 (2×).
- The monitor's own lag adds on top. Use game mode.
- Mode select: auto from EDID (native size, V range ≥ 72 Hz, H range). Button override. Saved in flash.

Fallback (option, not default): 60 Hz with a full frame buffer in QSPI PSRAM (e.g. APS6404L, 8 MB). Lag up to 1 frame. Only for monitors that reject 72 Hz.

## 9. FPGA (ECP5 LFE5U-25F-6TG144C)

Modules:

| Module | Function |
|---|---|
| ecl_capture | DDR sample at set phase, 2-sample vote, error count |
| tt_timing | H/V counters on PIXCLK, sync window check, flywheel |
| lock_meas | clocks per line, HSYNC edge phase, line period vs 25 MHz |
| line_buf | dual-port BRAM ring, 128 × 1280 bit |
| out_timing | per-mode totals, DE/HS/VS, frame offset to TT VSYNC |
| osd | text overlay (8×16 font), diagnostics and menu |
| tfp410_if | 12-bit DDR bus, IDCK, DE, HS, VS |
| vga_if | option: 1-bit → resistor DAC, sync (DNP) |
| spi_regs | registers for RP2040 |

- Config: slave SPI from RP2040. No separate FPGA flash.
- Toolchain: Yosys + nextpnr-ecp5 (open source).
- Pixel data is 1 bit, so the TFP410 bus gets the same bit on all lines (OSD may use grey).
- Package: TQFP-144, 0.5 mm pitch. 99 I/O. 12F and 25F share the pinout; pin 32 is GND on both.

Pin plan (all banks VCCIO = 3.3 V):

| Bank | Pins | Use |
|---|---|---|
| 6 | 24, 26, 27 | VID, HS_IN, VS_IN (near the input) |
| 6 | 37 (LLC_GPLL0T_IN) | PIXCLK_A from Si5351 CLK0 |
| 3 | 69 (LRC_GPLL0T_IN) | PIXCLK_B from Si5351 CLK2 |
| 0 | 128 (PCLKT0_0) | REFCLK from Si5351 CLK1 |
| 8 | 54, 47, 46, 48, 49 | Config slave SPI: CCLK, MOSI, MISO, SN, HOLDN |
| 8 | 57, 55, 56 | PROGRAMN, INITN, DONE (4.7k pull-ups) |
| 8 | 58, 59, 62 | CFG_2, CFG_1 = 330 Ω to GND; CFG_0 = 4.7k to 3.3 V → slave SPI |
| 8 | 39, 41, 40, 44, 45 | Register SPI (SCK, MOSI, MISO, CSN) + IRQ to RP2040 (after config) |
| 8 | 60, 61, 63, 64 | JTAG header (DNP). TDI/TMS/TDO 4.7k up, TCK 4.7k down |
| 2 | 88–95, 97–99, 102–106 | TFP410: D0–D11, IDCK (94), DE, HS, VS |
| 2 | 107 | FPGA LED |
| 1 | 110–114 | VGA option R, G, B, HS, VS |
| 1 | 115–120 | PSRAM option CLK, CS, D0–D3 |

Power filter (Lattice FPGA-TN-02038): VCC 3 × 10 µF + 100 nF per pin; VCCAUX 120 Ω bead + 10 µF + 100 nF per pin; VCCIO 10 µF + 100 nF per pin.

## 10. RP2040

- Holds FPGA bitstream + firmware in its QSPI flash (W25Q16 or larger).
- Configures ECP5 (slave SPI, PROGRAMN, INITN, DONE).
- Si5351 setup and lock loop (I2C).
- Reads EDID over DDC (through TPD12S016).
- USB device on the USB-C port: CDC serial for diagnostics, UF2 for firmware + bitstream update.
- Button: short = OSD diagnostics, long = next mode.
- LEDs: power, lock.

GPIO map:

| GPIO | Signal | GPIO | Signal |
|---|---|---|---|
| 0, 1 | UART TX, RX (debug header) | 16, 17 | Si5351 I2C SDA, SCL |
| 2–5 | FPGA config SPI0: SCK, MOSI, MISO, CSN | 18, 19 | DDC SDA, SCL |
| 6, 7, 8 | PROGRAMN, INITN, DONE | 20, 21, 22 | HDMI HPD, CT_HPD, LS_OE |
| 9 | TFP410 PD (low = off) | 23 | Button |
| 10–13 | Register SPI1: SCK, MOSI, MISO, CSN | 24, 25 | LED lock, LED status |
| 14 | FPGA IRQ | 26 (ADC0) | Sense 1.1 V |
| 15 | TFP410 MSEN | 27 | −5 V enable |
| | | 28, 29 (ADC2, ADC3) | Sense −5 V, sense VBUS |

## 11. Power

Input: USB-C, 5 V. 5.1 kΩ CC pull-downs. Data lines to RP2040.

| Rail | Source | Loads | Est. current |
|---|---|---|---|
| 3.3 V | buck from 5 V | ECP5 VCCIO, TFP410, RP2040, Si5351, LVDS34, LVC | 400 mA |
| 1.1 V | buck from 5 V, EN from 3.3 V | ECP5 core | 200 mA |
| 2.5 V | LDO from 3.3 V | ECP5 VCCAUX | 30 mA |
| −5 V | LM2776 inverter from 5 V | ECL termination only | 25 mA |
| 5 V HDMI | TPD12S016 load switch | HDMI pin 18 | 55 mA |

Estimate: ≈ 1.5 W. Any USB port or charger works.

- Sequence: the 1.1 V buck EN comes from 3.3 V, so VCCIO is up before VCC (Lattice rule).
- RP2040 ADC reads VBUS (10k/10k), −5 V (10k to 3.3 V / 20k to −5 V → 0.53 V at −5 V) and 1.1 V.
- RP2040 GP27 switches −5 V off (LM2776 EN, 100k pull-up = on by default).

## 12. HDMI output

- TFP410 (DVI 1.0, 25–165 MHz, 3.3 V). Pin-strapped, I2C not used. 12-bit DDR input mode.
- TPD12S016: ESD on TMDS, DDC level shift 3.3↔5 V, HPD, current-limited 5 V out.
- HDMI type A receptacle. DVI signalling over HDMI: PC monitors accept it.

## 13. Diagnostics (no scope)

Shown on OSD (button) and USB serial:
- H freq, V freq, measured pixel clock, lines per frame, clocks per line.
- Lock state, loop error, Si5351 trim value.
- Eye map (errors per phase step), eye width in ps.
- Vote-disagree count, bad-sync count per second.
- Selected mode, EDID summary.

Test pattern mode: FPGA makes its own 1280×960 pattern (checkerboard, 1-px lines) without a TT.

## 14. PCB

- 4 layers: SIG / GND / PWR / SIG. Solid GND under all fast signals.
- ECL±: coupled pair, short, termination at receiver.
- TMDS: 100 Ω diff pairs, length matched, short to connector.
- Size target ≈ 85 × 41 mm (v1). DE-15 male (right angle) one end; HDMI + USB-C other end. Update 3D-printed case.
- ECP5 TQFP-144, 0.5 mm pitch. Factory assembly (JLCPCB / PCBWay). 4 layers still recommended (GND plane, TMDS, 1.1 V).

## 15. BOM (first pick)

| Ref | Part | Note |
|---|---|---|
| FPGA | Lattice LFE5U-25F-6TG144C | TQFP-144, open toolchain |
| MCU | Raspberry Pi RP2040 + W25Q16JV + 12 MHz XTAL | |
| CLK | Skyworks/SiLabs Si5351A-B-GT + 25 MHz XTAL | |
| RX | TI SN65LVDS34 | wide CM receiver |
| SYNC | TI SN74LVC2G17 | Schmitt |
| TX | TI TFP410PAP | DVI 165 MHz |
| HDMI ESD | TI TPD12S016 | |
| NEG | TI LM2776 | −5 V, 200 mA |
| PWR | 2 × buck (e.g. TLV62569), 2.5 V LDO | |
| J1 | DE-15 male, right angle (as v1) | |
| J2 | HDMI type A | |
| J3 | USB-C receptacle (USB 2.0) | |
| Option | APS6404L QSPI PSRAM, VGA DE-15 | DNP |

## 16. Risks and open items

| # | Risk | Plan |
|---|---|---|
| 1 | TT ECL driver unknown (internal pull-downs?) | Jumper termination; eye map shows result |
| 2 | Exact TT pixel clock unknown (±0.1 %) | Measured at run time |
| 3 | Si5351 trim during run may glitch | Prototype. Plan B: VCXO + PWM DAC. Plan C: 4× oversampling, all digital |
| 4 | Monitor rejects 72 Hz | EDID check; PSRAM 60 Hz fallback |
| 5 | ECP5 phase-step size, PLL limits | Check Lattice TN-02200 |
| 6 | TFP410 rated 0–70 °C | OK for desk use |

## 17. Bring-up (no scope)

1. Power rails, USB enumerates, RP2040 runs.
2. RP2040 loads FPGA. FPGA test pattern on HDMI (no TT).
3. Connect TT. Read H/V freq on USB serial.
4. Lock loop: check 1792 clocks per line, stable.
5. Phase scan: read eye map. Pick centre.
6. Picture. Check disagree counter = 0 for minutes.
7. Try termination options. Keep the widest eye.
8. Test each output mode on 2–3 monitors.

## 18. Next steps

1. ~~KiCad project, 5 sheets~~ done: `kicad/` (see section 19).
2. Review the schematic. Check every part against its datasheet (pinout, limits).
3. Add LCSC part numbers for JLCPCB assembly.
4. FPGA HDL skeleton + test pattern.
5. Layout, order prototype.

## 19. KiCad project (`kicad/`)

- KiCad 10. Open `kicad/tenoxvga2.kicad_pro`.
- Sheets: Power, TT input, FPGA, Clock + MCU, HDMI. Nets connect by label name; global labels go across sheets.
- Custom symbols in `tenoxvga2.kicad_sym`: LFE5U-25F-6TG144C (5 units, from the Lattice pinout CSV), SN65LVDS34D, TPD12S016PW.
- Made by `gen/build.py` from the netlist in `gen/design.py`. Regenerate: `python3 gen/build.py . gen/ecp5u25.csv`. This overwrites the .kicad_sch files, so hand edits are lost. Use the generator until the netlist is stable, then edit in KiCad only.
- Parts are auto-placed (rows). Move them by hand for a clean drawing.
- Checked: ERC has 0 errors. The KiCad netlist matches `gen/design.py` on all 769 pins (193 parts).
- Ref numbers: sheet number × 100 (R1xx power, R2xx input, R3xx FPGA, R4xx clock/MCU, R5xx HDMI).
