// Line buffer ring: 128 lines x 1280 pixels, 1 bit per pixel, 16-bit words.
// Write side: TT capture clock. Read side: output clock.
// 16 DP16KD block RAMs in 16K x 1 mode, one per word bit. The read port uses the RAM
// output register (REGMODE_B = OUTREG): rdata is valid 2 rclk edges after raddr.
// The 1920x1080 mode needs about 102 lines in flight (see DESIGN.md).
module line_buf (
    input         wclk,
    input         we,
    input  [13:0] waddr,
    input  [15:0] wdata,
    input         rclk,
    input  [13:0] raddr,
    output [15:0] rdata
);
    genvar i;
    generate
        for (i = 0; i < 16; i = i + 1) begin : g_bit
            DP16KD #(
                .DATA_WIDTH_A(1), .DATA_WIDTH_B(1),
                .REGMODE_A("NOREG"), .REGMODE_B("OUTREG"),
                .RESETMODE("SYNC"), .ASYNC_RESET_RELEASE("SYNC"),
                .CSDECODE_A("0b000"), .CSDECODE_B("0b000"),
                .WRITEMODE_A("NORMAL"), .WRITEMODE_B("NORMAL"),
                .GSR("DISABLED")
            ) ram (
                .CLKA(wclk), .CEA(1'b1), .OCEA(1'b1), .WEA(we), .RSTA(1'b0),
                .CSA0(1'b0), .CSA1(1'b0), .CSA2(1'b0),
                .ADA0(waddr[0]), .ADA1(waddr[1]), .ADA2(waddr[2]), .ADA3(waddr[3]), .ADA4(waddr[4]), .ADA5(waddr[5]),
                .ADA6(waddr[6]), .ADA7(waddr[7]), .ADA8(waddr[8]), .ADA9(waddr[9]), .ADA10(waddr[10]), .ADA11(waddr[11]),
                .ADA12(waddr[12]), .ADA13(waddr[13]),
                .DIA0(wdata[i]), .DIA1(1'b0), .DIA2(1'b0), .DIA3(1'b0), .DIA4(1'b0), .DIA5(1'b0),
                .DIA6(1'b0), .DIA7(1'b0), .DIA8(1'b0), .DIA9(1'b0), .DIA10(1'b0), .DIA11(1'b0),
                .DIA12(1'b0), .DIA13(1'b0), .DIA14(1'b0), .DIA15(1'b0), .DIA16(1'b0), .DIA17(1'b0),
                .CLKB(rclk), .CEB(1'b1), .OCEB(1'b1), .WEB(1'b0), .RSTB(1'b0),
                .CSB0(1'b0), .CSB1(1'b0), .CSB2(1'b0),
                .ADB0(raddr[0]), .ADB1(raddr[1]), .ADB2(raddr[2]), .ADB3(raddr[3]), .ADB4(raddr[4]), .ADB5(raddr[5]),
                .ADB6(raddr[6]), .ADB7(raddr[7]), .ADB8(raddr[8]), .ADB9(raddr[9]), .ADB10(raddr[10]), .ADB11(raddr[11]),
                .ADB12(raddr[12]), .ADB13(raddr[13]),
                .DIB0(1'b0), .DIB1(1'b0), .DIB2(1'b0), .DIB3(1'b0), .DIB4(1'b0), .DIB5(1'b0),
                .DIB6(1'b0), .DIB7(1'b0), .DIB8(1'b0), .DIB9(1'b0), .DIB10(1'b0), .DIB11(1'b0),
                .DIB12(1'b0), .DIB13(1'b0), .DIB14(1'b0), .DIB15(1'b0), .DIB16(1'b0), .DIB17(1'b0),
                .DOB0(rdata[i])
            );
        end
    endgenerate
endmodule
