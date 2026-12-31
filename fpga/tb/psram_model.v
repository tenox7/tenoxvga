// Behavioral model of the APS6404L QSPI PSRAM (iverilog), only what fb60 / psram.v use:
// SPI: 0x66 reset enable, 0x99 reset, 0x35 enter quad mode.
// QPI: 0x66 / 0x99 reset, 0xF5 exit quad mode, 0x38 / 0x02 write, 0xEB read (6 wait cycles).
// Read data is driven TACLK after each SCK falling edge (data sheet: 2..5.5 ns) and held
// until then (tKOH 1.5 ns <= TACLK). Checks: start-up time (tPU), CE# low time (tCEM,
// extended grade 4 us), CE# high time (tCPH 18 ns), SCK period (linear burst: 84 MHz).
// Memory: 512 KB (address bits 18:0), enough for fb60; random at power-up.
`timescale 1ps/1ps
module psram_model #(
    parameter real TPU   = 150.0e6,     // ps
    parameter real TACLK = 5000.0       // ps
) (
    input       ce_n,
    input       sck,
    inout [3:0] sio
);
    reg [7:0]  mem [0:(1 << 19) - 1];
    reg        qpi = 0, rst_en = 0;
    integer    cyc = 0, errors = 0, bursts = 0, k;
    reg [7:0]  cmd = 0;
    reg [23:0] addr = 0;
    reg [3:0]  hi = 0, dout = 0;
    reg        oe = 0;
    reg [7:0]  b;
    realtime   t_fall = 0, t_rise_cs = -1.0e9, t_sck = -1.0e9;
    assign sio = oe ? dout : 4'bzzzz;
    initial for (k = 0; k < (1 << 19); k = k + 1) mem[k] = $random;   // power-up: random data

    task err(input [8*48-1:0] msg);
        begin
            errors = errors + 1;
            if (errors <= 10) $display("[%0t ns] PSRAM model: %0s", $time / 1000, msg);
        end
    endtask

    always @(negedge ce_n) begin
        if ($realtime < TPU) err("access before the start-up time (tPU)");
        if ($realtime - t_rise_cs < 18000.0) err("CE# high too short (tCPH 18 ns)");
        t_fall = $realtime;
        cyc = 0; cmd = 0; addr = 0;
    end

    always @(posedge ce_n) begin
        if ($realtime - t_fall > 4.0e6) err("CE# low too long (tCEM 4 us)");
        t_rise_cs = $realtime;
        oe <= #(TACLK) 1'b0;
    end

    always @(posedge sck) if (!ce_n) begin
        if (cyc > 0 && $realtime - t_sck < 11900.0) err("SCK faster than 84 MHz");
        t_sck = $realtime;
        if (!qpi) begin
            if (cyc < 8) cmd = {cmd[6:0], sio[0]};
            if (cyc == 7) begin
                case (cmd)
                    8'h66: rst_en = 1;
                    8'h99: begin if (rst_en) qpi = 0; rst_en = 0; end
                    8'h35: begin qpi = 1; rst_en = 0; end
                    default: begin rst_en = 0; err("unexpected SPI command"); end
                endcase
            end
        end else begin
            if (cyc < 2) cmd = {cmd[3:0], sio};
            if (cyc == 1) begin
                case (cmd)
                    8'h66: rst_en = 1;
                    8'h99: begin if (rst_en) qpi = 0; rst_en = 0; end
                    8'hF5: begin qpi = 0; rst_en = 0; end
                    8'h38, 8'h02, 8'hEB: begin rst_en = 0; bursts = bursts + 1; end
                    default: begin rst_en = 0; err("unexpected QPI command"); end
                endcase
            end else if (cyc >= 2 && cyc < 8) addr = {addr[19:0], sio};
            else if (cyc >= 8 && (cmd == 8'h38 || cmd == 8'h02)) begin
                if (((cyc - 8) % 2) == 0) hi = sio;
                else begin
                    if (addr >= (1 << 19)) err("address outside the model");
                    mem[addr[18:0]] = {hi, sio};
                    addr = addr + 1;
                end
            end
        end
        cyc = cyc + 1;
    end

    // read: after the falling edge of cycle 13+k, nibble k of the data
    always @(negedge sck) if (!ce_n && qpi && cmd == 8'hEB && cyc >= 14) begin
        k = cyc - 14;
        b = mem[(addr + k / 2) & 24'h7ffff];
        dout <= #(TACLK) (k % 2 == 0) ? b[7:4] : b[3:0];
        oe   <= #(TACLK) 1'b1;
    end
endmodule
