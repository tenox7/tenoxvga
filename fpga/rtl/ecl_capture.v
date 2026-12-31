// ECL video capture. VID comes from the SN65LVDS34 (ECL+/ECL- differential -> 3.3 V CMOS).
// clk is the TT pixel clock (genlocked by the Si5351 + RP2040 loop) after the capture PLL,
// whose output phase the RP2040 moves in 45-degree VCO steps (194 ps at VCO 644 MHz).
// IDDRX1F takes 2 samples per pixel, half a pixel apart. When the sample phase is good,
// both samples see the same pixel. 'disagree' marks pixels where they differ: the RP2040
// sweeps the phase, counts disagreements per frame (eye map) and picks the centre.
module ecl_capture (
    input      clk,
    input      pad,        // VID input pin
    input      sel,        // 0: use sample 0, 1: use sample 1
    input      invert,     // video polarity
    output reg pix = 0,
    output reg disagree = 0
);
    wire q0, q1;
    IDDRX1F iddr (.D(pad), .SCLK(clk), .RST(1'b0), .Q0(q0), .Q1(q1));

    always @(posedge clk) begin
        pix      <= (sel ? q1 : q0) ^ invert;
        disagree <= q0 ^ q1;
    end
endmodule
