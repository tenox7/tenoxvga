#include "si5351.h"
#include "board.h"
#include "hardware/gpio.h"
#include "hardware/i2c.h"
#include "pico/time.h"
#include <math.h>
#include <stdint.h>

#define ADDR   0x60
#define XTAL   25e6
#define MSDIV  6                  // VCO 773 MHz (600..900) / 6 = 128.86 MHz
#define DEN    1048575u           // PLL A fraction denominator

static uint32_t cur_a, cur_b;     // PLL A = XTAL * (a + b / DEN)

static bool wr(uint8_t reg, const uint8_t *d, int n)
{
    uint8_t buf[16];
    buf[0] = reg;
    for (int i = 0; i < n; i++) buf[1 + i] = d[i];
    return i2c_write_blocking(i2c0, ADDR, buf, n + 1, false) == n + 1;
}

static bool wr1(uint8_t reg, uint8_t v) { return wr(reg, &v, 1); }

static bool rd1(uint8_t reg, uint8_t *v)
{
    return i2c_write_timeout_us(i2c0, ADDR, &reg, 1, true, 2000) == 1 &&
           i2c_read_timeout_us(i2c0, ADDR, v, 1, false, 2000) == 1;
}

// MultiSynth / PLL parameter block (AN619): P1, P2, P3 in 8 registers
static void params(uint32_t a, uint32_t b, uint32_t c, uint8_t r[8], uint8_t extra)
{
    uint32_t f = (128u * b) / c;
    uint32_t p1 = 128u * a + f - 512u;
    uint32_t p2 = 128u * b - c * f;
    uint32_t p3 = c;
    r[0] = p3 >> 8;
    r[1] = p3;
    r[2] = extra | ((p1 >> 16) & 3);
    r[3] = p1 >> 8;
    r[4] = p1;
    r[5] = ((p3 >> 12) & 0xF0) | ((p2 >> 16) & 0x0F);
    r[6] = p2 >> 8;
    r[7] = p2;
}

static void split(double f_pix, uint32_t *a, uint32_t *b)
{
    double x = f_pix * MSDIV / XTAL;
    *a = (uint32_t)floor(x);
    *b = (uint32_t)llround((x - *a) * DEN);
    if (*b >= DEN) { (*a)++; *b = 0; }
}

double si5351_step(void) { return XTAL / DEN / MSDIV; }

static double freq(uint32_t a, uint32_t b) { return XTAL * (a + (double)b / DEN) / MSDIV; }

// CLK2 source. f = 0: PLL A / MSDIV, as CLK0. Else PLL B = f * d (d even, VCO <= 900 MHz),
// MultiSynth 2 = d (integer mode). PLL B fraction denominator 10^6: 108 and 148.5 MHz are exact.
void si5351_clk2(double f)
{
    uint8_t r[8];
    wr1(3, 0xFC);                             // CLK2 off while it changes (CLK0, CLK1 run on)
    if (f <= 0) {
        params(MSDIV, 0, 1, r, 0);
        wr(58, r, 8);
        wr1(18, 0x4F);                        // CLK2: integer MS, PLL A, MS2, 8 mA
    } else {
        uint32_t d = 4;
        while (f * (d + 2) <= 900e6) d += 2;
        double x = f * d / XTAL;
        uint32_t a = (uint32_t)floor(x), b = (uint32_t)llround((x - a) * 1e6);
        if (b >= 1000000u) { a++; b = 0; }
        params(a, b, 1000000u, r, 0);
        wr(34, r, 8);                         // PLL B
        params(d, 0, 1, r, 0);
        wr(58, r, 8);                         // MultiSynth 2
        wr1(18, 0x6F);                        // CLK2: integer MS, PLL B, MS2, 8 mA
        wr1(177, 0x80);                       // reset PLL B (PLL A, the TT clock, untouched)
    }
    wr1(3, 0xF8);                             // CLK0..2 on
}

bool si5351_init(double f_pix)
{
    i2c_init(i2c0, 400000);
    gpio_set_function(PIN_CLK_SDA, GPIO_FUNC_I2C);
    gpio_set_function(PIN_CLK_SCL, GPIO_FUNC_I2C);
    gpio_disable_pulls(PIN_CLK_SDA);          // 4.7k on the board
    gpio_disable_pulls(PIN_CLK_SCL);

    // wait until the Si5351 has finished its start-up: register 0 bit 7 (SYS_INIT) = 0, max 10 ms
    uint8_t st = 0x80;
    for (int i = 0; i < 50; i++) {
        if (rd1(0, &st) && !(st & 0x80)) break;
        sleep_ms(1);
    }
    if (st & 0x80) return false;
    if (!wr1(3, 0xFF)) return false;          // all outputs off
    for (int i = 16; i <= 23; i++) wr1(i, 0x80);  // all CLKx powered down
    wr1(183, 0x92);                           // crystal load 8 pF (bits 5:0 must be 010010)
    wr1(187, 0xD0);                           // fanout: crystal + MultiSynth
    wr1(149, 0x00);                           // no spread spectrum

    split(f_pix, &cur_a, &cur_b);
    uint8_t r[8];
    params(cur_a, cur_b, DEN, r, 0);
    wr(26, r, 8);                             // PLL A
    params(MSDIV, 0, 1, r, 0);                // R divider 1, not divide-by-4
    wr(42, r, 8);                             // MultiSynth 0
    wr(58, r, 8);                             // MultiSynth 2
    wr1(165, 0); wr1(167, 0);                 // no phase offset
    wr1(16, 0x4F);                            // CLK0: integer MS, PLL A, MS0, 8 mA
    wr1(17, 0x03);                            // CLK1: crystal pass-through, 8 mA
    wr1(18, 0x4F);                            // CLK2: as CLK0
    wr1(177, 0xA0);                           // reset PLL A and B (only here)
    wr1(3, 0xF8);                             // CLK0..2 on
    return true;
}

// Sigma-delta: the rounding error goes into the next request, so the average frequency
// has a resolution far below one step.
double si5351_set(double f_pix)
{
    static double resid;
    uint32_t a, b;
    split(f_pix + resid, &a, &b);
    resid = f_pix + resid - freq(a, b);
    if (resid > 2 * si5351_step() || resid < -2 * si5351_step()) resid = 0;
    if (a != cur_a || b != cur_b) {
        uint8_t r[8];
        params(a, b, DEN, r, 0);
        wr(26, r, 8);                         // one burst: P1, P2, P3 change together
        cur_a = a;
        cur_b = b;
    }
    return freq(a, b);
}
