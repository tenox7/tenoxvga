// Clock domain crossing helpers.

// 2-flop synchronizer for single bits or quasi-static buses (values that change rarely,
// e.g. control registers). A multi-bit bus can be wrong for one clock while it changes.
module sync2 #(parameter W = 1) (
    input              clk,
    input      [W-1:0] d,
    output     [W-1:0] q
);
    (* async_reg = "true" *) reg [W-1:0] s1 = 0, s2 = 0;
    always @(posedge clk) begin
        s1 <= d;
        s2 <= s1;
    end
    assign q = s2;
endmodule

// A toggle in the source domain becomes a 1-clock pulse in this domain.
module toggle_sync (
    input  clk,
    input  tog,
    output pulse
);
    (* async_reg = "true" *) reg [2:0] s = 0;
    always @(posedge clk) s <= {s[1:0], tog};
    assign pulse = s[2] ^ s[1];
endmodule
