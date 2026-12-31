// Simple behavioral models of the ECP5 primitives used, for iverilog only.
// EHXPLLL, IDDRX1F, ODDRX1F, DP16KD.
`timescale 1ps/1ps

// One PLL output: NUM clock cycles every DEN input cycles, so the ratio is exact and the
// output stays phase locked to CLKI (like the real PLL). Phase: ph8 steps of 1/8 VCO
// period after the CLKI edge; the VCO period is tin * VD / VN.
module pllsim_out #(parameter integer NUM = 1, DEN = 1, VN = 1, VD = 1) (
    input clki, input integer ph8, output reg q = 0
);
    realtime last = -1.0, tin = 7760.0, tout, ph;
    integer cnt = 0, k;
    always @(posedge clki) begin
        if (last >= 0) tin = $realtime - last;
        last = $realtime;
        if (cnt == 0) begin
            tout = tin * DEN / NUM;
            ph = ph8 * (tin * VD / VN) / 8.0;
            while (ph < 0) ph = ph + tout;
            while (ph >= tout) ph = ph - tout;
            for (k = 0; k < NUM; k = k + 1) begin
                q <= #(ph + k * tout) 1'b1;
                q <= #(ph + k * tout + tout / 2) 1'b0;
            end
        end
        cnt = (cnt + 1) % DEN;
    end
endmodule

// EHXPLLL with feedback from CLKOP (FEEDBK_PATH = "CLKOP", as all PLLs here):
// CLKOP = CLKI * CLKFB_DIV / CLKI_DIV, VCO = CLKOP * CLKOP_DIV, CLKOSn = VCO / CLKOSn_DIV.
// Phases relative to CLKOP (CPHASE/FPHASE), plus the dynamic steps on CLKOS
// (one PHASESTEP pulse = 1/8 VCO period, PHASEDIR 0 = later, 1 = earlier).
module EHXPLLL #(
    parameter PLLRST_ENA = "DISABLED", INTFB_WAKE = "DISABLED", STDBY_ENABLE = "DISABLED",
    parameter DPHASE_SOURCE = "DISABLED", FEEDBK_PATH = "CLKOP",
    parameter OUTDIVIDER_MUXA = "DIVA", OUTDIVIDER_MUXB = "DIVB",
    parameter OUTDIVIDER_MUXC = "DIVC", OUTDIVIDER_MUXD = "DIVD",
    parameter CLKOP_ENABLE = "ENABLED", CLKOS_ENABLE = "DISABLED",
    parameter CLKOS2_ENABLE = "DISABLED", CLKOS3_ENABLE = "DISABLED",
    parameter integer CLKI_DIV = 1, CLKFB_DIV = 1,
    parameter integer CLKOP_DIV = 8, CLKOS_DIV = 8, CLKOS2_DIV = 8, CLKOS3_DIV = 8,
    parameter integer CLKOP_CPHASE = 0, CLKOP_FPHASE = 0, CLKOS_CPHASE = 0, CLKOS_FPHASE = 0,
    parameter integer CLKOS2_CPHASE = 0, CLKOS2_FPHASE = 0, CLKOS3_CPHASE = 0, CLKOS3_FPHASE = 0
) (
    input  CLKI, CLKFB, RST, STDBY, PLLWAKESYNC,
    input  PHASESEL1, PHASESEL0, PHASEDIR, PHASESTEP, PHASELOADREG,
    input  ENCLKOP, ENCLKOS, ENCLKOS2, ENCLKOS3,
    output CLKOP, CLKOS, CLKOS2, CLKOS3, LOCK, INTLOCK, REFCLK, CLKINTFB
);
    initial if (FEEDBK_PATH != "CLKOP") $display("EHXPLLL sim model: FEEDBK_PATH CLKOP only");
    localparam integer VN = CLKFB_DIV * CLKOP_DIV, VD = CLKI_DIV;
    integer edges = 0, dyn = 0;
    reg lock_r = 0;
    always @(posedge CLKI) begin
        edges = edges + 1;
        if (edges == 100) lock_r = 1;
    end
    always @(negedge PHASESTEP) dyn = PHASEDIR ? dyn - 1 : dyn + 1;
    wire integer ph_op = 0;
    wire integer ph_os = (CLKOS_CPHASE - CLKOP_CPHASE) * 8 + (CLKOS_FPHASE - CLKOP_FPHASE) + dyn;
    wire integer ph_os2 = (CLKOS2_CPHASE - CLKOP_CPHASE) * 8 + (CLKOS2_FPHASE - CLKOP_FPHASE);
    pllsim_out #(.NUM(CLKFB_DIV), .DEN(CLKI_DIV), .VN(VN), .VD(VD)) g_op (.clki(CLKI), .ph8(ph_op), .q(CLKOP));
    pllsim_out #(.NUM(VN), .DEN(VD * CLKOS_DIV), .VN(VN), .VD(VD)) g_os (.clki(CLKI), .ph8(ph_os), .q(CLKOS));
    pllsim_out #(.NUM(VN), .DEN(VD * CLKOS2_DIV), .VN(VN), .VD(VD)) g_os2 (.clki(CLKI), .ph8(ph_os2), .q(CLKOS2));
    assign CLKOS3 = 1'b0, INTLOCK = lock_r, REFCLK = CLKI, CLKINTFB = 1'b0;
    assign LOCK = lock_r;
endmodule

// Q0 = sample at the previous rising edge, Q1 = sample at the falling edge after it.
module IDDRX1F (input D, SCLK, RST, output reg Q0 = 0, output reg Q1 = 0);
    reg r = 0, f = 0;
    always @(posedge SCLK) begin Q0 <= r; Q1 <= f; r <= D; end
    always @(negedge SCLK) f <= D;
endmodule

// D0 in the high half of SCLK, D1 in the low half.
module ODDRX1F (input D0, D1, SCLK, RST, output Q);
    reg a = 0, b = 0;
    always @(posedge SCLK) begin a <= D0; b <= D1; end
    assign Q = SCLK ? a : b;
endmodule

// DP16KD, 16K x 1 mode only (the line buffer). REGMODE_B = "OUTREG" adds the output register.
module DP16KD #(
    parameter integer DATA_WIDTH_A = 18, DATA_WIDTH_B = 18,
    parameter REGMODE_A = "NOREG", REGMODE_B = "NOREG",
    parameter RESETMODE = "SYNC", ASYNC_RESET_RELEASE = "SYNC",
    parameter CSDECODE_A = "0b000", CSDECODE_B = "0b000",
    parameter WRITEMODE_A = "NORMAL", WRITEMODE_B = "NORMAL",
    parameter GSR = "ENABLED"
) (
    input  CLKA, CEA, OCEA, WEA, RSTA, CSA0, CSA1, CSA2, ADA0, ADA1, ADA2, ADA3, ADA4, ADA5, ADA6,
           ADA7, ADA8, ADA9, ADA10, ADA11, ADA12, ADA13, DIA0, DIA1, DIA2, DIA3, DIA4, DIA5, DIA6,
           DIA7, DIA8, DIA9, DIA10, DIA11, DIA12, DIA13, DIA14, DIA15, DIA16, DIA17, CLKB, CEB, OCEB,
           WEB, RSTB, CSB0, CSB1, CSB2, ADB0, ADB1, ADB2, ADB3, ADB4, ADB5, ADB6, ADB7, ADB8, ADB9,
           ADB10, ADB11, ADB12, ADB13, DIB0, DIB1, DIB2, DIB3, DIB4, DIB5, DIB6, DIB7, DIB8, DIB9,
           DIB10, DIB11, DIB12, DIB13, DIB14, DIB15, DIB16, DIB17, 
    output DOB0
);
    reg mem [0:16383];
    reg q = 0, qo = 0;
    integer k;
    initial begin
        if (DATA_WIDTH_A != 1 || DATA_WIDTH_B != 1) $display("DP16KD sim model: 16K x 1 only");
        for (k = 0; k < 16384; k = k + 1) mem[k] = 1'b0;
    end
    wire [13:0] aa = {ADA13, ADA12, ADA11, ADA10, ADA9, ADA8, ADA7, ADA6, ADA5, ADA4, ADA3, ADA2, ADA1, ADA0};
    wire [13:0] ab = {ADB13, ADB12, ADB11, ADB10, ADB9, ADB8, ADB7, ADB6, ADB5, ADB4, ADB3, ADB2, ADB1, ADB0};
    always @(posedge CLKA) if (CEA && WEA) mem[aa] <= DIA0;
    always @(posedge CLKB) if (CEB) q <= mem[ab];
    always @(posedge CLKB) if (OCEB) qo <= q;
    assign DOB0 = (REGMODE_B == "OUTREG") ? qo : q;
endmodule
