# TenoxVGA v2 — Review package

Schematic, FPGA and firmware are ready for review. There is no PCB layout yet.

## What to review

| File | What |
|---|---|
| `kicad/tenoxvga2.pdf` | Schematic, 6 pages. One dashed box per circuit |
| `kicad/bom.csv` | BOM, JLCPCB format, LCSC part numbers |
| `DESIGN.md` | Why the design is like this |
| `fpga/` | Verilog (optional) |
| `fw/` | RP2040 firmware, C (optional) |

## Status

| Item | Check | Result |
|---|---|---|
| Schematic | KiCad ERC (`gen/check.py`) | 0 errors, 0 warnings |
| Netlist | KiCad netlist = `gen/design.py` | 800 pins, 0 differences |
| Footprints | every symbol pin is a pad (`gen/check.py`) | 208 parts, 0 problems |
| Datasheets | 3 audits, then an independent review (below) | fixed, or open below |
| FPGA pins | nextpnr with `tenoxvga2.lpf` | all pins legal, clocks on PLL pins |
| FPGA timing | nextpnr, speed grade 6 | met in all 5 modes, margin ≥ 6 % |
| Function | simulation, real TT frame, all 5 modes; PSRAM model | 0 wrong pixels, no tearing, 0 PSRAM timing errors |
| Synthesis | simulation of the synthesized netlist (`make sim-gate`), modes 0 and 3 | 0 wrong pixels |
| BOM | LCSC numbers | all fitted parts, except the FPGA |
| Firmware | Pico SDK build | 0 warnings, 992 KB |
| Genlock | host model (`fw/make test`): jitter, drift, blank screen, both pairings | locks in < 4 s, q0 ≥ 0.31 pixel from the edges |

## Changes after the datasheet audits

| Finding | Fix |
|---|---|
| TFP410 12-bit DDR at 161 MHz: 0.88 ns valid, needs 0.9 / 1.0 ns | 24-bit single-edge, DATA[n+12] tied to DATA[n]. Margin 2.4 ns |
| ECP5 LVCMOS33 output limit 150 MHz, modes 1 and 2 above it | Bank 2 at 1.8 V, SSTL18 (400 MHz). TFP410 low-swing, VREF 0.86 V |
| IDCK single-ended | Differential pair (SSTL18D), 22 Ω series |
| ESD9B on ECL lines: 15 pF | TPD1E01B04 (0.18 pF). ESD9B stays on sync lines |
| HS_IN and VS_IN on one pin pair (26 / 27) | VS_IN moved to pin 28 |
| Mode 1 PLL: PFD below 10 MHz | New divider plan, PFD 16.1 MHz |
| TLV62569: C_FF 22 pF, too much bulk on 3.3 V | 6.8 pF; bulk ≤ 47 µF per rail |
| SN65LVDS34 unused channel at +3.3 V differential | 2A, 2B to GND |
| 300 Ω termination: up to 56 mW, 0402 is rated 62.5 mW | 0603 |
| TPD12S016 VCC5V after the fuse | From VBUS, so HDMI 5 V ≥ 4.8 V |
| TFP410 PD pull-up: on before firmware | Pull-down |
| Si5351 33 Ω series | 10 Ω |
| PVDD, RP2040 decoupling | +2 × 10 nF, +2 × 100 nF |
| LM2776, TLV75525 (SOT-23-5) not at LCSC | TPS60400, ME6211C25 |

## Independent review (2027-01-01)

6 reviewers, one per sheet (FPGA split in 2). Input: only the KiCad netlist, the manufacturer datasheets and the Lattice pinout file, not DESIGN.md conclusions.

| Severity | Finding | Fix |
|---|---|---|
| KILLER | J201 footprint rows 1.90 mm apart; Connfly drawing: 2.54 mm. Connector does not fit | KiCad footprint `P2.29x2.54mm_EdgePinOffset8.35mm`, checked against the drawing |
| MUST | PSRAM CE# pull-up 10k vs ECP5 config pull-down (30–150 µA): CE# only 1.8–3.0 V at power-up | 1k |
| SHOULD | Polyfuse 0.5 A holds 0.39 A at 50 °C; load up to 0.48 A | 0.75 A (1206L075/16NR) |
| SHOULD | VBUS: no TVS, TPD12S016 VCC5V abs max 6 V | SMF5V0A on VBUS |
| SHOULD | +5V bulk 32 µF (USB inrush) | Buck inputs 4.7 µF (TLV62569 minimum): 16 µF |
| SHOULD | SENSE_NEG5 to −1.67 V at power-up (RP2040 min −0.5 V) | BAT54WS clamp |
| SHOULD | VCCIO2 (1.8 V, 17 fast outputs) 2 µF | + 10 µF |
| SHOULD | TFP410 DVDD no bulk (TI: 22 µF) | + 10 µF |
| SHOULD | PSRAM lines: no series R | 22 Ω on PS_CLK |
| SHOULD | PSRAM data lines float in modes 0–2 | PULLMODE=DOWN |
| SHOULD | DDC low level: TPD12S016 needs ≤ 133 Ω driver | RP2040 GPIO18/19 12 mA drive |
| NOTE | 3.3 V worst case 3.44 V (LVCMOS33 max 3.465 V) | R104 102k: 3.26 V |
| NOTE | TT pins 6, 7, 8 are GND (RGB return) | Tied to GND |
| NOTE | Firmware: Si5351 start-up not awaited; LS_OE / CT_HPD order | Wait for SYS_INIT, retry; LS_OE first |

Open (not board blockers):

| # | Item | Plan |
|---|---|---|
| 1 | PSRAM read capture: estimated 9–11 ns of a 10 ns budget (fabric FFs, not I/O registers) | FPGA change (I/O registers), over USB. Modes 3, 4 only |
| 2 | J501 Molex 208658-1001 pad 1 not checked (molex.com did not load) | Check the drawing before layout |
| 3 | Si5351 MSOP-10 KiCad pads 0.35 mm, datasheet max 0.30 mm | Check in the JLC DFM report |
| 4 | J201 4-40 hex posts hit the TT socket posts | Decided: remove the 2 posts, 2 thumb screws into the TT posts. Board plugs straight into the TT, VGA-plug size (DESIGN.md §14) |
| 5 | Layout: bank 2 SSO (1 VCCIO pin), Si5351 clock edges (short 50 Ω traces), TFP410 thermal pad, TMDS 100 Ω | Layout rules |
| 6 | Si5351 crystal not on the Skyworks qualified list (meets Table 8) | Accept, or NX3225GA-25.000M-STD-CRG-2 |

## Decisions (made 2026-12-30)

| # | Question | Decision |
|---|---|---|
| 1 | FPGA not at LCSC | Keep LFE5U-25F-6TG144C. JLC global sourcing from Mouser (216 in stock, $18). Fallback: LFE5U-25F-7BG256I (LCSC 711), new pin plan |
| 2 | TPS60400 has no enable: −5 V always on | Accept. 25 mA. RP2040 GPIO27 is spare |
| 3 | Bank 2 at 1.8 V for the TFP410 bus | Keep. 3.3 V is over the ECP5 spec in mode 2 |
| 4 | IDCK pair (pins 99 / 97) crosses D5 | Decide at layout. If needed: swap P / N on the board, invert the clock in the FPGA |
| 5 | DE-15 male footprint vs Connfly DS1038-15MBNSIA74-0CC | Fixed 2027-01-01 (was wrong) |
| 6 | VBUS sees more than 10 µF (USB limit) | Reduced to 16 µF. Accept. USB-C chargers and PC ports start it |
| 7 | HDMI pin 14 (utility) open | Keep open. DVI sources leave it open |
| 8 | Low stock: SN65LVDS34DR (47), TFP410PAP (519) | Enough for 5 prototypes. Order soon |
| 9 | TPD1E01B04DPYT (Leiditech clone at LCSC, still fits), 1206L075/16NR: maker | Check the maker in the JLC BOM tool at order time |
| 10 | Monitors that reject 71.6 Hz | Support them. PSRAM fitted (APS6404L, C5333729). 60 Hz modes 3, 4 with a frame buffer, lag up to 16 ms. Modes 0–2 keep about 0 lag and stay the default |

## Risks

| # | Risk | Plan |
|---|---|---|
| 1 | TT ECL driver: DP8516, no pull-downs in the TT | Termination required: keep JP201/JP202 bridged; eye map |
| 2 | Si5351 trim during run may glitch | Prototype. Plan B: VCXO |
| 3 | Monitor rejects 71.6 Hz but its EDID says yes | Button: long press to mode 3 or 4 (60 Hz) |
| 4 | IDDRX1F: which negative edge pairs with Q0 is not documented | Firmware finds the pairing and saves it |
| 5 | FPGA stock at Mouser runs out (40-week lead time) | Order it with the first boards. Fallback: BGA-256 |
| 6 | Monitors with a 60 Hz or 80 kHz limit | Mode 1 is inside the 1280×1024 @ 75 Hz limits (132.9 MHz, 75.6 kHz). Others: 60 Hz modes 3, 4 |

## Firmware rules (RP2040)

`fw/` follows these rules:

- FPGA config (slave SPI): SN is a plain GPIO, low for the whole bitstream. CCLK ≤ 60 MHz.
- INITN and DONE are open-drain: read them, or drive them low. Never drive them high.
- Pull-downs on FPGA_IRQ and REG_MISO: bank 8 pins float during config.
- Si5351: register 183 = 0x92 (8 pF crystal load). Drive 8 mA.
- Si5351: CLK0 and CLK2 from PLL A, MultiSynth 6, same frequency. CLK1 = crystal pass-through (25 MHz REFCLK).
- Si5351, 60 Hz modes (3, 4): CLK2 from PLL B, 864 / 891 MHz, MultiSynth 8 / 6 = 108 / 148.5 MHz. Set it before the FPGA load. Reset only PLL B: PLL A is the TT clock.
- Genlock trims the Si5351, not the PLL phase. Phase scan (`eye`, diagnostic): PHASEDIR = 0 (delay). 40 steps = 1 pixel; wrap around.
- TFP410: keep PD low until the FPGA is configured and the output PLL is locked.
- Turn off the RP2040 pull-downs on GPIO15, GPIO18, GPIO19.
- TPD12S016: never LS_OE high while CT_HPD is low (set LS_OE low first). DDC pins GPIO18/19: 12 mA drive.
- Si5351: wait for register 0 bit 7 (SYS_INIT) = 0 before the first write; retry the init.
- vreset (register 0x13): recompute when v_start or h_start changes. All values in TT clocks:

  ```
  L  = output line length = H_TOTAL / r      (r = 1, 33/32, 5/4)
  k  = 1 / r
  D  = ceil((1792*v_start + h_start + 959*(1792 - L) + 1279*(1 - k) - X0*k + 3000) / L)
  vreset = (Y0 - D) mod V_TOTAL
  ```

  This gives the defaults: 962 (mode 0), 994 (mode 1), 1022 (mode 2) for v_start 40, h_start 572.
  Modes 3, 4 do not use vreset (free-running output).
- Register 0x16 (60 Hz modes): bit 1 = PSRAM ready, bits 15:8 = late rows. Late rows > 0: PSRAM too slow, report it.

## Reviewer checklist

- [ ] ECL termination values and the −5 V rail
- [ ] ESD parts on ECL and sync lines
- [ ] FPGA power, config straps, bank voltages (bank 2 = 1.8 V)
- [ ] TFP410 straps: BSEL, DSEL, EDGE, ISEL, DKEN, VREF divider
- [ ] TPD12S016 and HDMI connector pins
- [ ] RP2040 minimum circuit: crystal, flash, USB
- [ ] BOM parts and footprints

## Run the checks again

```
cd kicad && python3 gen/build.py . gen/ecp5u25.csv && python3 gen/check.py && python3 gen/export.py
cd fpga && docker build -t tenoxvga-fpga docker && make && make sim && make sim-60 && make sim-gate && make sim-full
cd fw && docker build -t tenoxvga-fw docker && make test && make
```

After `gen/build.py`, run `kicad-cli sch upgrade --force` on each `.kicad_sch` to get the KiCad 10 file format.
