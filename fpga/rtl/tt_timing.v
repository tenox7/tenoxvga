// TT-HIGH timing, capture side (TT pixel clock domain).
//
// - Counts clocks per line and lines per frame from HSYNC/VSYNC.
// - Opens the active window h_start clocks after the HSYNC leading edge. The window runs
//   for H_ACTIVE clocks even if the next HSYNC comes first: TT-HIGH has a negative front
//   porch (HSYNC starts about 60 pixels before the active line ends). v1 fixed this with
//   a 74AHC123 delay; here it is a counter.
// - Packs 16 pixels per word into the line buffer ring (128 lines).
// - At each frame start: latches measurements and toggles frame_tog.
module tt_timing #(
    parameter H_ACTIVE = 1280,
    parameter V_ACTIVE = 960
) (
    input             clk,
    input             hs,           // synchronized, 1 = sync active
    input             vs,           // synchronized, 1 = sync active
    input             pix,
    input             disagree,
    input             early,        // phase detector (ecl_capture)
    input             late,
    input      [11:0] h_start,      // clocks from HSYNC leading edge to pixel x = 0
    input      [10:0] v_start,      // lines from frame start to line y = 0
    // line buffer write port
    output reg        we = 0,
    output reg [13:0] waddr = 0,    // {y[6:0], x[10:4]}
    output reg [15:0] wdata = 0,    // bit n = pixel x[3:0] = n
    output reg        row_done = 0, // 1-clock pulse with the last word of picture row row_y
    output reg [10:0] row_y = 0,
    // frame start + measurements (stable between frame_tog toggles)
    output reg        frame_tog = 0,
    output reg [11:0] m_line_clks = 0,   // clocks in the last line (want 1792)
    output reg [10:0] m_lines = 0,       // lines in the last frame (want 1004)
    output reg [23:0] m_frame_clks = 0,  // clocks in the last frame (want 1792*1004)
    output reg [19:0] m_disagree = 0,    // sample disagreements in the active window
    output reg [19:0] m_early = 0,       // phase detector counts in the active window
    output reg [19:0] m_late = 0,
    output reg [10:0] m_badlines = 0,    // lines whose length differs from the line before
    output reg [10:0] m_xmin = 0,        // box of lit pixels in the window
    output reg [10:0] m_xmax = 0,
    output reg [10:0] m_ymin = 0,
    output reg [10:0] m_ymax = 0
);
    reg        hs_d = 0, vs_d = 0, vs_pend = 0;
    reg [11:0] hcnt = 0;
    reg [10:0] vcnt = 0;
    reg [23:0] fcnt = 0;
    reg [19:0] dcnt = 0, ecnt = 0, lcnt = 0;
    reg [10:0] bcnt = 0;
    reg [11:0] last_len = 0;
    reg        len_chk = 0;              // 1 clock after HSYNC: compare the 2 last line lengths
    reg [10:0] xmin = 11'h7ff, xmax = 0, ymin = 11'h7ff, ymax = 0;

    // active window run
    // The video path (IDDR + register in ecl_capture) is 1 clock longer than the sync
    // path (2-FF synchronizer), so the window opens at hcnt = h_start - 1. Then h_start
    // is exactly the number of clocks from the HSYNC leading edge to pixel x = 0.
    reg [11:0] h_open = 0;
    reg        run = 0, yact = 0;
    reg [10:0] x = 0, y = 0;
    reg [15:0] acc = 0;

    wire hs_rise = hs & ~hs_d;
    wire vs_rise = vs & ~vs_d;
    wire frame   = hs_rise & (vs_pend | vs_rise);

    always @(posedge clk) begin
        hs_d <= hs;
        vs_d <= vs;
        we   <= 1'b0;
        row_done <= 1'b0;
        fcnt <= fcnt + 1'b1;

        if (vs_rise) vs_pend <= 1'b1;

        // bad lines: the line that just ended differs in length from the one before
        // (counted 1 clock after HSYNC, so the last line of a frame goes to the next frame)
        len_chk <= hs_rise;
        if (len_chk && m_line_clks != last_len && bcnt != 11'h7ff) bcnt <= bcnt + 1'b1;

        // line and frame counters
        if (hs_rise) begin
            hcnt        <= 12'd0;
            m_line_clks <= hcnt + 1'b1;
            last_len    <= m_line_clks;
            if (frame) begin
                vcnt         <= 11'd0;
                vs_pend      <= 1'b0;
                m_lines      <= vcnt + 1'b1;
                m_frame_clks <= fcnt + 1'b1;
                m_disagree   <= dcnt;
                m_early      <= ecnt;
                m_late       <= lcnt;
                m_badlines   <= bcnt;
                ecnt <= 20'd0;
                lcnt <= 20'd0;
                bcnt <= 11'd0;
                m_xmin <= xmin; m_xmax <= xmax; m_ymin <= ymin; m_ymax <= ymax;
                fcnt <= 24'd0;
                dcnt <= 20'd0;
                xmin <= 11'h7ff; xmax <= 11'd0; ymin <= 11'h7ff; ymax <= 11'd0;
                frame_tog <= ~frame_tog;
            end else begin
                vcnt <= vcnt + 1'b1;
            end
        end else begin
            hcnt <= hcnt + 1'b1;
        end

        // active window: starts at h_start in this line, runs H_ACTIVE clocks
        h_open <= h_start - 1'b1;                       // h_start is static
        if (hcnt == h_open && !hs_rise) begin
            run  <= 1'b1;
            x    <= 11'd0;
            y    <= vcnt - v_start;
            yact <= (vcnt >= v_start) && (vcnt < v_start + V_ACTIVE);
        end else if (run) begin
            x <= x + 1'b1;
            if (x == H_ACTIVE - 1) run <= 1'b0;
        end

        if (run && yact) begin
            acc <= {pix, acc[15:1]};
            if (x[3:0] == 4'd15) begin
                we    <= 1'b1;
                wdata <= {pix, acc[15:1]};
                waddr <= {y[6:0], x[10:4]};
            end
            if (x == H_ACTIVE - 1) begin row_done <= 1'b1; row_y <= y; end
            if (disagree) dcnt <= dcnt + 1'b1;
            if (early) ecnt <= ecnt + 1'b1;
            if (late)  lcnt <= lcnt + 1'b1;
            if (pix) begin
                if (x < xmin) xmin <= x;
                if (x > xmax) xmax <= x;
                if (y < ymin) ymin <= y;
                if (y > ymax) ymax <= y;
            end
        end
    end
endmodule
