// Genlock: makes the Si5351 pixel clock follow the TT pixel clock, with the FPGA data
// sample in the middle of the eye. Pure logic (no hardware): one call per TT frame.
//
// 1. FREQ: frequency from the clocks per frame (averages of 4, 16, 64 frames).
// 2. SWEEP: pairing check. The Lattice documents do not say if IDDR output Q1 comes
//    after or before Q0. With the right pairing (FPGA ctrl[7]) the phase detector swings
//    to both +1 and -1 while the phase moves; with the wrong one it never does. So run
//    8 Hz fast for about 0.5 s (the phase sweeps 5 pixels) and keep the pairing that swings.
// 3. TRACK: PI loop on the phase detector p = (late - early) / (late + early).
//    p = 0 when the edge sample sits on the data edges, so the data sample q0 sits in
//    the middle of the eye. Sign: a higher clock moves the samples earlier (physics).
//    No picture detail (few transitions): hold the frequency.
#pragma once
#include <stdbool.h>
#include <stdint.h>

typedef struct {
    bool present, cap_lock;
    uint32_t line_clks, lines, frame_clks, early, late;
} gl_meas_t;

typedef enum { GL_NOSIG, GL_FREQ, GL_SWEEP, GL_TRACK } gl_state_t;

typedef struct {
    // settings
    double f_nom;          // Hz, start value
    double kp, ki;         // Hz per unit of p; Hz per frame per unit of p
    double kf;             // fraction of the clock-slip frequency, per frame
    uint32_t t_min;        // transitions per frame needed for the phase detector
    // outputs
    double f_set;          // Hz, request for the Si5351
    int pd_sign;           // +1 / -1
    bool pd_b;             // FPGA ctrl[7]
    bool locked;
    gl_state_t st;
    double p;              // last phase detector value
    uint32_t t_last;       // last transition count
    int pair_switches;
    bool pair_checked;     // the sweep found a pairing that swings
    // internal
    double f_int, f_fll;
    uint64_t sum;
    uint32_t k, ktarget, skip, track_frames, since_cross, since_slip, lock_run, detail_run, blank_run, detail_frames;
    uint32_t sw_frames, sw_valid, sw_pos, sw_neg, sw_tried, sw_score[2];
    double p_prev;
} genlock_t;

void gl_init(genlock_t *g, double f_nom);
double gl_step(genlock_t *g, const gl_meas_t *m);   // returns the new f_set
const char *gl_state_name(const genlock_t *g);
