// ECP5 configuration (slave SPI, FPGA-TN-02039 section 6.2) and register access.
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

void fpga_init(void);                       // pins, SPI0, SPI1
// Load a bitstream. Returns 0 = OK, else an error code; *idcode and *status for messages.
int fpga_load(const uint8_t *bit, size_t len, uint32_t *idcode, uint32_t *status);
const char *fpga_err(int e);
bool fpga_done(void);
uint32_t fpga_rd(uint8_t addr);
void fpga_wr(uint8_t addr, uint32_t v);
