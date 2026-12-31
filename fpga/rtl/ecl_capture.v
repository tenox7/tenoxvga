// ECL video capture. VID comes from the SN65LVDS34 (ECL+/ECL- differential -> 3.3 V CMOS).
// clk is the TT pixel clock (genlocked by the Si5351 + RP2040 loop) after the capture PLL,
// whose output phase the RP2040 moves in 45-degree VCO steps (194 ps at VCO 644 MHz).
// IDDRX1F takes 2 samples per pixel, half a pixel apart: q0 (data sample) and q1 (edge
// sample, between q0 of this pixel and q0 of the next). 'disagree' marks q0 != q1.
// Phase detector (for the RP2040 genlock loop): at each transition q0(n) != q0(n+1),
// 'early' = q1(n) still shows pixel n, 'late' = q1(n) already shows pixel n+1.
// Locked (early = late): q1 sits on the edges, so q0 sits in the middle of the eye.
// pd_b = 1: use q1 of the next pixel as the edge sample instead (in case Q1 is the earlier
// sample of the IDDR pair; the Lattice documents do not say). The RP2040 finds out.
module ecl_capture (
    input      clk,
    input      pad,        // VID input pin
    input      sel,        // 0: use sample 0, 1: use sample 1
    input      invert,     // video polarity
    input      pd_b,       // phase detector pairing (see above)
    output reg pix = 0,
    output reg disagree = 0,
    output reg early = 0,
    output reg late = 0
);
    reg p0 = 0, p1 = 0;                  // samples of the previous pixel
    wire q0, q1;
    IDDRX1F iddr (.D(pad), .SCLK(clk), .RST(1'b0), .Q0(q0), .Q1(q1));

    always @(posedge clk) begin
        pix      <= (sel ? q1 : q0) ^ invert;
        disagree <= q0 ^ q1;
        p0       <= q0;
        p1       <= q1;
        early    <= (p0 ^ q0) & ~((pd_b ? q1 : p1) ^ p0);
        late     <= (p0 ^ q0) & ~((pd_b ? q1 : p1) ^ q0);
    end
endmodule
