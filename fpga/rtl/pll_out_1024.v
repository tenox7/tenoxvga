// Output PLL for MODE 1 (1280x1024): 128.86 MHz x 19/16 = 153.021 MHz, plus a 90-degree copy.
// Written by hand (ecppll would use input divider 16 -> 8.05 MHz at the phase detector, below
// the 10 MHz minimum in ECP5 data sheet FPGA-DS-02012 Table 3.23). Here: input divider 8
// (16.1 MHz), feedback from CLKOP = 128.86 * 19/8 = 306.04 MHz, CLKOP divider 2 -> VCO 612.1 MHz,
// CLKOS and CLKOS2 divider 4 -> 153.02 MHz. CLKOS2 is one VCO cycle later = +90 degrees.
// Phase convention as ecppll: 0 degrees = CPHASE (DIV-1)/2.
module pll_out_1024 (
    input  clkin,     // 128.86 MHz
    output clkout0,   // 153.021 MHz, 0 deg
    output clkout1,   // 153.021 MHz, 90 deg
    output locked
);
    wire clkfb;
    (* FREQUENCY_PIN_CLKI="128.86" *)
    (* FREQUENCY_PIN_CLKOP="306.0425" *)
    (* FREQUENCY_PIN_CLKOS="153.02125" *)
    (* FREQUENCY_PIN_CLKOS2="153.02125" *)
    (* ICP_CURRENT="12" *) (* LPF_RESISTOR="8" *) (* MFG_ENABLE_FILTEROPAMP="1" *) (* MFG_GMCREF_SEL="2" *)
    EHXPLLL #(
        .PLLRST_ENA("DISABLED"), .INTFB_WAKE("DISABLED"), .STDBY_ENABLE("DISABLED"),
        .DPHASE_SOURCE("DISABLED"),
        .OUTDIVIDER_MUXA("DIVA"), .OUTDIVIDER_MUXB("DIVB"), .OUTDIVIDER_MUXC("DIVC"), .OUTDIVIDER_MUXD("DIVD"),
        .CLKI_DIV(8),
        .CLKOP_ENABLE("ENABLED"), .CLKOP_DIV(2), .CLKOP_CPHASE(0), .CLKOP_FPHASE(0),
        .CLKOS_ENABLE("ENABLED"), .CLKOS_DIV(4), .CLKOS_CPHASE(1), .CLKOS_FPHASE(0),
        .CLKOS2_ENABLE("ENABLED"), .CLKOS2_DIV(4), .CLKOS2_CPHASE(2), .CLKOS2_FPHASE(0),
        .FEEDBK_PATH("CLKOP"),
        .CLKFB_DIV(19)
    ) pll_i (
        .RST(1'b0), .STDBY(1'b0), .CLKI(clkin),
        .CLKOP(clkfb), .CLKOS(clkout0), .CLKOS2(clkout1), .CLKFB(clkfb), .CLKINTFB(),
        .PHASESEL0(1'b0), .PHASESEL1(1'b0), .PHASEDIR(1'b1), .PHASESTEP(1'b1), .PHASELOADREG(1'b1),
        .PLLWAKESYNC(1'b0), .ENCLKOP(1'b0), .LOCK(locked)
    );
endmodule
