#include "settings.h"
#include "modes.h"
#include "hardware/flash.h"
#include "hardware/sync.h"
#include "pico/stdlib.h"
#include <stddef.h>
#include <string.h>

#define MAGIC   0x54564153u      // "TVAS"
#define VERSION 1u
#define OFFSET  (PICO_FLASH_SIZE_BYTES - FLASH_SECTOR_SIZE)

static uint32_t crc(const settings_t *s)
{
    const uint8_t *p = (const uint8_t *)s;
    uint32_t c = 0xFFFFFFFFu;
    for (size_t i = 0; i < offsetof(settings_t, crc); i++) {
        c ^= p[i];
        for (int k = 0; k < 8; k++) c = (c >> 1) ^ (0xEDB88320u & -(c & 1));
    }
    return ~c;
}

void settings_default(settings_t *s)
{
    memset(s, 0, sizeof *s);
    s->magic = MAGIC;
    s->version = VERSION;
    s->mode_sel = -1;
    s->h_start = H_START_DEF;
    s->v_start = V_START_DEF;
    s->kp = 3.0f;
    s->ki = 0.15f;
}

bool settings_load(settings_t *s)
{
    const settings_t *f = (const settings_t *)(XIP_BASE + OFFSET);
    if (f->magic == MAGIC && f->version == VERSION && f->crc == crc(f)) {
        *s = *f;
        return true;
    }
    settings_default(s);
    return false;
}

void settings_save(const settings_t *s)
{
    static uint8_t page[FLASH_PAGE_SIZE];
    settings_t t = *s;
    t.magic = MAGIC;
    t.version = VERSION;
    t.crc = crc(&t);
    memset(page, 0xFF, sizeof page);
    memcpy(page, &t, sizeof t);
    uint32_t irq = save_and_disable_interrupts();     // code runs from flash (XIP)
    flash_range_erase(OFFSET, FLASH_SECTOR_SIZE);
    flash_range_program(OFFSET, page, FLASH_PAGE_SIZE);
    restore_interrupts(irq);
}
