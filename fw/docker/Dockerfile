# RP2040 build tools: Pico SDK 2.1.1, picotool 2.1.1, arm-none-eabi-gcc.
#   docker build -t tenoxvga-fw docker
FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
        cmake make gcc g++ gcc-arm-none-eabi libnewlib-arm-none-eabi libstdc++-arm-none-eabi-newlib \
        git ca-certificates python3 pkg-config libusb-1.0-0-dev \
    && rm -rf /var/lib/apt/lists/*
RUN git clone --depth 1 -b 2.1.1 https://github.com/raspberrypi/pico-sdk /opt/pico-sdk \
    && git -C /opt/pico-sdk submodule update --init --depth 1 lib/tinyusb
ENV PICO_SDK_PATH=/opt/pico-sdk
RUN git clone --depth 1 -b 2.1.1 https://github.com/raspberrypi/picotool /tmp/picotool \
    && cmake -S /tmp/picotool -B /tmp/picotool/build -DCMAKE_BUILD_TYPE=Release \
    && cmake --build /tmp/picotool/build -j8 \
    && cmake --install /tmp/picotool/build \
    && rm -rf /tmp/picotool
