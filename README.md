# TenoxVGA v2

Atari TT TT-HIGH video (1280×960, ECL) to HDMI. Frame-locked to the TT, pixel perfect.

Status: schematic, FPGA and firmware ready for review, no PCB layout yet. Start with [REVIEW.md](REVIEW.md).

| Part | Where |
|---|---|
| Design notes | [DESIGN.md](DESIGN.md) |
| Schematic (KiCad 10) | `kicad/tenoxvga2.kicad_pro`, PDF: `kicad/tenoxvga2.pdf` |
| BOM (JLCPCB) | `kicad/bom.csv` |
| FPGA (ECP5, Verilog) | `fpga/` |
| Firmware (RP2040, C) | `fw/` |

## Output modes

| Mode | Output | Lag, top row → bottom row |
|---|---|---|
| 0 | 1280×960 @ 71.6 Hz | 23 µs |
| 1 | 1280×1024 @ 71.6 Hz | 0.78 ms → 0.03 ms |
| 2 | 1920×1080 @ 71.6 Hz | 1.41 ms → 0.03 ms |

## Build

The schematic is generated from `kicad/gen/design.py`. Do not edit the `.kicad_sch` files.

```
cd kicad && python3 gen/build.py . gen/ecp5u25.csv && python3 gen/check.py && python3 gen/export.py
cd fpga && docker build -t tenoxvga-fpga docker && make && make sim
cd fw && docker build -t tenoxvga-fw docker && make
```

## License

Apache 2.0, as TenoxVGA v1.
