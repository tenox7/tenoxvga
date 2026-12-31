// EDID base block: monitor name, native size, range limits; choice of the output mode.
#pragma once
#include <stdbool.h>
#include <stdint.h>

typedef struct {
    bool valid;                 // header and checksum OK
    char name[14];
    int native_w, native_h;     // first detailed timing (preferred mode)
    bool has_range;             // range limits descriptor (0xFD)
    int vmin, vmax;             // Hz
    int hmin, hmax;             // kHz
    int pclk_max;               // MHz (0 = not given)
} edid_t;

bool edid_parse(const uint8_t b[128], edid_t *e);
bool edid_fits(const edid_t *e, int mode);   // the monitor accepts this output mode
// Best mode for this monitor. *why: short reason text.
int edid_choose(const edid_t *e, const char **why);
