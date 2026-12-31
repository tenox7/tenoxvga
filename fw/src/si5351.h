// Si5351A-B-GT (I2C 0x60, 25 MHz crystal, 8 pF load).
// CLK0 = PIXCLK_A, CLK2 = PIXCLK_B: PLL A / 6 (integer MultiSynth). CLK1 = crystal (REFCLK).
// 60 Hz modes: CLK2 = PLL B / even integer, a fixed output clock (si5351_clk2).
// The pixel clock is trimmed only with the PLL A fraction (denominator 2^20 - 1):
// one step = 25 MHz / 1048575 / 6 = 3.97 Hz = 0.031 ppm. No PLL reset after init (no glitch).
#pragma once
#include <stdbool.h>

bool si5351_init(double f_pix);     // false = no I2C answer
double si5351_set(double f_pix);    // returns the programmed frequency (nominal crystal)
double si5351_step(void);           // Hz per fraction step
void si5351_clk2(double f);         // CLK2: 0 = PLL A (as CLK0, frame-locked modes), else f from PLL B
