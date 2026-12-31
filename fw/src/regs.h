// FPGA register map (fpga/rtl/top.v header). Access: fpga_rd / fpga_wr.
#pragma once

#define R_ID         0x00   // "TVA2" = 0x54564132
#define R_STATUS     0x01   // bits below
#define R_LINE_CLKS  0x02   // TT clocks per line (1792)
#define R_LINES      0x03   // TT lines per frame (1004)
#define R_FRAME_CLKS 0x04   // TT clocks per frame (1792 * 1004 = 1799168 when locked)
#define R_HPERIOD    0x05   // REFCLK clocks per 64 TT lines
#define R_DISAGREE   0x06   // q0 != q1 per frame
#define R_BOX_X      0x07   // lit pixels: [26:16] xmax, [10:0] xmin
#define R_BOX_Y      0x08
#define R_FRAMES     0x09   // TT frame counter
#define R_EARLY      0x0A   // phase detector, per frame
#define R_LATE       0x0B
#define R_BADLINES   0x0C   // lines whose length changed (HSYNC sampled on its edge)
#define R_CTRL       0x10
#define R_H_START    0x11
#define R_V_START    0x12
#define R_VRESET     0x13
#define R_PHASE      0x14   // W: one capture-phase step, [0] 1 = advance, 0 = delay
#define R_MODE       0x15   // output mode of the loaded bitstream
#define R_FB         0x16   // 60 Hz frame buffer: [0] 60 Hz mode [1] PSRAM ready [2] buffer, [15:8] late rows

#define ST_CAP_LOCK  (1u << 0)
#define ST_OUT_LOCK  (1u << 1)
#define ST_TT        (1u << 2)
#define ST_ALIGNED   (1u << 3)
#define ST_FRAME_OK  (1u << 4)
#define ST_PSRAM     (1u << 5)   // 60 Hz modes: PSRAM ready

#define CTRL_PATTERN (1u << 0)   // force test pattern
#define CTRL_INVERT  (1u << 1)   // invert video
#define CTRL_SEL_Q1  (1u << 2)   // use sample q1 for the picture
#define CTRL_HS_HIGH (1u << 3)   // HSYNC active high
#define CTRL_VS_HIGH (1u << 4)   // VSYNC active high
#define CTRL_IRQ     (1u << 5)   // IRQ pin toggles once per TT frame
#define CTRL_SYNC_FALL (1u << 6) // sample HSYNC/VSYNC on the falling clock edge
#define CTRL_PD_B    (1u << 7)   // phase detector pairing B

#define FPGA_ID      0x54564132u
