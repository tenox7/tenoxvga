// 60 Hz frame buffer (MODE 3, 4): TT frames (71.6 Hz) in, free-running 60 Hz frames out.
// Capture clock domain. Two frame buffers in the PSRAM, A and B; each TT frame goes into
// the other one.
//
// Writer: each captured picture row (line_buf ring) goes to the PSRAM as 2 bursts of 80 bytes.
// Reader: keeps the next 4 picture rows of the output frame in out_buf (row r in slot r mod 4).
// Buffer choice, once per output frame (at its first line, before picture row 0):
//   - the writer has written >= M rows of its current buffer: read that buffer. The writer
//     is faster than the reader (71.6 > 60 frames per second) and stays ahead: no tearing,
//     lag 0.6..14 ms.
//   - else read the other buffer (the last full frame). The writer comes back to it after a
//     full TT frame (14 ms), when the reader is near the end of it, and the reader
//     finishes first: no tearing, lag about 14 ms.
// So every output frame is one whole TT frame; about 1 in 6 TT frames is not shown.
//
// PSRAM address: {3'b0, buffer, row[9:0], byte[7:0]}: 256 bytes per row, 160 used, so a
// burst never crosses a 1 KB page.
module fb60 #(
    parameter PIC_H = 960,
    parameter M     = 8,
    parameter POR   = 15
) (
    input             clk,
    // captured rows (tt_timing)
    input             row_done,       // row row_y is in the line_buf ring
    input      [10:0] row_y,
    output     [13:0] lb_raddr,       // line_buf read port (same clock)
    input      [15:0] lb_rdata,
    // output side, synchronized into this clock
    input             o_frame,        // next output frame (pulse in the vertical blanking)
    input             o_row,          // the output finished showing one picture row
    // out_buf write port
    output reg        ob_we = 0,
    output reg  [8:0] ob_waddr = 0,   // {slot[1:0], word[6:0]}
    output reg [15:0] ob_wdata = 0,
    // status
    output            ps_ready,
    output reg  [7:0] late = 0,       // rows the output showed before they were fetched
    output reg        rd_buf = 0,     // buffer the output reads now (debug)
    // PSRAM pins
    output            ps_cs_n,
    output            ps_clk,
    output      [3:0] ps_do,
    output      [3:0] ps_oe,
    input       [3:0] ps_di
);
    localparam NW = 40;

    // ------------------------------------------------------------ PSRAM controller
    reg         req = 0, req_wr = 0;
    reg  [22:0] req_addr = 0;
    wire        busy, done, r_valid;
    wire  [5:0] w_idx, r_idx;
    wire [15:0] r_word;
    psram #(.NW(NW), .POR(POR)) u_ps (
        .clk(clk), .ready(ps_ready), .req(req), .wr(req_wr), .addr(req_addr), .busy(busy), .done(done),
        .w_idx(w_idx), .w_data(lb_rdata), .r_valid(r_valid), .r_idx(r_idx), .r_word(r_word),
        .ps_cs_n(ps_cs_n), .ps_clk(ps_clk), .ps_do(ps_do), .ps_oe(ps_oe), .ps_di(ps_di)
    );

    // ------------------------------------------------------------ writer
    // FIFO of captured rows: {buffer, row}
    reg  [10:0] fifo [0:15];
    reg  [3:0]  f_wp = 0, f_rp = 0;
    wire        f_empty = (f_wp == f_rp);
    reg         wbuf = 0;                 // buffer of the TT frame being captured
    always @(posedge clk) if (row_done && ps_ready) begin
        fifo[f_wp] <= {(row_y == 0) ? ~wbuf : wbuf, row_y[9:0]};
        if (row_y == 0) wbuf <= ~wbuf;
        f_wp <= f_wp + 1'b1;
    end
    // FIFO head, registered (f_rp changes only at the end of a burst; the next burst starts
    // at least 4 clocks later, when the PSRAM controller is idle again)
    reg  [10:0] w_head = 0;
    reg         f_any = 0;
    always @(posedge clk) begin w_head <= fifo[f_rp]; f_any <= !f_empty; end
    wire        w_b   = w_head[10];
    wire  [9:0] w_row = w_head[9:0];
    reg         w_half = 0;               // next write burst: half 0 or 1 of the row
    reg  [10:0] rows_done = 0;            // rows of done_buf written (for the buffer choice)
    reg         done_buf = 0;
    assign lb_raddr = {w_row[6:0], 7'd0} + (w_half ? 7'd40 : 7'd0) + w_idx;

    // ------------------------------------------------------------ reader
    reg  [10:0] rd_row = 0;               // next row to fetch
    reg  [10:0] fetched = 0;              // rows in out_buf
    reg  [10:0] cons = 0;                 // rows the output has shown
    reg  [10:0] lim = 4;                  // cons + 4: rows up to lim - 1 may be in out_buf
    reg         r_half = 0;
    reg         r_want = 0;               // registered, same reason as w_head
    always @(posedge clk) r_want <= ps_ready && (rd_row < PIC_H) && (rd_row < lim);

    // ------------------------------------------------------------ arbiter + bursts
    // one burst at a time; the reader goes first (4 rows of slack), the writer has the
    // 128-row ring
    localparam A_IDLE = 0, A_READ = 1, A_WRITE = 2;
    reg [1:0] act = A_IDLE;
    reg       stale = 0;              // read burst from before the frame start: ignore it
    reg       armed = 0;              // a whole frame since the PSRAM got ready: count late rows

    always @(posedge clk) begin
        req   <= 1'b0;
        ob_we <= 1'b0;

        // output frame start: choose the buffer, start again at row 0
        if (o_frame) begin
            rd_buf  <= (rows_done >= M) ? done_buf : ~done_buf;
            rd_row  <= 0;
            fetched <= 0;
            cons    <= 0;
            lim     <= 4;
            r_half  <= 0;
            if (act == A_READ) stale <= 1'b1;
            if (ps_ready) armed <= 1'b1;
        end else if (o_row) begin
            cons <= cons + 1'b1;
            lim  <= lim + 1'b1;
            if (armed && fetched <= cons && late != 8'hff) late <= late + 1'b1;
        end

        // read data into out_buf (only for the burst of the current frame)
        if (r_valid && act == A_READ && !stale) begin
            ob_we    <= 1'b1;
            ob_waddr <= {rd_row[1:0], (r_half ? 7'd40 : 7'd0) + {1'b0, r_idx}};
            ob_wdata <= r_word;
        end

        case (act)
        A_IDLE: if (!busy && !req && ps_ready) begin
            if (r_want && !o_frame) begin
                req <= 1'b1; req_wr <= 1'b0;
                req_addr <= {3'b000, rd_buf, rd_row[9:0], r_half ? 8'd80 : 8'd0};
                act <= A_READ;
            end else if (f_any) begin
                req <= 1'b1; req_wr <= 1'b1;
                req_addr <= {3'b000, w_b, w_row, w_half ? 8'd80 : 8'd0};
                act <= A_WRITE;
            end
        end
        A_READ: if (done) begin
            act   <= A_IDLE;
            stale <= 1'b0;
            if (!o_frame && !stale) begin
                r_half <= ~r_half;
                if (r_half) begin rd_row <= rd_row + 1'b1; fetched <= rd_row + 1'b1; end
            end
        end
        A_WRITE: if (done) begin
            act <= A_IDLE;
            w_half <= ~w_half;
            if (w_half) begin
                f_rp      <= f_rp + 1'b1;
                rows_done <= w_row + 1'b1;
                done_buf  <= w_b;
            end
        end
        endcase
    end
endmodule

