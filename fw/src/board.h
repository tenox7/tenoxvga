// TenoxVGA v2 RP2040 pins. Source: kicad/gen/design.py (sheet clock_mcu, dict gp).
#pragma once

#define PIN_UART_TX   0
#define PIN_UART_RX   1
#define PIN_CFG_SCK   2    // SPI0: FPGA configuration (slave SPI), CCLK <= 60 MHz
#define PIN_CFG_MOSI  3
#define PIN_CFG_MISO  4
#define PIN_CFG_SN    5    // plain GPIO: low for a whole command
#define PIN_PROGRAMN  6    // 4.7k pull-up; drive low or release
#define PIN_INITN     7    // open drain: read it, never drive it
#define PIN_DONE      8    // open drain: read it, never drive it
#define PIN_TFP_PDN   9    // TFP410 PD: low = off (10k pull-down on the board)
#define PIN_REG_SCK   10   // SPI1: FPGA register port, SCK <= 2 MHz
#define PIN_REG_MOSI  11
#define PIN_REG_MISO  12   // pull-down: floats while the FPGA is not configured
#define PIN_REG_CSN   13
#define PIN_FPGA_IRQ  14   // toggles once per TT frame; pull-down (floats before config)
#define PIN_TFP_MSEN  15   // 5.1k pull-up on the board
#define PIN_CLK_SDA   16   // I2C0: Si5351A (0x60), 4.7k pull-ups on the board
#define PIN_CLK_SCL   17
#define PIN_DDC_SDA   18   // I2C1: monitor EDID (0x50) through the TPD12S016
#define PIN_DDC_SCL   19
#define PIN_HPD       20   // monitor hot plug (TPD12S016 HPD_A)
#define PIN_CT_HPD    21   // TPD12S016 CT_HPD: 1 = HPD and 5 V on
#define PIN_LS_OE     22   // TPD12S016 LS_OE: 1 = DDC level shifter on. Never 1 while CT_HPD = 0
#define PIN_BTN       23   // MODE button, 0 = pressed (10k pull-up on the board)
#define PIN_LED_LOCK  24
#define PIN_LED_STAT  25

#define ADC_1V1       0    // GPIO26: +1V1 through 1k
#define ADC_NEG5      2    // GPIO28: 10k to +3V3, 20k to -5V
#define ADC_VBUS      3    // GPIO29: 100k / 100k
