#include "genlock.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>

#define N0 (1792u * 1004u)              // TT clocks per frame

void gl_init(genlock_t *g, double f_nom)
{
    memset(g, 0, sizeof *g);
    g->f_nom = g->f_set = g->f_int = g->f_fll = f_nom;
    g->kp = 3.0;                         // Hz: 0.042 pixel per frame (tuned in test/test_host.c)
    g->ki = 0.15;                        // Hz per frame
    g->kf = 0.05;                        // slip term: 3.6 Hz per clock slip
    g->t_min = 64;
    g->pd_sign = 1;
    g->st = GL_NOSIG;
}

const char *gl_state_name(const genlock_t *g)
{
    static const char *s[] = {"no signal", "frequency", "pairing sweep", "track"};
    return s[g->st];
}

static void to_freq(genlock_t *g)
{
    g->st = GL_FREQ;
    g->locked = false;
    g->k = 0;
    g->sum = 0;
    g->ktarget = 4;
    g->skip = 2;                         // first frame after a change: mixed frequency
}

static void to_track(genlock_t *g)
{
    g->st = GL_TRACK;
    g->f_set = g->f_int = g->f_fll;
    g->track_frames = g->lock_run = g->detail_run = g->blank_run = g->detail_frames = 0;
    g->since_cross = g->since_slip = 1000;
    g->p_prev = 0;
}

static void to_sweep(genlock_t *g)
{
    g->st = GL_SWEEP;
    g->locked = false;
    g->f_set = g->f_fll + 8.0;           // 0.11 pixel per frame
    g->skip = 2;
    g->sw_frames = g->sw_valid = g->sw_pos = g->sw_neg = 0;
}

// one frame of the pairing sweep
static void sweep_step(genlock_t *g, const gl_meas_t *m)
{
    const uint32_t NEED = 48, MAXF = 400;
    if (g->skip) { g->skip--; return; }
    uint32_t t = m->early + m->late;
    g->sw_frames++;
    if (t >= g->t_min) {
        double p = ((double)m->late - (double)m->early) / (double)t;
        g->sw_valid++;
        if (p > 0.7) g->sw_pos++;
        if (p < -0.7) g->sw_neg++;
    }
    if (g->sw_valid < NEED && g->sw_frames < MAXF) return;
    if (g->sw_valid < NEED) { to_track(g); return; }    // no picture detail: check later
    uint32_t score = g->sw_pos < g->sw_neg ? g->sw_pos : g->sw_neg;
    g->sw_score[g->pd_b] = score;
    g->sw_tried |= 1u << g->pd_b;
    if (score >= 4) { g->pair_checked = true; to_track(g); return; }
    if (g->sw_tried != 3) {              // try the other pairing
        g->pd_b = !g->pd_b;
        g->pair_switches++;
        to_sweep(g);
        return;
    }
    bool best = g->sw_score[1] > g->sw_score[0];         // neither swings well: keep the better
    if (best != g->pd_b) { g->pd_b = best; g->pair_switches++; }
    g->pair_checked = true;
    to_track(g);
}

double gl_step(genlock_t *g, const gl_meas_t *m)
{
    bool valid = m->present && m->cap_lock && m->lines == 1004 &&
                 m->line_clks >= 1784 && m->line_clks <= 1800;
    if (!valid) {
        if (g->st != GL_NOSIG) { g->st = GL_NOSIG; g->locked = false; g->f_set = g->f_int; }
        return g->f_set;
    }
    long e = (long)m->frame_clks - (long)N0;
    if (g->st == GL_NOSIG) { to_freq(g); return g->f_set; }
    if (g->st == GL_TRACK && labs(e) > 200) { to_freq(g); return g->f_set; }   // 110 ppm jump

    if (g->st == GL_FREQ) {
        if (g->skip) { g->skip--; return g->f_set; }
        g->sum += m->frame_clks;
        if (++g->k >= g->ktarget) {
            g->f_set = g->f_set * ((double)g->k * N0) / (double)g->sum;
            g->f_fll = g->f_int = g->f_set;
            if (g->ktarget < 64) { g->ktarget *= 4; g->k = 0; g->sum = 0; g->skip = 2; }
            else if (g->pair_checked) to_track(g);
            else to_sweep(g);
        }
        return g->f_set;
    }
    if (g->st == GL_SWEEP) { sweep_step(g, m); return g->f_set; }

    // TRACK. e = clock slips in the last frame (the phase moved e whole pixels): a
    // frequency detector that works while the phase detector slips (it averages to 0)
    uint32_t t = m->early + m->late;
    g->t_last = t;
    g->track_frames++;
    double slip = g->kf * (double)e * g->f_int / N0;      // Hz
    if (e) g->since_slip = 0; else g->since_slip++;
    if (t >= g->t_min) {
        double p = g->pd_sign * ((double)m->late - (double)m->early) / (double)t;
        g->p = p;
        g->blank_run = 0;
        g->detail_frames++;
        g->f_int += g->ki * p - slip;
        g->f_set = g->f_int + g->kp * p;
        // lock: p crosses zero often (bang-bang limit cycle), and no clock slips
        if (p * g->p_prev <= 0 || fabs(p) < 0.5) g->since_cross = 0;
        else g->since_cross++;
        g->p_prev = p;
        g->locked = g->since_cross < 24 && g->since_slip > 32 && g->detail_frames > 16;
        g->lock_run = g->locked ? g->lock_run + 1 : 0;
        // pairing not checked yet (no detail during the sweep): check when detail is back
        if (!g->pair_checked && ++g->detail_run > 64) { g->sw_tried = 0; g->f_fll = g->f_int; to_sweep(g); }
    } else {
        // no detail in the picture: hold, follow slow drift with the clocks per frame.
        // The phase is unknown after a while: not locked until the detector sees it again.
        g->detail_run = g->detail_frames = 0;
        g->f_int -= slip;
        g->f_set = g->f_int;
        if (++g->blank_run > 8) { g->locked = false; g->lock_run = 0; g->since_cross = 1000; }
    }
    return g->f_set;
}
