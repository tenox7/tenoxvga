// TenoxVGA v2 FPGA top (Lattice ECP5 LFE5U-25F-6TG144C).
//
// TT ECL video -> capture (TT pixel clock) -> 128-line ring buffer -> output timing
// (exact-ratio output clock) -> TFP410 -> HDMI. Frame-locked, no frame buffer.
//
// Clocks:
//   pixclk_a  Si5351 CLK0, TT pixel clock 128.86 MHz (genlocked by the RP2040) -> capture PLL
//   pixclk_b  Si5351 CLK2, same frequency (modes 3, 4: 108 / 148.5 MHz, PLL B) -> output PLL
//   refclk    Si5351 CLK1, 25 MHz crystal pass-through                        -> SPI, measurements
//
// MODE (one bitstream per mode, the RP2040 loads the one it needs):
//   0  1280x960  @ 71.6 Hz, 128.860 MHz, 1792x1004 total  (TT native timing, about 2 lines lag)
//   1  1280x1024 @ 71.6 Hz, 132.887 MHz, 1757x1056 total  (x33/32, picture at Y0=32;
//      inside the 1280x1024 @ 75 Hz limits: 135 MHz, 80 kHz)
//   2  1920x1080 @ 71.6 Hz, 161.075 MHz, 2008x1120 total  (x5/4, picture at 320,60)
//   3  1280x1024 @ 60 Hz,   108.000 MHz, 1688x1066 total  (VESA DMT, picture at Y0=32)
//   4  1920x1080 @ 60 Hz,   148.500 MHz, 2200x1125 total  (CEA-861, picture at 320,60)
//   Modes 3 and 4 are for monitors that reject 71.6 Hz: PSRAM frame buffer (fb60.v), free-running
//   output clock (Si5351 CLK2 from its PLL B), lag 0.6..16 ms, about 1 in 6 TT frames not shown.
//
// Register map (SPI, see spi_regs.v):
//   0x00 R  ID "TVA2"
//   0x01 R  status: [0] capture PLL lock [1] output PLL lock [2] TT HSYNC present
//           [3] output aligned to TT frame [4] TT timing = 1792 x 1004
//   0x02 R  TT clocks per line        0x03 R  TT lines per frame
//   0x04 R  TT clocks per frame (genlock loop input: target 1792*1004 = 1799168)
//   0x05 R  REFCLK clocks per 64 TT lines (coarse TT line rate before lock)
//   0x06 R  sample disagreements per frame (eye quality)
//   0x07 R  lit-pixel box x: [26:16] xmax, [10:0] xmin   0x08 R  same for y
//   0x09 R  frame counter
//   0x0A R  phase detector 'early' count per frame   0x0B R  'late' count per frame
//           (genlock: early = late when the data sample is in the middle of the eye)
//   0x0C R  bad lines per frame (line length changed: HSYNC sampled on its edge)
//   0x10 RW control: [0] force test pattern [1] invert video [2] sample select
//           [3] HSYNC active high [4] VSYNC active high [5] IRQ enable
//           [6] sample HSYNC/VSYNC on the falling clock edge (use when 0x0C > 0)
//           [7] phase detector pairing B (edge sample = q1 of the next pixel)
//   0x11 RW h_start (clocks from HSYNC edge to x=0)   0x12 RW v_start (lines to y=0)
//   0x13 RW vreset (output line number at TT frame start; sets the lag, see DESIGN.md)
//   0x14 W  phase step: each write moves the capture clock one 45-degree VCO step,
//           [0] = 1 advance, 0 = delay.  R: signed step count
//   0x15 R  build MODE
//   0x16 R  60 Hz frame buffer: [0] this is a 60 Hz mode [1] PSRAM ready [2] buffer read now
//           [15:8] late rows (shown before they were read from the PSRAM; want 0)
//   0x01 status [5]: PSRAM ready (60 Hz modes)
module top #(
    parameter MODE    = 0,
    // TT input geometry and defaults (calibrated at run time by the RP2040)
    parameter TT_V_ACTIVE = 960,
    parameter H_START_DEF = 572,
    parameter V_START_DEF = 40,
    // 0 = use the MODE table; non-zero overrides the vertical output timing (simulation)
    parameter SIM_V_TOTAL = 0,
    parameter SIM_V_ACTIVE = 0,
    // TT present = more than TT_PRESENT_MIN HSYNC edges per 2^TT_PRESENT_WIN refclk clocks
    parameter TT_PRESENT_WIN = 18,
    parameter TT_PRESENT_MIN = 512,
    // PSRAM start-up wait, 2^PS_POR capture clocks (254 us; shorter in simulation)
    parameter PS_POR = 15
) (
    input         vid,
    input         hs_in,
    input         vs_in,
    input         pixclk_a,
    input         pixclk_b,
    input         refclk,
    input         reg_sck,
    input         reg_mosi,
    input         reg_csn,
    output        reg_miso,
    output        fpga_irq,
    output [11:0] tfp_d,
    output        tfp_idck,
    output        tfp_de,
    output        tfp_hs,
    output        tfp_vs,
    output        fpga_led,
    output reg    vga_r = 0,
    output reg    vga_g = 0,
    output reg    vga_b = 0,
    output reg    vga_hs = 0,
    output reg    vga_vs = 0,
    output        ps_clk,
    output        ps_cs,
    inout  [3:0]  ps_d
);
    // ---------------------------------------------------------------- output mode table
    localparam FB60      = (MODE >= 3);
    localparam WIDE      = (MODE == 2) || (MODE == 4);
    localparam OH_TOTAL  = (MODE == 0) ? 1792 : (MODE == 1) ? 1757 : (MODE == 2) ? 2008 : (MODE == 3) ? 1688 : 2200;
    localparam OH_ACTIVE = WIDE ? 1920 : 1280;
    localparam OH_FP     = (MODE == 0) ? 32 : (MODE == 3) ? 48 : (MODE == 4) ? 88 : 16;
    localparam OH_SYNC   = (MODE == 0) ? 192 : (MODE == 1) ? 144 : (MODE == 2) ? 32 : (MODE == 3) ? 112 : 44;
    localparam OV_TOTAL  = SIM_V_TOTAL  ? SIM_V_TOTAL  :
                           (MODE == 0) ? 1004 : (MODE == 1) ? 1056 : (MODE == 2) ? 1120 : (MODE == 3) ? 1066 : 1125;
    localparam OV_ACTIVE = SIM_V_ACTIVE ? SIM_V_ACTIVE : (MODE == 0) ? 960 : WIDE ? 1080 : 1024;
    localparam OV_FP     = (MODE == 3) ? 1 : (MODE == 4) ? 4 : 3;
    localparam OV_SYNC   = WIDE ? 5 : 3;
    localparam OX0       = WIDE ? 320 : 0;
    localparam OY0       = (SIM_V_ACTIVE || MODE == 0) ? 0 : WIDE ? 60 : 32;
    // lag: output line at TT frame start, for v_start = V_START_DEF (DESIGN.md section 8)
    localparam VRESET_DEF = (MODE == 0) ? OV_TOTAL - (V_START_DEF + 2) :
                            (MODE == 1) ? OV_TOTAL - 62 : (MODE == 2) ? OV_TOTAL - 98 : 0;

    // ---------------------------------------------------------------- clocks
    wire clk_cap, clk_cap_fb, cap_lock;
    wire clk_out, out_lock;
    wire phasedir, phasestep;

    pll_cap u_pll_cap (
        .clkin(pixclk_a), .clkout0(clk_cap_fb), .clkout1(clk_cap), .locked(cap_lock),
        .phasesel(2'd1), .phasedir(phasedir), .phasestep(phasestep), .phaseloadreg(1'b0)
    );
    generate
        if (MODE == 0) begin : g_pll
            pll_out_native p (.clkin(pixclk_b), .clkout0(clk_out), .clkout1(), .locked(out_lock));
        end else if (MODE == 1) begin : g_pll
            pll_out_1024 p (.clkin(pixclk_b), .clkout0(clk_out), .clkout1(), .locked(out_lock));
        end else if (MODE == 2) begin : g_pll
            pll_out_1080 p (.clkin(pixclk_b), .clkout0(clk_out), .clkout1(), .locked(out_lock));
        end else if (MODE == 3) begin : g_pll
            pll_out_108 p (.clkin(pixclk_b), .clkout0(clk_out), .clkout1(), .locked(out_lock));
        end else begin : g_pll
            pll_out_148 p (.clkin(pixclk_b), .clkout0(clk_out), .clkout1(), .locked(out_lock));
        end
    endgenerate

    // ---------------------------------------------------------------- registers (refclk)
    reg  [31:0] ctrl = 32'h0;
    reg  [11:0] h_start = H_START_DEF;
    reg  [10:0] v_start = V_START_DEF;
    reg  [10:0] vreset  = VRESET_DEF;
    reg  [15:0] phase_pos = 0;
    wire [6:0]  r_addr;
    wire        r_wr;
    wire [31:0] r_wdata;
    reg  [31:0] r_rdata;

    // TT measurements, copied into the refclk domain once per frame
    wire        frame_tog;
    wire [11:0] m_line_clks;
    wire [10:0] m_lines, m_xmin, m_xmax, m_ymin, m_ymax;
    wire [23:0] m_frame_clks;
    wire [19:0] m_disagree, m_early, m_late;
    wire [10:0] m_badlines;
    reg  [11:0] s_line_clks = 0;
    reg  [10:0] s_lines = 0, s_xmin = 0, s_xmax = 0, s_ymin = 0, s_ymax = 0;
    reg  [23:0] s_frame_clks = 0;
    reg  [19:0] s_disagree = 0, s_early = 0, s_late = 0;
    reg  [10:0] s_badlines = 0;
    reg  [15:0] s_frames = 0;
    reg         irq_tog = 0;
    wire        frame_r;
    toggle_sync u_fr (.clk(refclk), .tog(frame_tog), .pulse(frame_r));
    always @(posedge refclk) if (frame_r) begin
        s_line_clks <= m_line_clks; s_lines <= m_lines; s_frame_clks <= m_frame_clks;
        s_disagree <= m_disagree;
        s_early <= m_early; s_late <= m_late; s_badlines <= m_badlines;
        s_xmin <= m_xmin; s_xmax <= m_xmax; s_ymin <= m_ymin; s_ymax <= m_ymax;
        s_frames <= s_frames + 1'b1;
        irq_tog <= ~irq_tog;
    end

    // TT presence and line rate from the raw HSYNC pin (no PLL needed)
    wire hs_r;
    sync2 u_hsr (.clk(refclk), .d(hs_in), .q(hs_r));
    reg        hs_r_d = 0;
    reg [TT_PRESENT_WIN-1:0] win = 0;
    reg [10:0] edges = 0;
    reg        tt_present = 0;
    reg [5:0]  lcnt = 0;
    reg [23:0] pcnt = 0, s_hperiod = 0;
    wire hs_edge = hs_r & ~hs_r_d;
    always @(posedge refclk) begin
        hs_r_d <= hs_r;
        win    <= win + 1'b1;
        if (win == 0) begin
            tt_present <= (edges > TT_PRESENT_MIN);   // 18, 512: about 750 lines per 10.5 ms
            edges      <= 0;
        end else if (hs_edge && edges != 11'h7ff) edges <= edges + 1'b1;
        pcnt <= pcnt + 1'b1;
        if (hs_edge) begin
            lcnt <= lcnt + 1'b1;
            if (lcnt == 6'd63) begin
                s_hperiod <= pcnt;
                pcnt <= 24'd1;
            end
        end
    end

    // capture PLL phase stepping
    reg [2:0] ph_st = 0;
    reg [1:0] ph_wait = 0;
    reg       ph_dir = 0, ph_step = 0;
    assign phasedir  = ph_dir;
    assign phasestep = ph_step;

    wire out_aligned;                          // from out_timing (clk_out domain)
    wire out_aligned_r, cap_lock_r, out_lock_r;
    sync2 #(3) u_st (.clk(refclk), .d({out_aligned, cap_lock, out_lock}), .q({out_aligned_r, cap_lock_r, out_lock_r}));
    wire       fb_ready, fb_buf, fb_ready_r, fb_buf_r;   // 60 Hz frame buffer (clk_cap domain)
    wire [7:0] fb_late, fb_late_r;
    sync2 #(10) u_fbs (.clk(refclk), .d({fb_late, fb_buf, fb_ready}), .q({fb_late_r, fb_buf_r, fb_ready_r}));
    wire frame_ok = (s_line_clks == 12'd1792) && (s_lines == 11'd1004);

    spi_regs u_spi (
        .clk(refclk), .sck_i(reg_sck), .mosi_i(reg_mosi), .csn_i(reg_csn), .miso(reg_miso),
        .addr(r_addr), .wr(r_wr), .wdata(r_wdata), .rdata(r_rdata)
    );
    always @(*) begin
        case (r_addr)
            7'h00: r_rdata = 32'h54564132;
            7'h01: r_rdata = {26'd0, fb_ready_r, frame_ok, out_aligned_r, tt_present, out_lock_r, cap_lock_r};
            7'h02: r_rdata = {20'd0, s_line_clks};
            7'h03: r_rdata = {21'd0, s_lines};
            7'h04: r_rdata = {8'd0, s_frame_clks};
            7'h05: r_rdata = {8'd0, s_hperiod};
            7'h06: r_rdata = {12'd0, s_disagree};
            7'h07: r_rdata = {5'd0, s_xmax, 5'd0, s_xmin};
            7'h08: r_rdata = {5'd0, s_ymax, 5'd0, s_ymin};
            7'h09: r_rdata = {16'd0, s_frames};
            7'h0A: r_rdata = {12'd0, s_early};
            7'h0B: r_rdata = {12'd0, s_late};
            7'h0C: r_rdata = {21'd0, s_badlines};
            7'h10: r_rdata = ctrl;
            7'h11: r_rdata = {20'd0, h_start};
            7'h12: r_rdata = {21'd0, v_start};
            7'h13: r_rdata = {21'd0, vreset};
            7'h14: r_rdata = {{16{phase_pos[15]}}, phase_pos};
            7'h15: r_rdata = MODE;
            7'h16: r_rdata = {16'd0, fb_late_r, 5'd0, fb_buf_r, fb_ready_r, FB60 ? 1'b1 : 1'b0};
            default: r_rdata = 32'hdeadbeef;
        endcase
    end
    always @(posedge refclk) begin
        if (r_wr) case (r_addr)
            7'h10: ctrl    <= r_wdata;
            7'h11: h_start <= r_wdata[11:0];
            7'h12: v_start <= r_wdata[10:0];
            7'h13: vreset  <= r_wdata[10:0];
            default: ;
        endcase
        // one PLL phase step per write to 0x14: set PHASEDIR, then a PHASESTEP pulse
        // (>= 5 ns setup, >= 5 ns high; falling edge applies). Writes during a step are ignored.
        case (ph_st)
            3'd0: if (r_wr && r_addr == 7'h14) begin ph_dir <= r_wdata[0]; ph_st <= 3'd1; end
            3'd1: begin ph_step <= 1'b1; ph_st <= 3'd2; end
            3'd2: begin ph_step <= 1'b0; ph_st <= 3'd3; ph_wait <= 2'd3;
                        phase_pos <= ph_dir ? phase_pos - 1'b1 : phase_pos + 1'b1; end
            3'd3: if (ph_wait == 0) ph_st <= 3'd0; else ph_wait <= ph_wait - 1'b1;
            default: ph_st <= 3'd0;
        endcase
    end
    assign fpga_irq = ctrl[5] & irq_tog;     // toggles once per TT frame

    // LED: on = TT present and capture PLL locked, blink = waiting
    reg [23:0] blink = 0;
    always @(posedge refclk) blink <= blink + 1'b1;
    assign fpga_led = (tt_present & cap_lock_r) | blink[23];

    // ---------------------------------------------------------------- capture (clk_cap)
    wire [11:0] h_start_c;
    wire [10:0] v_start_c;
    wire [6:0]  ctrl_c;
    sync2 #(30) u_cc (.clk(clk_cap), .d({h_start, v_start, ctrl[7:1]}), .q({h_start_c, v_start_c, ctrl_c}));
    // HSYNC/VSYNC: first sample on the rising or the falling clock edge (ctrl[6]), so the
    // sample point can be moved half a pixel away from the sync edge
    reg hs_f = 0, vs_f = 0;
    always @(negedge clk_cap) begin hs_f <= hs_in; vs_f <= vs_in; end
    wire hs_c, vs_c;
    sync2 #(2) u_sc (.clk(clk_cap), .d(ctrl_c[5] ? {hs_f, vs_f} : {hs_in, vs_in}), .q({hs_c, vs_c}));

    wire pix_c, dis_c, early_c, late_c;
    ecl_capture u_cap (.clk(clk_cap), .pad(vid), .sel(ctrl_c[1]), .invert(ctrl_c[0]), .pd_b(ctrl_c[6]),
                       .pix(pix_c), .disagree(dis_c), .early(early_c), .late(late_c));

    wire        we, row_done_c;
    wire [10:0] row_y_c;
    wire [13:0] waddr, raddr, fb_raddr;
    wire [15:0] wdata, rdata, ob_rdata;
    tt_timing #(.H_ACTIVE(1280), .V_ACTIVE(TT_V_ACTIVE)) u_tt (
        .clk(clk_cap), .hs(hs_c ^ ~ctrl_c[2]), .vs(vs_c ^ ~ctrl_c[3]),
        .pix(pix_c), .disagree(dis_c), .early(early_c), .late(late_c),
        .h_start(h_start_c), .v_start(v_start_c),
        .we(we), .waddr(waddr), .wdata(wdata), .row_done(row_done_c), .row_y(row_y_c),
        .frame_tog(frame_tog), .m_line_clks(m_line_clks), .m_lines(m_lines),
        .m_frame_clks(m_frame_clks), .m_disagree(m_disagree),
        .m_early(m_early), .m_late(m_late), .m_badlines(m_badlines),
        .m_xmin(m_xmin), .m_xmax(m_xmax), .m_ymin(m_ymin), .m_ymax(m_ymax)
    );

    // line_buf read port: output timing (71.6 Hz modes) or the PSRAM writer (60 Hz modes)
    line_buf u_buf (.wclk(clk_cap), .we(we), .waddr(waddr), .wdata(wdata),
                    .rclk(FB60 ? clk_cap : clk_out), .raddr(FB60 ? fb_raddr : raddr), .rdata(rdata));

    // ---------------------------------------------------------------- output (clk_out)
    wire        tt_frame_o;
    wire [10:0] vreset_o;
    wire        pattern_o;
    toggle_sync u_fo (.clk(clk_out), .tog(frame_tog), .pulse(tt_frame_o));
    wire        o_frame_start, o_row_done;
    sync2 #(12) u_co (.clk(clk_out), .d({vreset, ctrl[0] | ~(tt_present & cap_lock_r)}),
                      .q({vreset_o, pattern_o}));

    wire de, hs, vs, pix;
    out_timing #(
        .H_TOTAL(OH_TOTAL), .H_ACTIVE(OH_ACTIVE), .H_FP(OH_FP), .H_SYNC(OH_SYNC),
        .V_TOTAL(OV_TOTAL), .V_ACTIVE(OV_ACTIVE), .V_FP(OV_FP), .V_SYNC(OV_SYNC),
        .X0(OX0), .Y0(OY0), .PIC_W(1280), .PIC_H(TT_V_ACTIVE)
    ) u_out (
        .clk(clk_out), .tt_frame(FB60 ? 1'b0 : tt_frame_o), .vreset(vreset_o), .pattern(pattern_o),
        .raddr(raddr), .rdata(FB60 ? ob_rdata : rdata), .de(de), .hs(hs), .vs(vs), .pix(pix),
        .aligned(out_aligned), .frame_start(o_frame_start), .row_done(o_row_done)
    );

    tfp410_if u_tfp (
        .clk(clk_out), .rgb({12{pix}}), .de(de), .hs(hs), .vs(vs),
        .d(tfp_d), .idck(tfp_idck), .de_o(tfp_de), .hs_o(tfp_hs), .vs_o(tfp_vs)
    );

    // VGA option (resistor DAC, not fitted)
    always @(posedge clk_out) begin
        vga_r <= pix & de; vga_g <= pix & de; vga_b <= pix & de;
        vga_hs <= hs; vga_vs <= vs;
    end

    // ---------------------------------------------------------------- 60 Hz frame buffer (PSRAM)
    generate
        if (FB60) begin : g_fb
            // output frame start and picture rows done -> capture clock
            reg of_tog = 0, or_tog = 0;
            always @(posedge clk_out) begin
                if (o_frame_start) of_tog <= ~of_tog;
                if (o_row_done)    or_tog <= ~or_tog;
            end
            wire o_frame_c, o_row_c;
            toggle_sync u_of (.clk(clk_cap), .tog(of_tog), .pulse(o_frame_c));
            toggle_sync u_or (.clk(clk_cap), .tog(or_tog), .pulse(o_row_c));
            wire ob_we;
            wire [8:0] ob_waddr;
            wire [15:0] ob_wdata;
            wire [3:0] ps_do, ps_oe;
            fb60 #(.PIC_H(TT_V_ACTIVE), .POR(PS_POR)) u_fb (
                .clk(clk_cap), .row_done(row_done_c), .row_y(row_y_c), .lb_raddr(fb_raddr), .lb_rdata(rdata),
                .o_frame(o_frame_c), .o_row(o_row_c),
                .ob_we(ob_we), .ob_waddr(ob_waddr), .ob_wdata(ob_wdata),
                .ps_ready(fb_ready), .late(fb_late), .rd_buf(fb_buf),
                .ps_cs_n(ps_cs), .ps_clk(ps_clk), .ps_do(ps_do), .ps_oe(ps_oe), .ps_di(ps_d)
            );
            // out_buf: 4 picture rows (slot = row mod 4). A line_buf: its RAM output register
            // keeps the 148.5 MHz read path short (16 block RAMs, 32 of 56 in all)
            line_buf u_ob (.wclk(clk_cap), .we(ob_we), .waddr({5'd0, ob_waddr}), .wdata(ob_wdata),
                           .rclk(clk_out), .raddr({5'd0, raddr[8:0]}), .rdata(ob_rdata));
            genvar i;
            for (i = 0; i < 4; i = i + 1) begin : g_io
                assign ps_d[i] = ps_oe[i] ? ps_do[i] : 1'bz;
            end
        end else begin : g_nofb
            assign ps_cs  = 1'b1;
            assign ps_clk = 1'b0;
            assign ps_d   = 4'bzzzz;
            assign fb_raddr = 14'd0, ob_rdata = 16'd0;
            assign fb_ready = 1'b0, fb_buf = 1'b0, fb_late = 8'd0;
        end
    endgenerate
endmodule
