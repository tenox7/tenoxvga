// Output PLL for MODE 1 (1280x1024): 128.86 MHz x 33/32 = 132.887 MHz, plus a 90-degree copy.
// Written by hand (ecppll would use input divider 32 -> 4.03 MHz at the phase detector, below
// the 10 MHz minimum in ECP5 data sheet FPGA-DS-02012 Table 3.23). Here: input divider 8
// (16.1 MHz), feedback from CLKOP = 128.86 * 11/8 = 177.18 MHz, CLKOP divider 3 -> VCO 531.5 MHz,
// CLKOS and CLKOS2 divider 4 -> 132.887 MHz. CLKOS2 is one VCO cycle later = +90 degrees.
// Phase convention as ecppll: 0 degrees = CPHASE (DIV-1)/2.
module pll_out_1024 (
    input  clkin,     // 128.86 MHz
    output clkout0,   // 132.887 MHz, 0 deg
    output clkout1,   // 132.887 MHz, 90 deg
    output locked
);
    wire clkfb;
    (* FREQUENCY_PIN_CLKI="128.86" *)
    (* FREQUENCY_PIN_CLKOP="177.1825" *)
    (* FREQUENCY_PIN_CLKOS="132.886875" *)
    (* FREQUENCY_PIN_CLKOS2="132.886875" *)
    (* ICP_CURRENT="12" *) (* LPF_RESISTOR="8" *) (* MFG_ENABLE_FILTEROPAMP="1" *) (* MFG_GMCREF_SEL="2" *)
    EHXPLLL #(
        .PLLRST_ENA("DISABLED"), .INTFB_WAKE("DISABLED"), .STDBY_ENABLE("DISABLED"),
        .DPHASE_SOURCE("DISABLED"),
        .OUTDIVIDER_MUXA("DIVA"), .OUTDIVIDER_MUXB("DIVB"), .OUTDIVIDER_MUXC("DIVC"), .OUTDIVIDER_MUXD("DIVD"),
        .CLKI_DIV(8),
        .CLKOP_ENABLE("ENABLED"), .CLKOP_DIV(3), .CLKOP_CPHASE(1), .CLKOP_FPHASE(0),
        .CLKOS_ENABLE("ENABLED"), .CLKOS_DIV(4), .CLKOS_CPHASE(1), .CLKOS_FPHASE(0),
        .CLKOS2_ENABLE("ENABLED"), .CLKOS2_DIV(4), .CLKOS2_CPHASE(2), .CLKOS2_FPHASE(0),
        .FEEDBK_PATH("CLKOP"),
        .CLKFB_DIV(11)
    ) pll_i (
        .RST(1'b0), .STDBY(1'b0), .CLKI(clkin),
        .CLKOP(clkfb), .CLKOS(clkout0), .CLKOS2(clkout1), .CLKFB(clkfb), .CLKINTFB(),
        .PHASESEL0(1'b0), .PHASESEL1(1'b0), .PHASEDIR(1'b1), .PHASESTEP(1'b1), .PHASELOADREG(1'b1),
        .PLLWAKESYNC(1'b0), .ENCLKOP(1'b0), .LOCK(locked)
    );
endmodule
