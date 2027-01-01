#include "fpga.h"
#include "board.h"
#include "hardware/gpio.h"
#include "hardware/spi.h"
#include "pico/stdlib.h"

#define CFG_HZ  25000000   // CCLK, limit 60 MHz
#define REG_HZ  1000000    // FPGA oversamples SCK with the 25 MHz REFCLK: limit 2 MHz

// slave SPI commands (TN-02039 table 6.4)
#define READ_ID             0xE0
#define LSC_READ_STATUS     0x3C
#define ISC_ENABLE          0xC6
#define ISC_DISABLE         0x26
#define LSC_BITSTREAM_BURST 0x7A
#define IDCODE_25F          0x41111043u

void fpga_init(void)
{
    spi_init(spi0, CFG_HZ);
    gpio_set_function(PIN_CFG_SCK, GPIO_FUNC_SPI);
    gpio_set_drive_strength(PIN_CFG_SCK, GPIO_DRIVE_STRENGTH_8MA);  // 1k pull-up: 3.3 mA while SCK is low
    gpio_set_function(PIN_CFG_MOSI, GPIO_FUNC_SPI);
    gpio_set_function(PIN_CFG_MISO, GPIO_FUNC_SPI);
    gpio_init(PIN_CFG_SN);
    gpio_put(PIN_CFG_SN, 1);
    gpio_set_dir(PIN_CFG_SN, GPIO_OUT);

    gpio_init(PIN_PROGRAMN);                 // released: input, board pull-up
    gpio_put(PIN_PROGRAMN, 0);
    gpio_init(PIN_INITN);
    gpio_init(PIN_DONE);
    gpio_disable_pulls(PIN_INITN);
    gpio_disable_pulls(PIN_DONE);
    gpio_disable_pulls(PIN_PROGRAMN);

    spi_init(spi1, REG_HZ);                  // mode 0, MSB first
    gpio_set_function(PIN_REG_SCK, GPIO_FUNC_SPI);
    gpio_set_function(PIN_REG_MOSI, GPIO_FUNC_SPI);
    gpio_set_function(PIN_REG_MISO, GPIO_FUNC_SPI);
    gpio_pull_down(PIN_REG_MISO);            // bank 8 pins float during configuration
    gpio_init(PIN_REG_CSN);
    gpio_put(PIN_REG_CSN, 1);
    gpio_set_dir(PIN_REG_CSN, GPIO_OUT);
}

static void cmd(uint8_t op, const uint8_t *data, size_t n, uint8_t *rx, size_t nrx)
{
    uint8_t c[4] = {op, 0, 0, 0};            // opcode + 24 dummy bits
    gpio_put(PIN_CFG_SN, 0);
    spi_write_blocking(spi0, c, 4);
    if (data) spi_write_blocking(spi0, data, n);
    if (rx) spi_read_blocking(spi0, 0xFF, rx, nrx);
    gpio_put(PIN_CFG_SN, 1);
    sleep_us(2);
}

static uint32_t cmd_rd32(uint8_t op)
{
    uint8_t r[4];
    cmd(op, NULL, 0, r, 4);
    return (uint32_t)r[0] << 24 | (uint32_t)r[1] << 16 | (uint32_t)r[2] << 8 | r[3];
}

static bool wait_pin(uint pin, bool level, uint32_t ms)
{
    absolute_time_t end = make_timeout_time_ms(ms);
    while (gpio_get(pin) != level)
        if (time_reached(end)) return false;
    return true;
}

bool fpga_done(void) { return gpio_get(PIN_DONE); }

const char *fpga_err(int e)
{
    static const char *s[] = {"OK", "INITN did not go low", "INITN did not go high",
                              "wrong IDCODE", "DONE did not go high"};
    return (e >= 0 && e < 5) ? s[e] : "?";
}

int fpga_load(const uint8_t *bit, size_t len, uint32_t *idcode, uint32_t *status)
{
    // 1. PROGRAMN pulse clears the device; INITN low, then high = ready
    gpio_set_dir(PIN_PROGRAMN, GPIO_OUT);    // drive low
    sleep_ms(1);
    bool initn_low = wait_pin(PIN_INITN, 0, 10);
    gpio_set_dir(PIN_PROGRAMN, GPIO_IN);     // release
    if (!initn_low) return 1;
    if (!wait_pin(PIN_INITN, 1, 100)) return 2;
    // 2, 3. IDCODE (byte order of the read is not stated: accept both)
    *idcode = cmd_rd32(READ_ID);
    uint32_t sw = __builtin_bswap32(*idcode);
    if (*idcode != IDCODE_25F && sw != IDCODE_25F) return 3;
    // 4. offline configuration mode
    cmd(ISC_ENABLE, NULL, 0, NULL, 0);
    // 5, 6. the whole bitstream as the operand of LSC_BITSTREAM_BURST
    cmd(LSC_BITSTREAM_BURST, bit, len, NULL, 0);
    // 7. status (DONE = bit 8, BUSY = bit 12, FAIL = bit 13, BSE error = bits 25:23)
    *status = cmd_rd32(LSC_READ_STATUS);
    // 8. leave configuration mode; extra clocks for the wake-up sequence
    cmd(ISC_DISABLE, NULL, 0, NULL, 0);
    uint8_t ff[16] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF,
                      0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};
    spi_write_blocking(spi0, ff, sizeof ff);
    return wait_pin(PIN_DONE, 1, 100) ? 0 : 4;
}

uint32_t fpga_rd(uint8_t addr)
{
    uint8_t tx[5] = {addr & 0x7F, 0, 0, 0, 0}, rx[5];
    gpio_put(PIN_REG_CSN, 0);
    spi_write_read_blocking(spi1, tx, rx, 5);
    gpio_put(PIN_REG_CSN, 1);
    return (uint32_t)rx[1] << 24 | (uint32_t)rx[2] << 16 | (uint32_t)rx[3] << 8 | rx[4];
}

void fpga_wr(uint8_t addr, uint32_t v)
{
    uint8_t tx[5] = {0x80 | (addr & 0x7F), v >> 24, v >> 16, v >> 8, v};
    gpio_put(PIN_REG_CSN, 0);
    spi_write_blocking(spi1, tx, 5);
    gpio_put(PIN_REG_CSN, 1);
}
