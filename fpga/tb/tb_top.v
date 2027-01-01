// TenoxVGA v2 top-level simulation (iverilog):  make sim
//
// A TT-HIGH model drives the FPGA pins (ECL video after the receiver, HSYNC, VSYNC,
// pixel clock). The checker samples the TFP410 pins where the TFP410 latches them
// (IDCK rising edge), rebuilds every output frame and compares it pixel by pixel with
// the TT frame that was sent. Also reads registers over SPI like the RP2040 firmware.
//
// FULL = 0 (make sim): MODE 0, a short frame of 64 lines (40 active), about 1 minute.
// FULL = 1 (make sim-full): the real TT frame, 1792 x 1004 (1280 x 960), any MODE.
// The line is always full size: 1792 clocks, HSYNC 192, picture 1280 pixels from clock
// 572, so it ends 60 clocks into the next line (the TT negative front porch).
// The output picture must sit at X0,Y0 of the output mode with black around it.
// PASS = the last frames match with 0 wrong pixels at offset 0,0, no tearing (all lines
// of a frame from the same TT frame), and the registers read back as expected.
`timescale 1ps/1ps
module tb #(parameter integer MODE = 0, FULL = 0);
    localparam real TPIX = 7760.0;              // ps, 128.86 MHz
    localparam integer H_TOTAL = 1792, H_SYNC = 192, H_START = 572, H_ACT = 1280;
    localparam integer V_TOTAL = FULL ? 1004 : 64, V_ACT = FULL ? 960 : 40, V_START = FULL ? 40 : 12;
    localparam integer VS_LEN = 3;
    localparam integer VS_LEAD = 100;           // VSYNC starts this many clocks before HSYNC
    // output mode (top.v table). MODE 3, 4: 60 Hz, PSRAM frame buffer, own output clock;
    // short frames (FULL = 0): 68 output lines of 15.6 us = 1.19 TT frames, as 71.6 / 60 Hz
    localparam integer FB60 = (MODE >= 3), WIDE = (MODE == 2 || MODE == 4);
    localparam integer OH_ACT = WIDE ? 1920 : 1280;
    localparam integer OV_ACT = !FULL ? V_ACT : (MODE == 0) ? 960 : WIDE ? 1080 : 1024;
    localparam integer X0 = WIDE ? 320 : 0, Y0 = (!FULL || MODE == 0) ? 0 : WIDE ? 60 : 32;
    localparam integer SIM_VT = FB60 ? 68 : V_TOTAL;
    localparam real    TOUT = (MODE == 3) ? 9259.259 : 6734.007;    // ps, 108 / 148.5 MHz
    localparam integer N_FRAMES = FB60 ? (FULL ? 4 : 12) : (FULL ? 3 : 6);  // output frames to check
    localparam integer N_GOOD = FB60 ? (FULL ? 3 : 9) : (FULL ? 2 : 3);    // last frames that must be perfect
    localparam integer SEARCH_STEP = FULL ? 32 : 1;   // rows used in the offset search
    localparam real TSPI = 500000.0;            // ps, SPI half period (1 MHz)

    // ------------------------------------------------------------ clocks
    reg ttclk = 0, refclk = 0, oclk = 0;
    always #(TPIX / 2) ttclk = ~ttclk;
    always #(TOUT / 2) oclk = ~oclk;            // 60 Hz modes: Si5351 CLK2 from PLL B
    always #20000 refclk = ~refclk;             // 25 MHz

    // ------------------------------------------------------------ TT model
    // pixel value: a hash of frame, line, column (changes every frame)
    function automatic pixval(input integer f, input integer y, input integer x);
        reg [31:0] h;
        begin
            h = x * 32'd2654435761 ^ y * 32'd40503 ^ f * 32'd2246822519;
            h = h ^ (h >> 15);
            h = h * 32'd2246822519;
            pixval = h[17] ^ h[9];
        end
    endfunction

    integer tc = 0;                              // TT clocks since start
    reg vid = 0, hs_n = 1, vs_n = 1;
    integer g, c, l, f, x, y, pv;
    realtime t_y0 = 0;                           // when TT line y=0, pixel 0 went out
    realtime t_y0f [0:7];                        // same, per TT frame (frame mod 8)
    always @(posedge ttclk) begin
        g = tc / H_TOTAL;                        // global line number
        c = tc % H_TOTAL;                        // clock in the line
        // which line's picture is on the wire now (the picture runs into the next line)
        if (c >= H_START) begin x = c - H_START; l = g; end
        else begin x = c + H_TOTAL - H_START; l = g - 1; end
        f = l / V_TOTAL;
        y = (l % V_TOTAL) - V_START;
        pv = (l >= 0 && x < H_ACT && y >= 0 && y < V_ACT) ? pixval(f, y, x) : 0;
        // launched 5 ns after the clock edge (TT shifter + ECL receiver delay)
        if (l >= 0 && x == 0 && y == 0) begin t_y0 = $realtime + 5000; t_y0f[f % 8] = t_y0; end
        vid  <= #5000 pv[0];
        hs_n <= #5000 !(c < H_SYNC);                                     // active low
        vs_n <= #5000 !((((tc + VS_LEAD) / H_TOTAL) % V_TOTAL) < VS_LEN); // active low
        tc = tc + 1;
    end

    // ------------------------------------------------------------ DUT
    reg  sck = 0, mosi = 0, csn = 1;
    wire miso, irq, idck, de, hs, vs, led;
    wire [11:0] d;
    wire [3:0] ps_d;
    wire ps_clk, ps_cs;
    // GATE: the synthesized netlist (tb/gate_sim.sh); its parameters are set at synthesis
`ifdef GATE
    top dut (
`else
    top #(
        .MODE(MODE), .TT_V_ACTIVE(V_ACT), .H_START_DEF(H_START), .V_START_DEF(V_START),
        .SIM_V_TOTAL(FULL ? 0 : SIM_VT), .SIM_V_ACTIVE(FULL ? 0 : V_ACT),
        .TT_PRESENT_WIN(12), .TT_PRESENT_MIN(4), .PS_POR(FULL ? 15 : 10)
    ) dut (
`endif
        .vid(vid), .hs_in(hs_n), .vs_in(vs_n), .pixclk_a(ttclk), .pixclk_b(FB60 ? oclk : ttclk), .refclk(refclk),
        .reg_sck(sck), .reg_mosi(mosi), .reg_csn(csn), .reg_miso(miso), .fpga_irq(irq),
        .tfp_d(d), .tfp_idck(idck), .tfp_de(de), .tfp_hs(hs), .tfp_vs(vs), .fpga_led(led),
        .vga_r(), .vga_g(), .vga_b(), .vga_hs(), .vga_vs(), .ps_clk(ps_clk), .ps_cs(ps_cs), .ps_d(ps_d)
    );
    psram_model #(.TPU(FULL ? 150.0e6 : 5.0e6)) u_psram (.ce_n(ps_cs), .sck(ps_clk), .sio(ps_d));

    // ------------------------------------------------------------ checker
    reg obuf [0:V_ACT * H_ACT - 1];
    integer oline = -1, ox = 0, exp_f = 0, nframes = 0, ngood = 0, bad_bus = 0, border = 0;
    integer line_len_err = 0, dx, dy, k, m, best, bdx, bdy, m0, cf, m1;
    realtime lag = 0, t_o0 = 0;
    reg de_d = 0, vs_d = 0;

    function automatic integer count_bad(input integer ef, input integer ddx, input integer ddy,
                                         input integer step);
        integer yy, xx, n, sx, sy;
        begin
            n = 0;
            for (yy = 0; yy < V_ACT; yy = yy + step)
                for (xx = 0; xx < H_ACT; xx = xx + 1) begin
                    sx = xx + ddx; sy = yy + ddy;
                    if (sx >= 0 && sx < H_ACT && sy >= 0 && sy < V_ACT)
                        if (obuf[yy * H_ACT + xx] !== pixval(ef, sy, sx)) n = n + 1;
                end
            count_bad = n;
        end
    endfunction

    task check_frame;
        begin
            if (FB60) begin                      // the frame buffer shows a whole recent TT frame
                cf = exp_f; m0 = count_bad(exp_f, 0, 0, 1);
                for (k = 1; k <= 2; k = k + 1)
                    if (m0 != 0 && exp_f - k >= 0) begin
                        m1 = count_bad(exp_f - k, 0, 0, 1);
                        if (m1 < m0) begin m0 = m1; cf = exp_f - k; end
                    end
                exp_f = cf;
                lag = t_o0 - t_y0f[cf % 8];
            end else
            m0 = count_bad(exp_f, 0, 0, 1);
            best = m0; bdx = 0; bdy = 0;
            if (m0 != 0)
                for (dy = -2; dy <= 2; dy = dy + 1)
                    for (dx = -8; dx <= 8; dx = dx + 1) begin
                        m = count_bad(exp_f, dx, dy, SEARCH_STEP);
                        if (m < best) begin best = m; bdx = dx; bdy = dy; end
                    end
            nframes = nframes + 1;
            if (m0 == 0 && border == 0) ngood = ngood + 1; else ngood = 0;
            $display("[%0t ns] output frame %0d (TT frame %0d): %0d wrong pixels at 0,0, %0d lit outside the picture; best %0d at dx=%0d dy=%0d; row 0 lag %0.2f us = %0.2f TT lines",
                     $time / 1000, nframes, exp_f, m0, border, best, bdx, bdy, lag / 1.0e6, lag / (TPIX * H_TOTAL));
            border = 0;
        end
    endtask

    always @(posedge idck) begin                 // where the TFP410 latches
        if (d !== 12'h000 && d !== 12'hfff) bad_bus = bad_bus + 1;
        if (vs && !vs_d) begin
            if (oline == OV_ACT - 1) check_frame;
            oline = -1;
            border = 0;                          // count per frame (also drops the start-up lines)
        end
        if (de && !de_d) begin
            oline = oline + 1; ox = 0;
            if (oline == Y0) begin
                exp_f = (tc / H_TOTAL) / V_TOTAL;      // TT frame on the wire now
                lag = $realtime - t_y0;                // TT pixel 0,0 in -> out at the TFP410
                t_o0 = $realtime;
            end
        end
        if (!de && de_d && oline >= 0 && ox != OH_ACT && nframes > 0)  // first lines: before lock
            line_len_err = line_len_err + 1;
        if (de && oline >= 0) begin
            if (oline >= Y0 && oline < Y0 + V_ACT && ox >= X0 && ox < X0 + H_ACT)
                obuf[(oline - Y0) * H_ACT + ox - X0] = d[0];
            else if (d[0] !== 1'b0) border = border + 1;
        end
        if (de) ox = ox + 1;
        de_d = de; vs_d = vs;
    end

    // ------------------------------------------------------------ SPI (RP2040 side)
    reg [31:0] rd;
    task spi(input [7:0] cmd, input [31:0] wd);
        integer i;
        begin
            csn = 0; #(TSPI);
            for (i = 0; i < 40; i = i + 1) begin
                mosi = (i < 8) ? cmd[7 - i] : wd[39 - i];
                #(TSPI); sck = 1;
                if (i >= 8) rd = {rd[30:0], miso};
                #(TSPI); sck = 0;
            end
            #(TSPI); csn = 1; #(TSPI);
        end
    endtask

    integer fails = 0, nf0 = 0;
    task expect_reg(input [6:0] a, input [31:0] want, input [31:0] mask);
        begin
            spi({1'b0, a}, 0);
            if ((rd & mask) !== (want & mask)) begin
                $display("FAIL reg 0x%02h = 0x%08h, want 0x%08h (mask 0x%08h)", a, rd, want, mask);
                fails = fails + 1;
            end else $display("reg 0x%02h = 0x%08h OK", a, rd);
        end
    endtask

    initial begin
        wait (nframes >= 2);
        expect_reg(7'h00, 32'h54564132, 32'hffffffff);      // ID "TVA2"
        if (FB60)   // locks, TT present, 1792x1004, PSRAM ready; not aligned (free-running output)
            expect_reg(7'h01, FULL ? 32'h37 : 32'h27, FULL ? 32'h3f : 32'h2f);
        else        // locks, TT present, aligned, 1792x1004
            expect_reg(7'h01, FULL ? 32'h1f : 32'h0f, FULL ? 32'h1f : 32'h0f);
        expect_reg(7'h16, FB60 ? 32'h0003 : 32'h0000, 32'hff03);   // 60 Hz: PSRAM ready, 0 late rows
        expect_reg(7'h02, H_TOTAL, 32'hffffffff);           // TT clocks per line
        expect_reg(7'h03, V_TOTAL, 32'hffffffff);           // TT lines per frame
        expect_reg(7'h04, H_TOTAL * V_TOTAL, 32'hffffffff); // TT clocks per frame
        expect_reg(7'h0C, 0, 32'hffffffff);                 // bad lines (sync sampled on its edge)
        // phase detector: data changes 5 ns after the TT clock edge, so the edge sample
        // (falling edge, 3.9 ns) still sees the old pixel at every transition: all 'early'
        expect_reg(7'h0B, 0, 32'hffffffff);                 // late
        spi({1'b0, 7'h0A}, 0);
        if (rd == 0) begin $display("FAIL reg 0x0a (early) = 0"); fails = fails + 1; end
        else $display("reg 0x0a = %0d (early) OK", rd);
        spi({1'b0, 7'h06}, 0);
        $display("reg 0x06 = %0d (disagreements: 0 = both samples in the same pixel)", rd);
        spi({1'b1, 7'h12}, V_START);                        // write v_start, read back
        expect_reg(7'h12, V_START, 32'hffffffff);
        if (!FULL) begin                                    // pairing B: the edge sample is one pixel later.
            // Wrong pairing here: the middle sample is at the next edge, so early and late mix.
            spi({1'b1, 7'h10}, 32'h80);
            nf0 = nframes; wait (nframes >= nf0 + 3);  // 1 mixed TT frame, then a clean one
            spi({1'b0, 7'h0B}, 0);
            if (rd == 0) begin $display("FAIL reg 0x0b (late, pairing B) = 0"); fails = fails + 1; end
            else $display("reg 0x0b = %0d (late, pairing B) OK", rd);
            spi({1'b1, 7'h10}, 32'h00);
        end
    end

    initial begin
        $display("TenoxVGA v2 sim: TT %0dx%0d in a %0dx%0d frame, output MODE %0d (%0dx%0d, picture at %0d,%0d)",
                 H_ACT, V_ACT, H_TOTAL, V_TOTAL, MODE, OH_ACT, OV_ACT, X0, Y0);
        fork
            wait (nframes >= N_FRAMES);
            #(FB60 ? (FULL ? 100.0e9 : 20.0e9) : (FULL ? 80.0e9 : 12.0e9));   // time limit
        join_any
        #(100.0e6);                                         // let the SPI reads finish
        if (nframes < N_FRAMES) begin $display("FAIL: only %0d output frames", nframes); fails = fails + 1; end
        if (ngood < N_GOOD) begin $display("FAIL: last %0d frames not all perfect", N_GOOD); fails = fails + 1; end
        if (bad_bus) begin $display("FAIL: %0d samples with TFP data bits not all equal", bad_bus); fails = fails + 1; end
        if (line_len_err) begin $display("FAIL: %0d DE lines not %0d pixels", line_len_err, OH_ACT); fails = fails + 1; end
        if (u_psram.errors) begin $display("FAIL: %0d PSRAM timing errors", u_psram.errors); fails = fails + 1; end
        if (FB60) $display("PSRAM bursts: %0d", u_psram.bursts);
        if (fails) $display("RESULT: FAIL");
        else $display("RESULT: PASS (pixel perfect, last %0d frames)", ngood);
        $finish;
    end
endmodule
