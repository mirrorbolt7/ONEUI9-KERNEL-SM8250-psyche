#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=../config/upstream.env
source "${REPO_ROOT}/config/upstream.env"

export TARGET_DEVICE="${TARGET_DEVICE:-psyche}"
export VARIANT="${VARIANT:-miui}"
export SELINUX_MODE="${SELINUX_MODE:-permissive}"
export UNAME_SPOOF="${UNAME_SPOOF:-5.10.248}"
export UNAME_SPOOF_EXTENDED="${UNAME_SPOOF_EXTENDED:-false}"
export ROOT_SOLUTION="${ROOT_SOLUTION:-none}"
export DEBUG_BRINGUP="${DEBUG_BRINGUP:-true}"
export UPSTREAM_REPO="${UPSTREAM_REPO:-${UPSTREAM_KERNEL_REPO}}"
export UPSTREAM_REF="${UPSTREAM_REF:-${UPSTREAM_KERNEL_SHA}}"

WORK_DIR="${WORK_DIR:-${REPO_ROOT}/work}"
DIST_DIR="${DIST_DIR:-${REPO_ROOT}/dist}"
KERNEL_DIR="${WORK_DIR}/kernel"
OUT_DIR="${WORK_DIR}/out"
APPLIED_LOG="${WORK_DIR}/applied_patches.txt"

# Validate all inputs before touching network or disk
case "${VARIANT}" in
    miui|aosp) ;;
    *) echo "ERROR: Invalid VARIANT='${VARIANT}' (expected miui|aosp)" >&2; exit 1 ;;
esac
case "${SELINUX_MODE}" in
    permissive|enforcing) ;;
    *) echo "ERROR: Invalid SELINUX_MODE='${SELINUX_MODE}' (expected permissive|enforcing)" >&2; exit 1 ;;
esac
case "${UNAME_SPOOF}" in
    5.10.248|5.15.178|6.6.80|off) ;;
    *) echo "ERROR: Invalid UNAME_SPOOF='${UNAME_SPOOF}' (expected 5.10.248|5.15.178|6.6.80|off)" >&2; exit 1 ;;
esac
case "${UNAME_SPOOF_EXTENDED}" in
    true|false) ;;
    *) echo "ERROR: Invalid UNAME_SPOOF_EXTENDED='${UNAME_SPOOF_EXTENDED}' (expected true|false)" >&2; exit 1 ;;
esac
case "${ROOT_SOLUTION}" in
    none|bakasu-susfs) ;;
    *) echo "ERROR: Invalid ROOT_SOLUTION='${ROOT_SOLUTION}' (expected none|bakasu-susfs)" >&2; exit 1 ;;
esac
case "${DEBUG_BRINGUP}" in
    true|false) ;;
    *) echo "ERROR: Invalid DEBUG_BRINGUP='${DEBUG_BRINGUP}' (expected true|false)" >&2; exit 1 ;;
esac

TOOLCHAIN_BIN="${TOOLCHAIN_BIN:-${HOME}/toolchain/bin}"
if [[ -d "${TOOLCHAIN_BIN}" ]]; then
    export PATH="${TOOLCHAIN_BIN}:${PATH}"
fi
if [[ -d /usr/lib/ccache ]]; then
    export PATH="/usr/lib/ccache:${PATH}"
fi
export CCACHE_DIR="${CCACHE_DIR:-${HOME}/.cache/ccache_psyche_oneui9}"

for required_cmd in clang ld.lld aarch64-linux-gnu-ld arm-linux-gnueabi-ld python3 zip; do
    if ! command -v "${required_cmd}" >/dev/null 2>&1; then
        echo "ERROR: Missing required build tool '${required_cmd}'. Run scripts/setup_toolchain.sh first." >&2
        exit 1
    fi
done

echo "============================================================"
echo " Xiaomi 12X (${TARGET_DEVICE}) One UI 9 Kernel Build"
echo "  VARIANT=${VARIANT} | SELINUX_MODE=${SELINUX_MODE}"
echo "  UNAME_SPOOF=${UNAME_SPOOF} (extended=${UNAME_SPOOF_EXTENDED})"
echo "  ROOT_SOLUTION=${ROOT_SOLUTION} | DEBUG_BRINGUP=${DEBUG_BRINGUP}"
echo "  UPSTREAM=${UPSTREAM_REPO} @ ${UPSTREAM_REF}"
echo "============================================================"

if [[ "${SKIP_FETCH:-false}" != "true" ]]; then
    bash "${REPO_ROOT}/scripts/fetch_sources.sh" "${WORK_DIR}"
fi

cleanup() {
    if [[ -d "${KERNEL_DIR}" ]]; then
        bash "${REPO_ROOT}/scripts/apply_miui_dts.sh" "${KERNEL_DIR}" restore || true
    fi
}
trap cleanup EXIT

bash "${REPO_ROOT}/scripts/apply_patches.sh" "${KERNEL_DIR}" "${APPLIED_LOG}"

if [[ "${VARIANT}" == "miui" ]]; then
    bash "${REPO_ROOT}/scripts/apply_miui_dts.sh" "${KERNEL_DIR}" apply
fi

BUILD_DATE="$(date -u +%Y%m%d)"
export LOCAL_VERSION_SUFFIX="-psyche-oneui9-${VARIANT}-${BUILD_DATE}"

rm -rf "${OUT_DIR}"
bash "${REPO_ROOT}/scripts/configure_kernel.sh" "${KERNEL_DIR}" "${OUT_DIR}"
bash "${REPO_ROOT}/scripts/verify_config.sh" "${OUT_DIR}"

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

echo "[build] Compiling Image, Image.gz, dtbs, and reference dtbo.img with $(nproc) jobs..."
make -C "${KERNEL_DIR}" "${MAKE_ARGS[@]}" -j"$(nproc)" Image Image.gz dtbs dtbo.img

echo "[build] Concatenating compiled DTBs into ${OUT_DIR}/arch/arm64/boot/dtb..."
mapfile -t DTB_FILES < <(find "${OUT_DIR}/arch/arm64/boot/dts" -name '*.dtb' | sort)
if [[ ${#DTB_FILES[@]} -eq 0 ]]; then
    echo "ERROR: No compiled *.dtb files found under ${OUT_DIR}/arch/arm64/boot/dts" >&2
    exit 1
fi
cat "${DTB_FILES[@]}" > "${OUT_DIR}/arch/arm64/boot/dtb"

bash "${REPO_ROOT}/scripts/package_artifacts.sh" "${WORK_DIR}" "${KERNEL_DIR}" "${OUT_DIR}" "${DIST_DIR}" "${APPLIED_LOG}"

if command -v ccache >/dev/null 2>&1; then
    ccache -s || true
fi

echo "[build] Build finished cleanly. Artifacts in ${DIST_DIR}:"
ls -lh "${DIST_DIR}"
