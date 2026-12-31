# TenoxVGA v2 RP2040 firmware. Tools run in Docker (image from docker/Dockerfile):
#   docker build -t tenoxvga-fw docker
#   make          -> build/tenoxvga2.uf2 (needs the FPGA bitstreams: make -C ../fpga)
#   make test     -> host tests of the pure logic (genlock model, EDID, vreset)
# Flash: hold BOOTSEL, plug in USB, copy build/tenoxvga2.uf2 to the RPI-RP2 drive.
DOCKER ?= docker run --rm -v $(CURDIR)/..:/w -w /w/fw tenoxvga-fw

all:
	$(DOCKER) sh -c "cmake -S . -B build -DCMAKE_BUILD_TYPE=Release > /dev/null && cmake --build build -j8"
	@ls -l build/tenoxvga2.uf2

test:
	@mkdir -p build
	$(DOCKER) sh -c "cc -std=c11 -O2 -Wall -Wextra -Werror -Isrc test/test_host.c src/genlock.c src/edid.c src/modes.c -lm -o build/test_host && build/test_host"

clean:
	rm -rf build

.PHONY: all test clean
