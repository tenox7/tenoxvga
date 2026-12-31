#include "modes.h"
#include <math.h>

const outmode_t MODES[N_MODES] = {
    {"1280x960",  1280, 960,  1792, 1004, 1,  1, 0,   0},
    {"1280x1024", 1280, 1024, 2008, 1064, 19, 16, 0,  32},
    {"1920x1080", 1920, 1080, 2008, 1120, 5,  4, 320, 60},
};

// All in TT clocks. L = output line length, k = output clock period / TT clock period.
// D = output lines from TT frame start to picture row 0, with 3000 TT clocks of margin
// for the capture and output pipelines (checked in fpga/tb: make sim-full).
int mode_vreset(int mode, int h_start, int v_start)
{
    const outmode_t *m = &MODES[mode];
    double k = (double)m->den / m->num;
    double L = m->h_total * k;
    double n = 1792.0 * v_start + h_start + 959.0 * (1792.0 - L) + 1279.0 * (1.0 - k)
             - m->x0 * k + 3000.0;
    int d = (int)ceil(n / L);
    int v = (m->y0 - d) % m->v_total;
    return v < 0 ? v + m->v_total : v;
}

double mode_pclk(int mode)  { return TT_F_NOM * MODES[mode].num / MODES[mode].den; }
double mode_hfreq(int mode) { return mode_pclk(mode) / MODES[mode].h_total; }
