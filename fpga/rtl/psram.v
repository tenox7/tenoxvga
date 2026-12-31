// APS6404L QSPI PSRAM controller (60 Hz modes), QPI mode, burst of NW 16-bit words.
//
// SCK = clk / 2 (64.4 MHz at 128.86 MHz; linear burst limit 84 MHz). Data out changes on
// the SCK falling edge, the PSRAM samples on the rising edge. Read data comes tACLK
// (2..5.5 ns) after an SCK falling edge and is held tKOH (1.5 ns) after the next one; it
// is sampled at the next falling edge (one SCK period, 15.5 ns, after launch), so the
// pin and board delays (out + in) may be up to about 9 ns.
//
// Start-up: 150 us with CE# high (tPU), QPI reset (in case the PSRAM is still in QPI
// mode from an earlier FPGA load), SPI reset, Enter Quad Mode (0x35).
// Burst: write 0x38 + 24-bit address + data; read 0xEB + address + 6 wait cycles + data.
// One burst of 40 words = 2.7 us with CE# low (limit tCEM: 4 us, extended grade).
// Word order: nibbles [15:12], [11:8], [7:4], [3:0] (bytes high first).
module psram #(
    parameter NW     = 40,          // words per burst
    parameter POR    = 15           // start-up wait: 2^POR clocks (254 us)
) (
    input             clk,
    output reg        ready = 0,    // start-up done
    input             req,          // start a burst (when ready and !busy)
    input             wr,           // 1 = write, 0 = read
    input      [22:0] addr,         // byte address
    output            busy,
    output reg        done = 0,     // 1-clock pulse at the end of a burst
    // write data: the word w_idx must be on w_data 3 clocks after w_idx changes
    output reg  [5:0] w_idx = 0,
    input      [15:0] w_data,
    // read data: one pulse per word
    output reg        r_valid = 0,
    output reg  [5:0] r_idx = 0,
    output reg [15:0] r_word = 0,
    // pins
    output reg        ps_cs_n = 1,
    output reg        ps_clk = 0,
    output reg  [3:0] ps_do = 0,
    output reg  [3:0] ps_oe = 0,
    input       [3:0] ps_di
);
    localparam NWR = 8 + 4 * NW;          // write: cmd 2 + address 6 + data
    localparam NRD = 14 + 4 * NW;         // read: cmd 2 + address 6 + wait 6 + data

    localparam S_POR = 0, S_INIT = 1, S_IDLE = 2, S_RUN = 3, S_END = 4, S_GAP = 5;
    reg [2:0]  st = S_POR;
    reg [POR:0] por = 0;
    reg [2:0]  step = 0;                  // start-up command number
    reg        quad = 0;                  // this burst: QPI (4 lines) or SPI (1 line)
    reg        rd = 0;                    // this burst is a read
    reg [8:0]  c = 0;                     // SCK cycle in the burst
    reg [8:0]  c1 = 1;                    // c + 1
    reg [5:0]  r_cnt = 0;                 // read words done
    // what the next falling edge does, set one clock before it (at the rising edge)
    reg [3:0]  p_nib = 0;
    reg        p_more = 0, p_last = 0, p_oeoff = 0, p_wfirst = 0, p_wnext = 0, p_rd = 0, p_rword = 0;
    reg [8:0]  n = 0;                     // SCK cycles in the burst
    reg        ph = 0;                    // 0: next edge raises SCK, 1: next edge lowers SCK
    reg [7:0]  cmd = 0;
    reg [22:0] a = 0;
    reg [15:0] wcur = 0, wnext = 0, racc = 0;
    reg [7:0]  gap = 0;
    assign busy = (st != S_IDLE);

    // nibble (QPI) or bit (SPI, on D0) for SCK cycle k
    function [3:0] nib(input [8:0] k);
        begin
            if (!quad) nib = {3'b000, cmd[7 - k[2:0]]};
            else if (k < 2) nib = k[0] ? cmd[3:0] : cmd[7:4];
            else if (k < 8) begin
                case (k)
                    2: nib = {1'b0, a[22:20]};
                    3: nib = a[19:16];
                    4: nib = a[15:12];
                    5: nib = a[11:8];
                    6: nib = a[7:4];
                    default: nib = a[3:0];
                endcase
            end else begin
                case (k[1:0])                   // data: nibble k - 8 (8 = 0 mod 4)
                    0: nib = wnext[15:12];      // wcur takes wnext at the edge that sends it
                    1: nib = wcur[11:8];
                    2: nib = wcur[7:4];
                    default: nib = wcur[3:0];
                endcase
            end
        end
    endfunction

    task start(input [7:0] code, input q, input r, input [8:0] cycles);
        begin
            cmd <= code; quad <= q; rd <= r; n <= cycles;
            c <= 0; c1 <= 1; ph <= 0; r_cnt <= 0;
            st <= S_RUN;
        end
    endtask

    always @(posedge clk) begin
        done    <= 1'b0;
        r_valid <= 1'b0;
        case (st)
        S_POR: begin                              // tPU: CE# high, CLK low
            ps_cs_n <= 1'b1; ps_clk <= 1'b0; ps_oe <= 4'h0;
            por <= por + 1'b1;
            if (por[POR]) begin st <= S_INIT; step <= 0; end
        end
        S_INIT: begin
            // the first SCK cycle's data must be on the pins with CE# low, 1 clock before SCK rises
            case (step)
            0: begin start(8'h66, 1, 0, 2); ps_do <= 4'h6; ps_oe <= 4'hf; end   // QPI reset enable
            1: begin start(8'h99, 1, 0, 2); ps_do <= 4'h9; ps_oe <= 4'hf; end   // QPI reset
            2: begin start(8'h66, 0, 0, 8); ps_do <= 4'h0; ps_oe <= 4'h1; end   // SPI reset enable
            3: begin start(8'h99, 0, 0, 8); ps_do <= 4'h1; ps_oe <= 4'h1; end   // SPI reset
            4: begin start(8'h35, 0, 0, 8); ps_do <= 4'h0; ps_oe <= 4'h1; end   // enter quad mode
            default: begin st <= S_IDLE; ready <= 1'b1; end
            endcase
            if (step < 5) begin ps_cs_n <= 1'b0; step <= step + 1'b1; end
        end
        S_IDLE: begin
            if (req) begin
                a <= addr;
                w_idx <= 0;
                if (wr) begin start(8'h38, 1, 0, NWR); ps_do <= 4'h3; end
                else    begin start(8'hEB, 1, 1, NRD); ps_do <= 4'hE; end
                ps_oe <= 4'hf;
                ps_cs_n <= 1'b0;
            end
        end
        S_RUN: begin
            if (!ph) begin
                ps_clk <= 1'b1;                   // rising edge: the PSRAM takes ps_do
                ph <= 1'b1;
                // plan the falling edge at the end of cycle c (8 = 0 mod 4, 14 = 2 mod 4)
                p_nib    <= nib(c1);
                p_more   <= (c1 != n);
                p_last   <= (c1 == n);
                p_oeoff  <= rd && (c1 == 8);                        // wait cycles: let go
                // write data words: word k goes out in cycles 8+4k .. 11+4k
                p_wfirst <= quad && !rd && (c1 >= 8) && (c1[1:0] == 2'd0);
                p_wnext  <= quad && !rd && (c[1:0] == 2'd2) && (c == 2 || c >= 8);
                // read data: nibble k of the data was launched at the falling edge of
                // cycle 13+k; sample it at the falling edge of cycle 14+k
                p_rd     <= rd && (c >= 14);
                p_rword  <= rd && (c >= 14) && (c[1:0] == 2'd1);
            end else begin
                ps_clk <= 1'b0;                   // falling edge: next data out, read data in
                ph <= 1'b0;
                c  <= c1;
                c1 <= c1 + 1'b1;
                if (p_wfirst) begin                // first nibble of a word: fetch the next word
                    wcur  <= wnext;
                    w_idx <= w_idx + 1'b1;
                end
                if (p_wnext) wnext <= w_data;     // word 0 at c = 2, then 6 clocks after w_idx
                if (p_more) begin
                    ps_do <= p_nib;
                    if (p_oeoff) ps_oe <= 4'h0;
                end
                if (p_rd) begin
                    racc <= {racc[11:0], ps_di};
                    if (p_rword) begin
                        r_valid <= 1'b1;
                        r_word  <= {racc[11:0], ps_di};
                        r_idx   <= r_cnt;
                        r_cnt   <= r_cnt + 1'b1;
                    end
                end
                if (p_last) st <= S_END;
            end
        end
        S_END: begin                              // CE# high (tCHD >= 3 ns after the last rise)
            ps_cs_n <= 1'b1;
            ps_oe   <= 4'h0;
            gap     <= ready ? 8'd3 : 8'd200;     // tCPH 18 ns; after the SPI reset: tRST
            st      <= S_GAP;
            if (ready) done <= 1'b1;
        end
        S_GAP: begin
            gap <= gap - 1'b1;
            if (gap == 0) st <= ready ? S_IDLE : S_INIT;
        end
        endcase
    end
endmodule
