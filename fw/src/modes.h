// Output modes (one FPGA bitstream each) and the vreset formula (REVIEW.md).
#pragma once
#include <stdint.h>

#define TT_H_TOTAL 1792
#define TT_V_TOTAL 1004
#define TT_FRAME_CLKS (TT_H_TOTAL * TT_V_TOTAL)
#define TT_F_NOM   128.86e6        // TT-HIGH pixel clock (Hz), nominal
#define H_START_DEF 572
#define V_START_DEF 40

typedef struct {
    const char *name;
    int h_act, v_act, h_total, v_total;
    int num, den;                  // output clock = TT clock * num / den (frame-locked modes)
    int x0, y0;                    // picture position in the output frame
    double pclk;                   // 60 Hz modes: fixed output clock (Hz), PSRAM frame buffer; else 0
} outmode_t;

#define N_MODES 5
#define MODE_IS_60(m) (MODES[m].pclk > 0)
extern const outmode_t MODES[N_MODES];

// output line number at TT frame start; sets the lag (smallest safe value)
int mode_vreset(int mode, int h_start, int v_start);
double mode_hfreq(int mode);       // Hz, at the nominal TT clock
double mode_pclk(int mode);        // Hz
double mode_vfreq(int mode);       // Hz (71.6 or 60)
