#include "edid.h"
#include "modes.h"
#include <math.h>
#include <string.h>

bool edid_parse(const uint8_t b[128], edid_t *e)
{
    static const uint8_t hdr[8] = {0, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0};
    memset(e, 0, sizeof *e);
    uint8_t sum = 0;
    for (int i = 0; i < 128; i++) sum += b[i];
    if (memcmp(b, hdr, 8) != 0 || sum != 0) return false;
    e->valid = true;
    for (int d = 54; d <= 108; d += 18) {
        const uint8_t *p = b + d;
        if (p[0] | p[1]) {                               // detailed timing
            if (!e->native_w) {
                e->native_w = p[2] | (p[4] & 0xF0) << 4;
                e->native_h = p[5] | (p[7] & 0xF0) << 4;
            }
        } else if (p[3] == 0xFC) {                       // monitor name
            int n = 0;
            while (n < 13 && p[5 + n] != 0x0A) { e->name[n] = p[5 + n]; n++; }
            while (n > 0 && e->name[n - 1] == ' ') n--;
            e->name[n] = 0;
        } else if (p[3] == 0xFD) {                       // range limits
            e->has_range = true;
            uint8_t f = p[4];                            // EDID 1.4 offsets (+255)
            e->vmin = p[5] + ((f & 0x03) == 0x03 ? 255 : 0);
            e->vmax = p[6] + ((f & 0x02) ? 255 : 0);
            e->hmin = p[7] + ((f & 0x0C) == 0x0C ? 255 : 0);
            e->hmax = p[8] + ((f & 0x08) ? 255 : 0);
            e->pclk_max = p[9] * 10;
        }
    }
    return true;
}

bool edid_fits(const edid_t *e, int mode)
{
    if (!e->valid || !e->has_range) return true;         // nothing says no
    double v = mode_vfreq(mode);                         // 71.6 or 60 Hz
    double h = mode_hfreq(mode) / 1e3;                   // kHz
    double pclk = mode_pclk(mode) / 1e6;
    return e->vmin <= floor(v) && e->vmax >= ceil(v) &&
           e->hmin <= floor(h) && e->hmax >= ceil(h) &&
           (e->pclk_max == 0 || e->pclk_max >= pclk);
}

int edid_choose(const edid_t *e, const char **why)
{
    int pref = 2;                                         // 1920x1080 and its multiples
    const char *w = "native size: 1920x1080 or other";
    if (e->valid) {
        int nw = e->native_w, nh = e->native_h;
        if ((nw == 1280 && nh == 1024) || (nw == 2560 && nh == 2048)) { pref = 1; w = "native 1280x1024"; }
        else if ((nw == 1280 && nh == 960) || (nw == 2560 && nh == 1920)) { pref = 0; w = "native 1280x960"; }
    } else w = "no EDID";
    if (edid_fits(e, pref)) { *why = w; return pref; }
    for (int m = 2; m >= 0; m--)
        if (edid_fits(e, m)) { *why = "native mode out of monitor range"; return m; }
    // no 71.6 Hz mode: 60 Hz with the PSRAM frame buffer (lag 0.6..16 ms)
    int m60 = (e->valid && e->native_w >= 1920) ? 4 : 3;
    if (edid_fits(e, m60)) { *why = "monitor rejects 71.6 Hz: 60 Hz frame buffer"; return m60; }
    if (edid_fits(e, 7 - m60)) { *why = "monitor rejects 71.6 Hz: 60 Hz frame buffer"; return 7 - m60; }
    *why = "no mode in monitor range";
    return pref;
}
