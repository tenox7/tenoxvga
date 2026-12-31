# FPGA tools for TenoxVGA v2: YosysHQ OSS CAD Suite (yosys, nextpnr-ecp5, Project Trellis, iverilog).
# Pinned release. Debian's own packages are too old: no ECP5-25F TQFP144 support.
#   docker build -t tenoxvga-fpga docker
FROM debian:trixie-slim
ARG OSS_CAD_DATE=2026-12-30
ARG TARGETARCH
RUN apt-get update \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends ca-certificates curl make python3 \
 && rm -rf /var/lib/apt/lists/* \
 && A=$([ "$TARGETARCH" = arm64 ] && echo arm64 || echo x64) \
 && curl -fsSL "https://github.com/YosysHQ/oss-cad-suite-build/releases/download/${OSS_CAD_DATE}/oss-cad-suite-linux-$A-$(echo ${OSS_CAD_DATE} | tr -d -).tgz" \
    | tar -xz -C /opt
ENV PATH=/opt/oss-cad-suite/bin:$PATH
WORKDIR /w
