# TenoxVGA v2 FPGA build. Tools run in Docker (image from docker/Dockerfile):
#   docker build -t tenoxvga-fpga docker
#   make            # all 5 modes: build/top_mode{0..4}.bit
#   make sim        # simulation: TT signal in, checks the HDMI output pixel by pixel (MODE 0, short frame)
#   make sim-60     # same for the 60 Hz frame buffer (MODE 3, short frames, PSRAM model)
#   make sim-full   # same with the real 1792x1004 TT frame, all 5 modes in parallel (about 40 minutes)
#   make sim-gate   # "make sim" and "make sim-60" on the synthesized netlist (Yosys cell models)
#   make lpf        # regenerate tenoxvga2.lpf from the schematic netlist
#   make plls       # regenerate the PLL modules with ecppll (pll_out_1024.v is hand-written)
DOCKER ?= docker run --rm -v $(CURDIR)/..:/w -w /w/fpga tenoxvga-fpga
RTL := rtl/top.v rtl/cdc.v rtl/ecl_capture.v rtl/tt_timing.v rtl/line_buf.v rtl/out_timing.v \
       rtl/tfp410_if.v rtl/spi_regs.v rtl/pll_cap.v rtl/pll_out_native.v rtl/pll_out_1024.v rtl/pll_out_1080.v \
       rtl/pll_out_108.v rtl/pll_out_148.v rtl/fb60.v rtl/psram.v
TB := tb/tb_top.v tb/sim_prims.v tb/psram_model.v
MODES := 0 1 2 3 4

all: $(foreach m,$(MODES),build/top_mode$(m).bit)

build/top_mode%.json: $(RTL)
	@mkdir -p build
	$(DOCKER) yosys -q -l build/yosys_mode$*.log -p "read_verilog $(RTL); chparam -set MODE $* top; synth_ecp5 -top top -json $@"

# pixclk_b (Si5351 CLK2) per mode: TT clock (locked modes) or the 60 Hz output clock
PIXB_0 := 128.86
PIXB_1 := 128.86
PIXB_2 := 128.86
PIXB_3 := 108.0
PIXB_4 := 148.5
LPFS := $(foreach m,$(MODES),build/top_mode$(m).lpf)
$(LPFS): build/top_mode%.lpf: tenoxvga2.lpf
	@mkdir -p build
	sed -e 's/^FREQUENCY PORT "pixclk_b" .*/FREQUENCY PORT "pixclk_b" $(PIXB_$*) MHZ;/' $< > $@

build/top_mode%.config: build/top_mode%.json build/top_mode%.lpf
	$(DOCKER) nextpnr-ecp5 -q --25k --package TQFP144 --speed 6 --json $< --lpf build/top_mode$*.lpf \
		--textcfg $@ --log build/pnr_mode$*.log --report build/report_mode$*.json --seed 1

build/top_mode%.bit: build/top_mode%.config
	$(DOCKER) ecppack --compress $< $@

sim:
	@mkdir -p build
	$(DOCKER) sh -c "iverilog -g2012 -o build/sim $(TB) $(RTL) && vvp -n build/sim"

sim-60:
	@mkdir -p build
	$(DOCKER) sh -c "iverilog -g2012 -P tb.MODE=3 -o build/sim60 $(TB) $(RTL) && vvp -n build/sim60"

sim-full:
	@mkdir -p build
	$(DOCKER) sh -c "for m in $(MODES); do iverilog -g2012 -P tb.MODE=\$$m -P tb.FULL=1 -o build/sim_full\$$m \
	  $(TB) $(RTL) || exit 1; done; \
	  for m in $(MODES); do vvp -n build/sim_full\$$m > build/sim_full\$$m.log & done; wait; \
	  grep -H RESULT build/sim_full*.log"

sim-gate:
	@mkdir -p build
	$(DOCKER) sh -c "tb/gate_sim.sh 0 $(RTL) > build/gate_sim0.log 2>&1 & \
	  tb/gate_sim.sh 3 $(RTL) > build/gate_sim3.log 2>&1 & wait; grep -H RESULT build/gate_sim0.log build/gate_sim3.log"

lpf:
	cd .. && python3 kicad/gen/lpf.py fpga/tenoxvga2.lpf

plls:
	$(DOCKER) sh -c "cd rtl && \
	  ecppll -n pll_cap -i 128.86 -o 128.86 --clkout1 128.86 --dynamic -f pll_cap.v && \
	  ecppll -n pll_out_native -i 128.86 -o 128.86 --clkout1 128.86 --phase1 90 -f pll_out_native.v && \
	  ecppll -n pll_out_1080 -i 128.86 -o 161.075 --clkout1 161.075 --phase1 90 -f pll_out_1080.v && \
	  ecppll -n pll_out_108 -i 108 -o 108 --clkout1 108 --phase1 90 -f pll_out_108.v && \
	  ecppll -n pll_out_148 -i 148.5 -o 148.5 --clkout1 148.5 --phase1 90 -f pll_out_148.v"

clean:
	rm -rf build

.PRECIOUS: build/top_mode%.json build/top_mode%.config
.PHONY: all sim sim-60 sim-full sim-gate lpf plls clean
