// Output timing (output pixel clock domain).
//
// The output pixel clock is an exact ratio of the TT pixel clock (ECP5 PLL), and
// H_TOTAL * V_TOTAL is chosen so one output frame = one TT frame exactly. So the
// output stays locked to the TT frame with no frame buffer. Once per TT frame the
// counters are checked against the TT frame start; they are reset only if they drifted
// (lock lost, mode change). vreset sets the lag: out line number at the TT frame start.
//
// The 1280x960 TT picture is shown 1:1 (pixel perfect) at X0,Y0 in the active area,
// black around it. Test pattern when there is no TT signal or when forced.
module out_timing #(
    parameter H_TOTAL = 1792, H_ACTIVE = 1280, H_FP = 32, H_SYNC = 192,
    parameter V_TOTAL = 1004, V_ACTIVE = 960,  V_FP = 3,  V_SYNC = 3,
    parameter X0 = 0, Y0 = 0,
    parameter PIC_W = 1280, PIC_H = 960
) (
    input             clk,
    input             tt_frame,       // TT frame start, 1-clock pulse in this domain
    input      [10:0] vreset,
    input             pattern,        // 1 = show test pattern
    output reg [13:0] raddr = 0,
    input      [15:0] rdata,          // valid 2 clocks after raddr (line_buf)
    output reg        de = 0,
    output reg        hs = 0,
    output reg        vs = 0,
    output reg        pix = 0,
    output reg        aligned = 0,
    output reg        frame_start = 0,   // 1-clock pulse: the active area ended, the next frame comes (60 Hz modes)
    output reg        row_done = 0       // 1-clock pulse: a picture row has been read (60 Hz modes)
);
    reg [11:0] h = 0;
    reg [10:0] v = 0;

    // counters + alignment to the TT frame
    // The tolerance check is pipelined (2 clocks) to keep it off the counter reset path;
    // tt_frame is delayed to match.
    wire h_end = (h == H_TOTAL - 1);
    wire v_end = (v == V_TOTAL - 1);
    reg [10:0] vr_prev = 0;
    reg        t_vr = 0, t_vp = 0, t_hlo = 0, t_hhi = 0;
    reg        in_tol = 0, frame_d1 = 0, frame_d2 = 0;

    always @(posedge clk) begin
        frame_start <= h_end && (v == V_ACTIVE);   // first blank line: time to fetch rows 0..3
        row_done    <= h_end && (v >= Y0) && (v < Y0 + PIC_H);
        vr_prev  <= (vreset == 0) ? V_TOTAL - 1 : vreset - 1'b1;    // vreset is static
        t_vr     <= (v == vreset);
        t_vp     <= (v == vr_prev);
        t_hlo    <= (h <= 12'd2);
        t_hhi    <= (h >= H_TOTAL - 3);
        in_tol   <= (t_vr & t_hlo) | (t_vp & t_hhi);   // (h, v) of 2 clocks ago
        frame_d1 <= tt_frame;
        frame_d2 <= frame_d1;
        if (frame_d2 && !in_tol) begin
            h       <= 12'd3;           // the TT frame start was h = 0, two clocks ago
            v       <= vreset;
            aligned <= 1'b0;
        end else begin
            if (frame_d2) aligned <= 1'b1;
            h <= h_end ? 12'd0 : h + 1'b1;
            if (h_end) v <= v_end ? 11'd0 : v + 1'b1;
        end
    end

    // Pipeline (one register per stage, so the 161 MHz mode meets timing):
    //   1: position in the picture, sync windows   2: RAM address, in-picture, test pattern
    //   3, 4: RAM read + RAM output register       5: RAM data into a fabric register
    //   6: output pixel (16:1 bit select)
    // DE/HS/VS take the same path, so the picture does not move against the syncs.
    reg [11:0] px1 = 0;
    reg [10:0] py1 = 0;
    reg de1 = 0, hs1 = 0, vs1 = 0;
    always @(posedge clk) begin
        px1 <= h - X0;
        py1 <= v - Y0;
        de1 <= (h < H_ACTIVE) && (v < V_ACTIVE);
        hs1 <= (h >= H_ACTIVE + H_FP) && (h < H_ACTIVE + H_FP + H_SYNC);
        vs1 <= (v >= V_ACTIVE + V_FP) && (v < V_ACTIVE + V_FP + V_SYNC);
    end

    wire inpic1 = (px1 < PIC_W) && (py1 < PIC_H);
    reg [15:0] rd5 = 0;
    reg [3:0] b2 = 0, b3 = 0, b4 = 0, b5 = 0;
    reg in2 = 0, in3 = 0, in4 = 0, in5 = 0, pat2 = 0, pat3 = 0, pat4 = 0, pat5 = 0;
    reg de2 = 0, de3 = 0, de4 = 0, de5 = 0, hs2 = 0, hs3 = 0, hs4 = 0, hs5 = 0;
    reg vs2 = 0, vs3 = 0, vs4 = 0, vs5 = 0;
    always @(posedge clk) begin
        raddr <= {py1[6:0], px1[10:4]};
        b2    <= px1[3:0];
        in2   <= inpic1;
        pat2  <= inpic1 & ((px1[4] ^ py1[4]) | (px1 == 0) | (px1 == PIC_W - 1) |
                           (py1 == 0) | (py1 == PIC_H - 1));
        de2 <= de1; hs2 <= hs1; vs2 <= vs1;
        b3 <= b2; in3 <= in2; pat3 <= pat2; de3 <= de2; hs3 <= hs2; vs3 <= vs2;
        b4 <= b3; in4 <= in3; pat4 <= pat3; de4 <= de3; hs4 <= hs3; vs4 <= vs3;
        rd5 <= rdata;
        b5 <= b4; in5 <= in4; pat5 <= pat4; de5 <= de4; hs5 <= hs4; vs5 <= vs4;
        pix <= pattern ? pat5 : (in5 & rd5[b5]);
        de  <= de5;
        hs  <= hs5;
        vs  <= vs5;
    end
endmodule
