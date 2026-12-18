#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 2 ]]; then
    echo "Usage: $0 <kernel_dir> <out_dir>" >&2
    exit 1
fi

KERNEL_DIR="$(realpath "$1")"
OUT_DIR="$(realpath -m "$2")"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# shellcheck source=../config/upstream.env
source "${REPO_ROOT}/config/upstream.env"

TARGET_DEVICE="${TARGET_DEVICE:-psyche}"
VARIANT="${VARIANT:-miui}"
DEBUG_BRINGUP="${DEBUG_BRINGUP:-true}"
ROOT_SOLUTION="${ROOT_SOLUTION:-none}"
LOCAL_VERSION_SUFFIX="${LOCAL_VERSION_SUFFIX:--psyche-oneui9}"

MAKE_ARGS=(
    "ARCH=arm64"
    "SUBARCH=arm64"
    "O=${OUT_DIR}"
    "CC=clang"
    "CROSS_COMPILE=aarch64-linux-gnu-"
    "CROSS_COMPILE_ARM32=arm-linux-gnueabi-"
    "CROSS_COMPILE_COMPAT=arm-linux-gnueabi-"
    "CLANG_TRIPLE=aarch64-linux-gnu-"
)

mkdir -p "${OUT_DIR}"

echo "[configure] Generating base ${TARGET_DEVICE}_defconfig..."
make -C "${KERNEL_DIR}" "${MAKE_ARGS[@]}" "${TARGET_DEVICE}_defconfig"

FRAGMENTS=()
if [[ "${VARIANT}" == "miui" ]]; then
    FRAGMENTS+=("${REPO_ROOT}/configs/miui_vendor.fragment")
fi
FRAGMENTS+=("${REPO_ROOT}/configs/oneui9_compat.fragment")
if [[ "${DEBUG_BRINGUP}" == "true" ]]; then
    FRAGMENTS+=("${REPO_ROOT}/configs/debug_bringup.fragment")
fi

echo "[configure] Applying fragments: ${FRAGMENTS[*]}"
python3 "${REPO_ROOT}/scripts/apply_fragment.py" \
    --config "${OUT_DIR}/.config" \
    --scripts-config "${KERNEL_DIR}/scripts/config" \
    "${FRAGMENTS[@]}"

# Variant-specific toggles
if [[ "${VARIANT}" == "aosp" ]]; then
    "${KERNEL_DIR}/scripts/config" --file "${OUT_DIR}/.config" \
        -d XIAOMI_MIUI \
        -d REKERNEL \
        -d LTO_CLANG
fi

# Debug toggle: keep DEBUG_FS and ZRAM_MEMORY_TRACKING off in release builds
if [[ "${DEBUG_BRINGUP}" != "true" ]]; then
    "${KERNEL_DIR}/scripts/config" --file "${OUT_DIR}/.config" \
        -d DEBUG_FS \
        -d ZRAM_MEMORY_TRACKING
fi

# Disable DWARF5 DEBUG_INFO spam matching upstream Ubuntu 24.04 CI
"${KERNEL_DIR}/scripts/config" --file "${OUT_DIR}/.config" \
    -d DEBUG_INFO \
    --set-str LOCALVERSION "${LOCAL_VERSION_SUFFIX}"

# Root solution toggle (KSU_SUSFS, KSU_MANUAL_HOOK, KSU_TRACEPOINT_HOOK are a Kconfig choice)
if [[ "${ROOT_SOLUTION}" == "bakasu-susfs" ]]; then
    "${KERNEL_DIR}/scripts/config" --file "${OUT_DIR}/.config" \
        -e KSU \
        -e KSU_SUSFS \
        -d KSU_MANUAL_HOOK \
        -d KSU_TRACEPOINT_HOOK
else
    "${KERNEL_DIR}/scripts/config" --file "${OUT_DIR}/.config" \
        -d KSU
fi

echo "[configure] Resolving Kconfig dependencies via olddefconfig..."
make -C "${KERNEL_DIR}" "${MAKE_ARGS[@]}" olddefconfig

echo "[configure] Saving normalized defconfig..."
make -C "${KERNEL_DIR}" "${MAKE_ARGS[@]}" savedefconfig
