// Settings in the last 4 KB sector of the 2 MB flash.
#pragma once
#include <stdbool.h>
#include <stdint.h>

typedef struct {
    uint32_t magic, version;
    int32_t mode_sel;          // -1 = auto (EDID), 0..4 = fixed output mode
    int32_t h_start, v_start;  // TT picture position
    uint8_t invert;            // video polarity
    uint8_t sync_fall;         // sample HSYNC/VSYNC on the falling edge (learned)
    uint8_t pd_b;              // phase detector pairing (learned)
    uint8_t pair_checked;      // pd_b is known
    float kp, ki;              // genlock gains
    uint32_t crc;
} settings_t;

void settings_default(settings_t *s);
bool settings_load(settings_t *s);         // false = defaults used
void settings_save(const settings_t *s);
