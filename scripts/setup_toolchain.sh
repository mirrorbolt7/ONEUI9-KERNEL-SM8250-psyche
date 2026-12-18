#!/usr/bin/env bash
set -euo pipefail

# Install reproducible Ubuntu 24.04 clang/lld/cross-binutils kernel build toolchain
# and wire ccache wrappers matching upstream fuxue-linkong CI.

TOOLCHAIN_BIN="${TOOLCHAIN_BIN:-${HOME}/toolchain/bin}"

echo "[toolchain] Installing Ubuntu 24.04 kernel build dependencies..."
sudo apt-get update
sudo apt-get install -y --no-install-recommends \
    bc bison build-essential ccache cpio curl flex gawk git gperf \
    libncurses-dev libssl-dev libxml2-utils lz4 lzop python3 python3-yaml \
    rsync schedtool squashfs-tools xsltproc zip zlib1g-dev \
    clang lld llvm \
    gcc-aarch64-linux-gnu binutils-aarch64-linux-gnu \
    gcc-arm-linux-gnueabi binutils-arm-linux-gnueabi

mkdir -p "${TOOLCHAIN_BIN}"

# Symlink clang, lld, and GNU cross-binutils into a single deterministic bin dir
ln -sf "$(command -v clang)" "${TOOLCHAIN_BIN}/clang"
ln -sf "$(command -v ld.lld)" "${TOOLCHAIN_BIN}/ld.lld"
for prefix in aarch64-linux-gnu arm-linux-gnueabi; do
    for tool in ld as ar nm objcopy objdump strip readelf gcc g++ cpp; do
        if command -v "${prefix}-${tool}" >/dev/null 2>&1; then
            ln -sf "$(command -v "${prefix}-${tool}")" "${TOOLCHAIN_BIN}/${prefix}-${tool}"
        fi
    done
done

# Route clang through ccache when /usr/lib/ccache exists
if [[ -d /usr/lib/ccache ]] && command -v ccache >/dev/null 2>&1; then
    sudo ln -sf "$(command -v ccache)" /usr/lib/ccache/clang
fi

echo "[toolchain] Configured ${TOOLCHAIN_BIN}"
clang --version | head -n 2
aarch64-linux-gnu-ld --version | head -n 1
