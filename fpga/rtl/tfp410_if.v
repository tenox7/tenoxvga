// TFP410 interface: 24-bit single-edge mode, low-swing inputs, differential IDCK
// (BSEL=1, EDGE=1, DSEL=1, VREF = 0.86 V). FPGA bank 2 runs at 1.8 V, SSTL18.
//
// The picture is 1 bit per pixel, so the board ties TFP410 DATA[n+12] to DATA[n]:
// each of the 12 FPGA pins drives 2 TFP410 inputs. Colour of d[11:0]:
//   B = d[7:0], G = {d[3:0], d[11:8]}, R = d[11:4]  (all 0 = black, all 1 = white).
//
// One fabric register stage first (placed between the logic and the bank 2 pins).
// Timing: data, DE, HS and VS change on the clk rising edge (ODDR with D0 = D1).
// IDCK is clk inverted (ODDR with D0 = 0, D1 = 1), so the IDCK rising edge, where the
// TFP410 latches, is half a pixel after the data edge: the middle of the data eye.
// At 161 MHz this gives 3.1 ns - 0.67 ns setup and hold; the TFP410 needs 1.2 / 1.3 ns.
// The complement pin of IDCK is driven by the SSTL18D_I buffer (see tenoxvga2.lpf).
module tfp410_if (
    input         clk,
    input  [11:0] rgb,
    input         de,
    input         hs,
    input         vs,
    output [11:0] d,
    output        idck,
    output        de_o,
    output        hs_o,
    output        vs_o
);
    reg [11:0] rgb_r = 0;
    reg        de_r = 0, hs_r = 0, vs_r = 0;
    always @(posedge clk) begin
        rgb_r <= rgb; de_r <= de; hs_r <= hs; vs_r <= vs;
    end
    genvar i;
    generate
        for (i = 0; i < 12; i = i + 1) begin : g_d
            ODDRX1F od (.SCLK(clk), .RST(1'b0), .D0(rgb_r[i]), .D1(rgb_r[i]), .Q(d[i]));
        end
    endgenerate
    ODDRX1F oc  (.SCLK(clk), .RST(1'b0), .D0(1'b0), .D1(1'b1), .Q(idck));
    ODDRX1F ode (.SCLK(clk), .RST(1'b0), .D0(de_r), .D1(de_r), .Q(de_o));
    ODDRX1F ohs (.SCLK(clk), .RST(1'b0), .D0(hs_r), .D1(hs_r), .Q(hs_o));
    ODDRX1F ovs (.SCLK(clk), .RST(1'b0), .D0(vs_r), .D1(vs_r), .Q(vs_o));
endmodule
