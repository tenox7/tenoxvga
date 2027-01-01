// TenoxVGA v2 firmware (RP2040).
//
// Start: Si5351 clocks on, read the monitor EDID, choose the output mode, load its FPGA
// bitstream, then once per TT frame: read the FPGA measurements, run the genlock loop,
// trim the Si5351. TFP410 on only when the output PLL is locked.
// MODE button: short = test pattern on/off, long (1 s) = next mode (auto, 0..4).
// Modes 0..2: 71.6 Hz, frame-locked, lag 0.03..1.4 ms. Modes 3, 4: 60 Hz with the PSRAM
// frame buffer, for monitors that reject 71.6 Hz (lag 0.6..16 ms).
// LEDs: LOCK = genlock locked. STAT: slow blink = no TT, fast blink = locking, on = locked.
// USB serial (and UART on GP0/GP1): command line, "help".
#include "board.h"
#include "edid.h"
#include "fpga.h"
#include "genlock.h"
#include "modes.h"
#include "regs.h"
#include "settings.h"
#include "si5351.h"
#include "hardware/adc.h"
#include "hardware/gpio.h"
#include "hardware/i2c.h"
#include "hardware/watchdog.h"
#include "pico/bootrom.h"
#include "pico/stdlib.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

extern const uint8_t bit0_start[], bit0_end[], bit1_start[], bit1_end[], bit2_start[], bit2_end[],
    bit3_start[], bit3_end[], bit4_start[], bit4_end[];
static const uint8_t *const BIT_START[N_MODES] = {bit0_start, bit1_start, bit2_start, bit3_start, bit4_start};
static const uint8_t *const BIT_END[N_MODES] = {bit0_end, bit1_end, bit2_end, bit3_end, bit4_end};

static settings_t cfg;
static genlock_t gl;
static edid_t edid;
static int cur_mode = -1;
static uint32_t ctrl;
static bool fpga_ok, si_ok, watch, eye_busy, pattern;
static volatile bool frame_irq;
static uint32_t last_frames, bad_run, sync_flips;
static double f_prog = TT_F_NOM;
static const char *mode_why = "";

// ------------------------------------------------------------------ board
static void irq_cb(uint gpio, uint32_t events)
{
    (void)events;
    if (gpio == PIN_FPGA_IRQ) frame_irq = true;
}

static void out_pin(uint pin, bool v)
{
    gpio_init(pin);
    gpio_put(pin, v);
    gpio_set_dir(pin, GPIO_OUT);
}

static void board_init(void)
{
    out_pin(PIN_TFP_PDN, 0);                  // TFP410 off
    out_pin(PIN_LS_OE, 0);                    // LS_OE before CT_HPD: LS_OE = 1 with CT_HPD = 0 is not allowed
    out_pin(PIN_CT_HPD, 0);
    out_pin(PIN_LED_LOCK, 0);
    out_pin(PIN_LED_STAT, 0);
    gpio_init(PIN_BTN);
    gpio_disable_pulls(PIN_BTN);              // 10k pull-up on the board
    gpio_init(PIN_HPD);
    gpio_pull_down(PIN_HPD);
    gpio_init(PIN_TFP_MSEN);
    gpio_disable_pulls(PIN_TFP_MSEN);         // 5.1k pull-up on the board
    gpio_init(PIN_FPGA_IRQ);
    gpio_pull_down(PIN_FPGA_IRQ);             // floats before the FPGA is configured
    gpio_set_irq_enabled_with_callback(PIN_FPGA_IRQ, GPIO_IRQ_EDGE_RISE | GPIO_IRQ_EDGE_FALL, true, irq_cb);
    adc_init();
    adc_gpio_init(26);
    adc_gpio_init(28);
    adc_gpio_init(29);
}

static float adc_v(int ch)
{
    adc_select_input(ch);
    return adc_read() * 3.3f / 4096.0f;
}

// ------------------------------------------------------------------ HDMI side
static void hdmi_init(void)
{
    gpio_put(PIN_CT_HPD, 1);                  // HPD circuit and HDMI 5 V on
    sleep_ms(10);
    gpio_put(PIN_LS_OE, 1);                   // then the DDC level shifter (never before CT_HPD)
    i2c_init(i2c1, 100000);
    gpio_set_function(PIN_DDC_SDA, GPIO_FUNC_I2C);
    gpio_set_function(PIN_DDC_SCL, GPIO_FUNC_I2C);
    gpio_disable_pulls(PIN_DDC_SDA);          // TPD12S016 has the pull-ups
    gpio_disable_pulls(PIN_DDC_SCL);
    // TPD12S016 A side sees low only below 0.21 V: the driver must be <= 133 ohm (4 mA drive = 125 ohm)
    gpio_set_drive_strength(PIN_DDC_SDA, GPIO_DRIVE_STRENGTH_12MA);
    gpio_set_drive_strength(PIN_DDC_SCL, GPIO_DRIVE_STRENGTH_12MA);
}

static bool edid_read(void)
{
    uint8_t b[128], off = 0;
    memset(&edid, 0, sizeof edid);
    if (!gpio_get(PIN_HPD)) return false;
    if (i2c_write_timeout_us(i2c1, 0x50, &off, 1, true, 20000) != 1) return false;
    if (i2c_read_timeout_us(i2c1, 0x50, b, 128, false, 100000) != 128) return false;
    return edid_parse(b, &edid);
}

static int choose_mode(void)
{
    if (cfg.mode_sel >= 0 && cfg.mode_sel < N_MODES) { mode_why = "fixed (button or 'mode')"; return cfg.mode_sel; }
    edid_read();
    return edid_choose(&edid, &mode_why);
}

// ------------------------------------------------------------------ FPGA
static void write_geometry(void)
{
    fpga_wr(R_H_START, cfg.h_start);
    fpga_wr(R_V_START, cfg.v_start);
    fpga_wr(R_VRESET, mode_vreset(cur_mode, cfg.h_start, cfg.v_start));
}

static void write_ctrl(void)
{
    ctrl = CTRL_IRQ;
    if (pattern) ctrl |= CTRL_PATTERN;
    if (cfg.invert) ctrl |= CTRL_INVERT;
    if (cfg.sync_fall) ctrl |= CTRL_SYNC_FALL;
    if (gl.pd_b) ctrl |= CTRL_PD_B;
    fpga_wr(R_CTRL, ctrl);
}

static void load_mode(int m)
{
    uint32_t id, st;
    gpio_put(PIN_TFP_PDN, 0);
    cur_mode = m;
    if (si_ok) si5351_clk2(MODES[m].pclk);     // PIXCLK_B: before the FPGA, so its PLL locks
    int e = fpga_load(BIT_START[m], BIT_END[m] - BIT_START[m], &id, &st);
    fpga_ok = (e == 0) && fpga_rd(R_ID) == FPGA_ID;
    printf("FPGA: mode %d (%s), %u bytes: %s, IDCODE %08lx, status %08lx, reg ID %08lx\n",
           m, MODES[m].name, (unsigned)(BIT_END[m] - BIT_START[m]), fpga_err(e),
           (unsigned long)id, (unsigned long)st, (unsigned long)fpga_rd(R_ID));
    if (!fpga_ok) return;
    write_geometry();
    write_ctrl();
    last_frames = fpga_rd(R_FRAMES);
}

// ------------------------------------------------------------------ one TT frame
static void frame(void)
{
    uint32_t n = fpga_rd(R_FRAMES), st = fpga_rd(R_STATUS);
    bool fresh = n != last_frames;
    last_frames = n;
    gpio_put(PIN_TFP_PDN, (st & ST_OUT_LOCK) != 0);  // TFP410 on with a stable clock only
    gl_meas_t m = {0};
    m.present = st & ST_TT;
    m.cap_lock = st & ST_CAP_LOCK;
    if (m.present && !fresh) return;                 // no new frame yet
    if (m.present) {
        m.line_clks = fpga_rd(R_LINE_CLKS);
        m.lines = fpga_rd(R_LINES);
        m.frame_clks = fpga_rd(R_FRAME_CLKS);
        m.early = fpga_rd(R_EARLY);
        m.late = fpga_rd(R_LATE);
        if (fpga_rd(R_FRAMES) != n) return;         // registers changed while reading
    }
    if (eye_busy) return;
    bool was_b = gl.pd_b;
    f_prog = si5351_set(gl_step(&gl, &m));
    if (gl.pd_b != was_b) write_ctrl();
    // learned facts go to flash once
    if (gl.pair_checked && (!cfg.pair_checked || cfg.pd_b != gl.pd_b)) {
        cfg.pd_b = gl.pd_b;
        cfg.pair_checked = 1;
        settings_save(&cfg);
        printf("genlock: pairing %c found, saved\n", gl.pd_b ? 'B' : 'A');
    }
    // HSYNC sampled on its edge: lines change length. Use the other clock edge.
    uint32_t bad = gl.locked ? fpga_rd(R_BADLINES) : 0;
    bad_run = bad > 2 ? bad_run + 1 : 0;
    if (bad_run > 16 && sync_flips < 2) {
        cfg.sync_fall = !cfg.sync_fall;
        sync_flips++;
        bad_run = 0;
        write_ctrl();
        settings_save(&cfg);
        printf("sync: %lu bad lines per frame, now sampled on the %s edge (saved)\n",
               (unsigned long)bad, cfg.sync_fall ? "falling" : "rising");
    }
}

// ------------------------------------------------------------------ status, eye map
static void status(void)
{
    uint32_t st = fpga_ok ? fpga_rd(R_STATUS) : 0;
    printf("TT: %s, %lu clocks x %lu lines, frame %lu clocks | FPGA %s, cap %d, out %d, TFP %d\n",
           (st & ST_TT) ? "present" : "none", (unsigned long)fpga_rd(R_LINE_CLKS),
           (unsigned long)fpga_rd(R_LINES), (unsigned long)fpga_rd(R_FRAME_CLKS),
           fpga_ok ? "ok" : "NOT LOADED", !!(st & ST_CAP_LOCK), !!(st & ST_OUT_LOCK), gpio_get(PIN_TFP_PDN));
    printf("genlock: %s%s, p %+.2f, transitions %lu, pairing %c%s, f %.3f Hz (%+.2f ppm)%s\n",
           gl_state_name(&gl), gl.locked ? " LOCKED" : "", gl.p, (unsigned long)gl.t_last,
           gl.pd_b ? 'B' : 'A', gl.pair_checked ? "" : "?", f_prog, (f_prog / TT_F_NOM - 1) * 1e6,
           si_ok ? "" : " (Si5351 NOT FOUND)");
    printf("capture: early %lu, late %lu, disagree %lu, bad lines %lu, sync %s edge, h_start %ld, v_start %ld, invert %d\n",
           (unsigned long)fpga_rd(R_EARLY), (unsigned long)fpga_rd(R_LATE), (unsigned long)fpga_rd(R_DISAGREE),
           (unsigned long)fpga_rd(R_BADLINES), cfg.sync_fall ? "falling" : "rising",
           (long)cfg.h_start, (long)cfg.v_start, cfg.invert);
    uint32_t bx = fpga_rd(R_BOX_X), by = fpga_rd(R_BOX_Y);
    printf("picture: lit pixels x %lu..%lu, y %lu..%lu%s\n", (unsigned long)(bx & 0x7FF),
           (unsigned long)(bx >> 16 & 0x7FF), (unsigned long)(by & 0x7FF), (unsigned long)(by >> 16 & 0x7FF),
           pattern ? ", TEST PATTERN" : "");
    if (cur_mode >= 0 && MODE_IS_60(cur_mode)) {
        uint32_t fb = fpga_rd(R_FB);
        printf("frame buffer: PSRAM %s, reading buffer %c, late rows %lu (want 0)\n",
               (fb & 2) ? "ready" : "NOT READY", (fb & 4) ? 'B' : 'A', (unsigned long)(fb >> 8 & 0xFF));
    }
    printf("output: mode %d %s %.1f Hz (%s), vreset %lu | monitor: HPD %d, %s %dx%d%s\n", cur_mode,
           cur_mode >= 0 ? MODES[cur_mode].name : "-", cur_mode >= 0 ? mode_vfreq(cur_mode) : 0.0,
           mode_why, (unsigned long)fpga_rd(R_VRESET),
           gpio_get(PIN_HPD), edid.valid ? edid.name : "(no EDID)", edid.native_w, edid.native_h,
           (edid.valid && cur_mode >= 0 && !edid_fits(&edid, cur_mode)) ? " OUT OF RANGE" : "");
    printf("power: VBUS %.2f V, -5V %.2f V, 1V1 %.2f V\n", adc_v(ADC_VBUS) * 2,
           adc_v(ADC_NEG5) * 3 - 6.6f, adc_v(ADC_1V1));
}

static void wait_frames(int n)
{
    uint32_t f0 = fpga_rd(R_FRAMES);
    absolute_time_t end = make_timeout_time_ms(50 * n + 100);
    while (fpga_rd(R_FRAMES) - f0 < (uint32_t)n && !time_reached(end)) { watchdog_update(); sleep_ms(1); }
}

// Capture-phase sweep over one pixel (40 steps of 1/40 pixel), genlock paused.
// Shows where the edges are: the eye is where disagree is low (q0 and q1 in one pixel)
// and the phase detector changes sign at the edge.
static void eye(void)
{
    if (!gl.locked) { printf("eye: genlock not locked\n"); return; }
    eye_busy = true;
    printf("step  early   late  disagree  transitions\n");
    for (int s = 0; s < 40; s++) {
        fpga_wr(R_PHASE, 0);                         // delay one step
        wait_frames(2);
        uint32_t e = fpga_rd(R_EARLY), l = fpga_rd(R_LATE), d = fpga_rd(R_DISAGREE);
        printf("%3d %7lu %7lu %8lu %8lu  ", s + 1, (unsigned long)e, (unsigned long)l,
               (unsigned long)d, (unsigned long)(e + l));
        int bar = (e + l) ? (int)(30.0 * l / (e + l)) : 0;
        for (int i = 0; i < bar; i++) putchar('#');
        putchar('\n');
    }
    printf("eye: back at the start phase (40 steps = 1 pixel)\n");
    eye_busy = false;
}

// ------------------------------------------------------------------ command line
static void cmd(char *line)
{
    char *a = strtok(line, " \t"), *b = strtok(NULL, " \t"), *c = strtok(NULL, " \t");
    if (!a) return;
    if (!strcmp(a, "help") || !strcmp(a, "?")) {
        printf("s                status          w             status every second on/off\n"
               "mode auto|0..4   output mode     edid          monitor data\n"
               "h N, v N         TT picture position (h_start 572, v_start 40)\n"
               "inv 0|1          video polarity  pat 0|1       test pattern\n"
               "sync 0|1         sample sync on the falling edge\n"
               "pair a|b|auto    phase detector pairing\n"
               "kp X, ki X       genlock gains   eye           capture-phase sweep\n"
               "reg A [V]        FPGA register (hex)\n"
               "save, defaults, reset, boot (USB drive for a new UF2)\n");
    } else if (!strcmp(a, "s")) status();
    else if (!strcmp(a, "w")) watch = !watch;
    else if (!strcmp(a, "edid")) {
        bool ok = edid_read();
        printf("EDID: %s, '%s', native %dx%d, range V %d-%d Hz, H %d-%d kHz, pclk max %d MHz\n",
               ok ? "ok" : "none", edid.name, edid.native_w, edid.native_h, edid.vmin, edid.vmax,
               edid.hmin, edid.hmax, edid.pclk_max);
        for (int m = 0; m < N_MODES; m++)
            printf("  mode %d %-12s %.1f Hz %.2f kHz %.2f MHz: %s\n", m, MODES[m].name, mode_vfreq(m),
                   mode_hfreq(m) / 1e3, mode_pclk(m) / 1e6, edid_fits(&edid, m) ? "fits" : "out of range");
    } else if (!strcmp(a, "mode") && b) {
        cfg.mode_sel = !strcmp(b, "auto") ? -1 : atoi(b);
        if (cfg.mode_sel >= N_MODES) cfg.mode_sel = -1;
        load_mode(choose_mode());
    } else if ((!strcmp(a, "h") || !strcmp(a, "v")) && b) {
        if (*a == 'h') cfg.h_start = atoi(b); else cfg.v_start = atoi(b);
        write_geometry();
    } else if (!strcmp(a, "inv") && b) { cfg.invert = atoi(b); write_ctrl(); }
    else if (!strcmp(a, "pat") && b) { pattern = atoi(b); write_ctrl(); }
    else if (!strcmp(a, "sync") && b) { cfg.sync_fall = atoi(b); write_ctrl(); }
    else if (!strcmp(a, "pair") && b) {
        if (!strcmp(b, "auto")) { gl.pair_checked = false; cfg.pair_checked = 0; gl.sw_tried = 0; }
        else { gl.pd_b = (*b == 'b'); gl.pair_checked = true; }
        gl.st = GL_NOSIG;                             // start again
        write_ctrl();
    } else if (!strcmp(a, "kp") && b) gl.kp = cfg.kp = atof(b);
    else if (!strcmp(a, "ki") && b) gl.ki = cfg.ki = atof(b);
    else if (!strcmp(a, "eye")) eye();
    else if (!strcmp(a, "reg") && b) {
        uint8_t r = strtoul(b, NULL, 16);
        if (c) fpga_wr(r, strtoul(c, NULL, 16));
        printf("reg %02x = %08lx\n", r, (unsigned long)fpga_rd(r));
    } else if (!strcmp(a, "save")) { settings_save(&cfg); printf("saved\n"); }
    else if (!strcmp(a, "defaults")) { settings_default(&cfg); settings_save(&cfg); printf("defaults saved, 'reset' to use\n"); }
    else if (!strcmp(a, "reset")) watchdog_reboot(0, 0, 0);
    else if (!strcmp(a, "boot")) reset_usb_boot(0, 0);
    else printf("? (help)\n");
}

static void poll_cli(void)
{
    static char line[80];
    static int n;
    int ch;
    while ((ch = getchar_timeout_us(0)) >= 0) {
        if (ch == '\r' || ch == '\n') {
            if (n) { line[n] = 0; putchar('\n'); cmd(line); n = 0; printf("> "); }
        } else if ((ch == 8 || ch == 127) && n) { n--; printf("\b \b"); }
        else if (n < (int)sizeof line - 1 && ch >= ' ') { line[n++] = ch; putchar(ch); }
    }
}

// ------------------------------------------------------------------ button, LEDs, HPD
static void poll_button(uint32_t now)
{
    static uint32_t down_at, last_change;
    static bool down, long_done;
    bool d = !gpio_get(PIN_BTN);
    if (d != down && now - last_change > 30) {        // 30 ms debounce
        last_change = now;
        down = d;
        if (d) { down_at = now; long_done = false; }
        else if (!long_done) { pattern = !pattern; write_ctrl(); }   // short press
    }
    if (down && !long_done && now - down_at > 1000) { // long press: next mode
        long_done = true;
        cfg.mode_sel = cfg.mode_sel >= N_MODES - 1 ? -1 : cfg.mode_sel + 1;
        settings_save(&cfg);
        load_mode(choose_mode());
    }
}

static void leds(uint32_t now)
{
    gpio_put(PIN_LED_LOCK, gl.locked);
    bool stat;
    if (gl.locked) stat = true;
    else if (gl.st == GL_NOSIG) stat = (now / 500) & 1;
    else stat = (now / 100) & 1;
    if (!fpga_ok || !si_ok) stat = (now / 100) % 10 < 2;   // short blinks: fault
    gpio_put(PIN_LED_STAT, stat);
}

static void poll_hpd(void)
{
    static bool hpd;
    bool h = gpio_get(PIN_HPD);
    if (h == hpd) return;
    hpd = h;
    if (!h || cfg.mode_sel >= 0) return;
    sleep_ms(200);                                    // monitor EDID ready
    int m = choose_mode();
    printf("monitor: %s %dx%d -> mode %d (%s)\n", edid.valid ? edid.name : "(no EDID)",
           edid.native_w, edid.native_h, m, mode_why);
    if (m != cur_mode) load_mode(m);
}

// ------------------------------------------------------------------ main
int main(void)
{
    stdio_init_all();
    board_init();
    bool loaded = settings_load(&cfg);
    gl_init(&gl, TT_F_NOM);
    gl.kp = cfg.kp;
    gl.ki = cfg.ki;
    gl.pd_b = cfg.pd_b;
    gl.pair_checked = cfg.pair_checked;
    for (int i = 0; i < 3 && !si_ok; i++) {            // PIXCLK, REFCLK: before the FPGA
        si_ok = si5351_init(TT_F_NOM);
        if (!si_ok) sleep_ms(20);
    }
    fpga_init();
    hdmi_init();
    sleep_ms(300);
    printf("\nTenoxVGA v2 firmware, settings %s, Si5351 %s\n", loaded ? "loaded" : "default",
           si_ok ? "ok" : "NOT FOUND");
    load_mode(choose_mode());
    watchdog_enable(3000, true);
    uint32_t last_frame = 0, last_watch = 0;
    printf("> ");
    for (;;) {
        watchdog_update();
        uint32_t now = to_ms_since_boot(get_absolute_time());
        poll_cli();
        poll_button(now);
        poll_hpd();
        leds(now);
        // once per TT frame (FPGA IRQ), or every 20 ms without a TT
        if (fpga_ok && (frame_irq || now - last_frame > 20)) {
            frame_irq = false;
            last_frame = now;
            frame();
        }
        if (watch && now - last_watch > 1000) { last_watch = now; status(); }
    }
}
