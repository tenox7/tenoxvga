// Host tests for the pure firmware logic: make test
//
// 1. vreset formula = the FPGA defaults (proven in fpga/tb: make sim-full).
// 2. EDID parse and mode choice.
// 3. Genlock against a bit-level model:
//    - TT: pixel clock 128.86 MHz + 45 ppm, slow drift; random picture (fine detail),
//      edge jitter; blank screen for a while.
//    - Si5351: 3.97 Hz steps (sigma-delta like the driver), crystal -15 ppm.
//    - FPGA: IDDR samples q0 (rising) and q1 (falling); the real pairing ("truth") is A or
//      B; phase detector counts as ecl_capture.v with ctrl[7]; clocks per frame.
//    - 2 frames latency from measurement to the new frequency.
//    Pass: finds the pairing, locks, and then the data sample q0 stays >= 0.3 pixel
//    from the edges (0.5 = middle of the eye), for both real and both start pairings.
#include "edid.h"
#include "genlock.h"
#include "modes.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int fails;
#define CHECK(c, ...) do { if (!(c)) { printf("FAIL: " __VA_ARGS__); printf("\n"); fails++; } } while (0)

// ------------------------------------------------------------------ 1. vreset
static void test_vreset(void)
{
    // fpga/rtl/top.v defaults: OV_TOTAL - (V_START + 2), 1064 - 70, 1120 - 98
    CHECK(mode_vreset(0, 572, 40) == 962, "vreset mode 0 = %d", mode_vreset(0, 572, 40));
    CHECK(mode_vreset(1, 572, 40) == 994, "vreset mode 1 = %d", mode_vreset(1, 572, 40));
    CHECK(mode_vreset(2, 572, 40) == 1022, "vreset mode 2 = %d", mode_vreset(2, 572, 40));
    printf("vreset: %d %d %d\n", mode_vreset(0, 572, 40), mode_vreset(1, 572, 40), mode_vreset(2, 572, 40));
}

// ------------------------------------------------------------------ 2. EDID
static void edid_make(uint8_t b[128], int w, int h, int vmin, int vmax, int hmin, int hmax, int pclk10, const char *name)
{
    memset(b, 0, 128);
    static const uint8_t hdr[8] = {0, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0};
    memcpy(b, hdr, 8);
    b[18] = 1; b[19] = 4;
    uint8_t *d = b + 54;                                  // detailed timing
    d[0] = 0x02; d[1] = 0x3A;
    d[2] = w & 0xFF; d[4] = (w >> 8) << 4;
    d[5] = h & 0xFF; d[7] = (h >> 8) << 4;
    d = b + 72;                                           // name
    d[3] = 0xFC;
    int n = (int)strlen(name);
    for (int i = 0; i < 13; i++) d[5 + i] = i < n ? name[i] : (i == n ? 0x0A : ' ');
    if (vmax) {
        d = b + 90;                                       // range limits
        d[3] = 0xFD; d[5] = vmin; d[6] = vmax; d[7] = hmin; d[8] = hmax; d[9] = pclk10;
    }
    uint8_t s = 0;
    for (int i = 0; i < 127; i++) s += b[i];
    b[127] = (uint8_t)-s;
}

static void test_edid(void)
{
    uint8_t b[128];
    edid_t e;
    const char *why;
    edid_make(b, 1920, 1080, 48, 75, 30, 83, 17, "DELL P2419H");
    CHECK(edid_parse(b, &e) && e.native_w == 1920 && e.native_h == 1080 && !strcmp(e.name, "DELL P2419H"), "edid parse");
    CHECK(edid_choose(&e, &why) == 2, "1080p 48-75 Hz -> mode 2");
    edid_make(b, 1280, 1024, 56, 76, 30, 81, 14, "LCD 17");   // typical: 140 MHz max
    edid_parse(b, &e);
    CHECK(edid_choose(&e, &why) == 1, "1280x1024 -> mode 1");
    edid_make(b, 1920, 1080, 50, 75, 30, 80, 17, "80 kHz max");   // 80.22 kHz needed for mode 2
    edid_parse(b, &e);
    CHECK(edid_choose(&e, &why) == 1, "1080p, H max 80 kHz -> mode 1 (%s)", why);
    edid_make(b, 3840, 2160, 24, 75, 30, 140, 60, "4K");
    edid_parse(b, &e);
    CHECK(edid_choose(&e, &why) == 2, "4K -> mode 2");
    edid_make(b, 1920, 1080, 56, 61, 30, 83, 17, "60 Hz only");
    edid_parse(b, &e);
    edid_choose(&e, &why);
    CHECK(!edid_fits(&e, 0) && !edid_fits(&e, 1) && !edid_fits(&e, 2), "60 Hz monitor: no 71.6 Hz mode fits");
    CHECK(edid_choose(&e, &why) == 4, "1080p, 56-61 Hz -> mode 4 (60 Hz)");
    edid_make(b, 1280, 1024, 56, 61, 30, 81, 14, "SXGA 60 only");
    edid_parse(b, &e);
    CHECK(edid_choose(&e, &why) == 3, "1280x1024, 56-61 Hz -> mode 3 (60 Hz)");
    edid_make(b, 1280, 1024, 50, 85, 31, 81, 14, "LCD1990SXi");  // NEC: H 31.5-81.1, V 50-85
    edid_parse(b, &e);
    CHECK(edid_choose(&e, &why) == 1, "NEC LCD1990SXi -> mode 1 (71.6 Hz)");
    CHECK(fabs(mode_vfreq(3) - 60.02) < 0.01 && fabs(mode_vfreq(4) - 60.0) < 0.01, "60 Hz modes: %.3f %.3f Hz",
          mode_vfreq(3), mode_vfreq(4));
    CHECK(fabs(mode_vfreq(1) - 71.62) < 0.01, "mode 1: %.3f Hz", mode_vfreq(1));
    b[10] ^= 1;
    CHECK(!edid_parse(b, &e), "bad checksum rejected");
    printf("edid: %s\n", fails ? "errors" : "OK");
}

// ------------------------------------------------------------------ 3. genlock model
static double rnd(void) { return rand() / (RAND_MAX + 1.0); }
static double gauss(void) { return rnd() + rnd() + rnd() + rnd() - 2.0; }   // sigma 0.577

#define L 6000                       // pixels simulated per frame (a sample of the picture)
static uint8_t d[L + 4];
static double jit[L + 4];

// data value at time t (pixel units, pixel n starts at n + jit[n])
static int data_at(double t)
{
    int n = (int)floor(t);
    if (n < 1) n = 1;
    if (n > L + 1) n = L + 1;
    if (t < n + jit[n]) n--;
    else if (t >= n + 1 + jit[n + 1]) n++;
    return d[n];
}

typedef struct { int frames_to_lock, min_dist_x100, pair_sw, pd_b_end; } result_t;

static result_t run(int truth_b, int start_b, int start_sign, int verbose)
{
    const double N0 = 1792.0 * 1004.0, STEP = 25e6 / 1048575.0 / 6.0;
    const double sigma = (getenv("JIT") ? atof(getenv("JIT")) : 0.03) / 0.577;   // edge jitter, pixel rms
    genlock_t g;
    gl_init(&g, TT_F_NOM);
    g.pd_b = start_b;
    if (getenv("KP")) g.kp = atof(getenv("KP"));        // tuning: KP=.. KI=.. KF=.. make test
    if (getenv("KI")) g.ki = atof(getenv("KI"));
    if (getenv("KF")) g.kf = atof(getenv("KF"));
    g.pd_sign = start_sign;
    double theta = 0.37;                          // q0 sample position in the pixel (0..1)
    double resid = 0, f_q = TT_F_NOM, f_pipe[3] = {TT_F_NOM, TT_F_NOM, TT_F_NOM};
    result_t r = {-1, 100, 0, 0};
    int relock = -1;
    int lock_at = -1;
    for (int fr = 0; fr < 9000; fr++) {
        double drift = getenv("DRIFT") ? atof(getenv("DRIFT")) : 0.3e-6;   // TT clock drift amplitude
        double f_tt = TT_F_NOM * (1 + 45e-6) * (1 + drift * sin(fr / 900.0));
        double f_act = f_pipe[0] * (1 - 15e-6);   // crystal error
        // phase drift over the frame: capture faster than TT -> samples move earlier
        double th_old = theta;
        theta -= (f_act - f_tt) / f_tt * N0;
        double fpart = theta - floor(theta);
        // picture: random (fine detail), blank between frames 5000 and 5600
        int blank = fr >= 5000 && fr < 5600;
        for (int i = 0; i < L + 4; i++) { d[i] = blank ? 0 : (rnd() < 0.5); jit[i] = sigma * gauss(); }
        uint32_t early = 0, late = 0;
        int p0 = 0, p1 = 0, q0 = 0, q1 = 0;
        for (int k = 1; k < L; k++) {
            double c = k + fpart;
            q0 = data_at(c);
            q1 = data_at(truth_b ? c - 0.5 : c + 0.5);
            if (k > 1) {
                int e1 = g.pd_b ? q1 : p1;
                if (p0 != q0) { if (e1 == p0) early++; else late++; }
            }
            p0 = q0; p1 = q1;
        }
        // clocks per frame: one more each time the HSYNC edge (0.3 pixel after the data
        // edge) passes a capture clock edge
        uint32_t fc = (uint32_t)(N0 - (floor(theta - 0.3) - floor(th_old - 0.3)));
        gl_meas_t m = {true, true, 1792, 1004, fc, early, late};
        double req = gl_step(&g, &m);
        // Si5351 quantizer (as si5351_set)
        double x = req + resid;
        f_q = round(x / STEP) * STEP;
        resid = x - f_q;
        f_pipe[0] = f_pipe[1]; f_pipe[1] = f_pipe[2]; f_pipe[2] = f_q;
        // q0 distance from the nearest edge: after lock, not while blank or re-locking
        double dist = fpart < 0.5 ? fpart : 1 - fpart;
        if (g.locked && lock_at < 0) lock_at = fr;
        if (fr >= 5600 && relock < 0 && g.lock_run > 0) relock = fr - 5600;
        int judged = lock_at >= 0 && fr > lock_at + 50 && g.locked && g.st == GL_TRACK && !blank;
        if (judged && dist * 100 < r.min_dist_x100) r.min_dist_x100 = (int)(dist * 100);
        if (judged && dist < 0.25 && getenv("DBG"))
            printf("  low: fr %d dist %.2f p %+.2f T %u lock_run %u since_cross %u f %+.1f Hz\n", fr, dist,
                   g.p, early + late, g.lock_run, g.since_cross, g.f_set - f_tt / (1 - 15e-6));
        if (verbose && fr % 300 == 0)
            printf("  fr %4d %-13s lock %d pd_b %d p %+.2f T %5u q0 %.2f f %+.1f Hz\n",
                   fr, gl_state_name(&g), g.locked, g.pd_b, g.p, early + late, fpart,
                   g.f_set - f_tt / (1 - 15e-6));
    }
    r.frames_to_lock = lock_at;
    r.pair_sw = g.pair_switches;
    r.pd_b_end = g.pd_b;
    if (verbose) printf("  re-lock after blank: %d frames\n", relock);
    return r;
}

static void test_genlock(int verbose)
{
    for (int truth = 0; truth < 2; truth++)
        for (int sb = 0; sb < 2; sb++)
            {
                srand(1 + truth * 2 + sb);
                result_t r = run(truth, sb, 1, verbose);
                printf("genlock: truth %c, start pairing %c: lock at frame %d, pairing switches %d, "
                       "end pairing %c, q0 min distance from edge %.2f pixel\n",
                       truth ? 'B' : 'A', sb ? 'B' : 'A', r.frames_to_lock, r.pair_sw,
                       r.pd_b_end ? 'B' : 'A', r.min_dist_x100 / 100.0);
                CHECK(r.frames_to_lock >= 0 && r.frames_to_lock < 600, "lock within 600 frames");
                CHECK(r.pd_b_end == truth, "pairing found");
                CHECK(r.min_dist_x100 >= 30, "data sample in the eye (%.2f)", r.min_dist_x100 / 100.0);
            }
}

int main(int argc, char **argv)
{
    (void)argv;
    test_vreset();
    test_edid();
    test_genlock(argc > 1);
    printf("RESULT: %s (%d failures)\n", fails ? "FAIL" : "PASS", fails);
    return fails != 0;
}
