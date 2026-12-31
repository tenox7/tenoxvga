// SPI slave for the RP2040 register interface (SPI mode 0, MSB first).
// Frame (CSN low): 1 byte {W, addr[6:0]} then 4 data bytes (32 bit).
// W=1: write the 32 bits to addr. W=0: the FPGA sends the 32-bit value of addr.
// SCK is oversampled by clk (REFCLK 25 MHz): keep SCK <= 2 MHz.
module spi_regs (
    input             clk,
    input             sck_i,
    input             mosi_i,
    input             csn_i,
    output            miso,
    output reg [6:0]  addr = 0,
    output reg        wr = 0,          // 1-clock pulse, wdata valid
    output reg [31:0] wdata = 0,
    input      [31:0] rdata            // value of addr (combinational is fine)
);
    wire sck, mosi, csn;
    sync2 #(3) s (.clk(clk), .d({sck_i, mosi_i, csn_i}), .q({sck, mosi, csn}));

    reg sck_d = 0;
    reg [5:0]  cnt = 0;
    reg [7:0]  cmd = 0;
    reg [31:0] sin = 0, sout = 0;
    reg        load = 0;
    wire rise = sck & ~sck_d;
    wire fall = ~sck & sck_d;
    assign miso = sout[31];

    always @(posedge clk) begin
        sck_d <= sck;
        wr    <= 1'b0;
        load  <= 1'b0;
        if (load) sout <= rdata;               // addr was set one clock before
        if (csn) begin
            cnt <= 6'd0;
        end else begin
            if (rise) begin
                cnt <= cnt + 1'b1;
                if (cnt < 8) cmd <= {cmd[6:0], mosi};
                else         sin <= {sin[30:0], mosi};
                if (cnt == 7) begin
                    addr <= {cmd[5:0], mosi};
                    load <= 1'b1;
                end
                if (cnt == 39 && cmd[7]) begin
                    wdata <= {sin[30:0], mosi};
                    wr    <= 1'b1;
                end
            end
            if (fall && cnt >= 9) sout <= {sout[30:0], 1'b0};
        end
    end
endmodule
