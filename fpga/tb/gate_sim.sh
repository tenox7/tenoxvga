#!/bin/sh
# Simulation of the synthesized netlist (Yosys synth_ecp5 output, Yosys ECP5 cell models),
# short frames, same testbench and checks as "make sim". Runs in the tenoxvga-fpga image.
# usage: tb/gate_sim.sh MODE RTL-files...   (MODE 0..4)
set -e
m=$1; shift
vt=64; [ "$m" -ge 3 ] && vt=68
y=$(yosys-config --datdir)/ecp5
yosys -q -l build/gate_syn$m.log -p "read_verilog $*; chparam -set MODE $m -set TT_V_ACTIVE 40 \
  -set H_START_DEF 572 -set V_START_DEF 12 -set SIM_V_TOTAL $vt -set SIM_V_ACTIVE 40 \
  -set TT_PRESENT_WIN 12 -set TT_PRESENT_MIN 4 -set PS_POR 10 top; \
  synth_ecp5 -top top; write_verilog -noattr build/gate$m.v"
# Yosys has DP16KD only as a black box: use the model in tb/sim_prims.v
awk '/^\(\* blackbox \*\)/{getline l; if (l ~ /^module DP16KD/) {skip=1; next} else print} \
     skip && /^endmodule/{skip=0; next} !skip' $y/cells_sim.v > build/gate_cells.v
# tri-state buffers (PSRAM data pins): nextpnr puts them into the I/O cells, Yosys leaves $_TBUF_
printf '%s\n' 'module \$_TBUF_ (input A, E, output Y); assign Y = E ? A : 1'"'"'bz; endmodule' >> build/gate_cells.v
iverilog -g2012 -DGATE -I$y -P tb.MODE=$m -o build/gate_sim$m \
  tb/tb_top.v tb/sim_prims.v tb/psram_model.v build/gate$m.v build/gate_cells.v
vvp -n build/gate_sim$m
