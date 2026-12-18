#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 4 ]]; then
    echo "Usage: $0 <work_dir> <kernel_dir> <out_dir> <dist_dir> [applied_patches_file]" >&2
    exit 1
fi

WORK_DIR="$(realpath "$1")"
KERNEL_DIR="$(realpath "$2")"
OUT_DIR="$(realpath "$3")"
DIST_DIR="$(realpath -m "$4")"
APPLIED_LOG="${5:-${WORK_DIR}/applied_patches.txt}"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# shellcheck source=../config/upstream.env
source "${REPO_ROOT}/config/upstream.env"

TARGET_DEVICE="${TARGET_DEVICE:-psyche}"
VARIANT="${VARIANT:-miui}"
SELINUX_MODE="${SELINUX_MODE:-permissive}"
UNAME_SPOOF="${UNAME_SPOOF:-5.10.248}"
UNAME_SPOOF_EXTENDED="${UNAME_SPOOF_EXTENDED:-false}"
ROOT_SOLUTION="${ROOT_SOLUTION:-none}"
DEBUG_BRINGUP="${DEBUG_BRINGUP:-true}"
UPSTREAM_REPO="${UPSTREAM_REPO:-${UPSTREAM_KERNEL_REPO}}"

BOOT_DIR="${OUT_DIR}/arch/arm64/boot"
IMAGE_FILE="${BOOT_DIR}/Image"
IMAGE_GZ_FILE="${BOOT_DIR}/Image.gz"
DTB_FILE="${BOOT_DIR}/dtb"
DTBO_FILE="${BOOT_DIR}/dtbo.img"

for required in "${IMAGE_FILE}" "${IMAGE_GZ_FILE}" "${DTB_FILE}" "${OUT_DIR}/.config"; do
    if [[ ! -s "${required}" ]]; then
        echo "ERROR: Missing or empty build output: ${required}" >&2
        exit 1
    fi
done

UPSTREAM_SHA="$(git -C "${KERNEL_DIR}" rev-parse HEAD)"
SHORT_SHA="${UPSTREAM_SHA:0:8}"
BUILD_DATE="$(date -u +%Y%m%d)"
COMPILER_STR="$(clang --version | head -n 1)"

UNAME_TAG="${UNAME_SPOOF}"
if [[ "${UNAME_SPOOF_EXTENDED}" == "true" ]]; then
    UNAME_TAG="${UNAME_TAG}ext"
fi
DEBUG_TAG="dbg"
if [[ "${DEBUG_BRINGUP}" != "true" ]]; then
    DEBUG_TAG="rel"
fi

ZIP_FILENAME="AnyKernel3_${TARGET_DEVICE}_oneui9_${VARIANT}_${SELINUX_MODE}_${ROOT_SOLUTION}_${UNAME_TAG}_${DEBUG_TAG}_${BUILD_DATE}_${SHORT_SHA}.zip"

rm -rf "${DIST_DIR}"
mkdir -p "${DIST_DIR}"

# ---------------------------------------------------------------------------
# 1. Build Boot Header v3-safe AnyKernel3 flashable ZIP (Image ONLY -> boot)
# ---------------------------------------------------------------------------
AK_STAGE="${WORK_DIR}/ak_stage"
rm -rf "${AK_STAGE}"
cp -a "${WORK_DIR}/anykernel" "${AK_STAGE}"

# Strip upstream git metadata and any leftover kernel/dtb/dtbo files so
# ak3-core.sh can NEVER touch vendor_boot or dtbo on psyche.
rm -rf "${AK_STAGE}/.git" "${AK_STAGE}/.gitignore" "${AK_STAGE}/kernels"
rm -f "${AK_STAGE}/Image" "${AK_STAGE}/Image.gz" "${AK_STAGE}/dtb" "${AK_STAGE}"/dtbo*

cp "${REPO_ROOT}/anykernel/anykernel.sh" "${AK_STAGE}/anykernel.sh"
cp "${IMAGE_FILE}" "${AK_STAGE}/Image"

cat > "${AK_STAGE}/build.info" <<EOF
Device: ${TARGET_DEVICE} (Xiaomi 12X)
Variant: ${VARIANT} | SELinux: ${SELINUX_MODE} | Debug: ${DEBUG_BRINGUP}
Root: ${ROOT_SOLUTION} | Uname spoof: ${UNAME_SPOOF} (extended=${UNAME_SPOOF_EXTENDED})
Upstream: ${SHORT_SHA} | Built: ${BUILD_DATE} UTC
EOF

(
    cd "${AK_STAGE}"
    zip -r0 "${DIST_DIR}/${ZIP_FILENAME}" ./*
)
echo "[package] Created AnyKernel3 ZIP: ${DIST_DIR}/${ZIP_FILENAME}"

(
    cd "${DIST_DIR}"
    sha256sum "${ZIP_FILENAME}" > "${DIST_DIR}/AnyKernel3_SHA256SUMS.txt"
)

# ---------------------------------------------------------------------------
# 2. Build Phase-2 raw-boot-assets bundle (for boot.img / vendor_boot.img)
# ---------------------------------------------------------------------------
RAW_DIR="${DIST_DIR}/raw-boot-assets"
mkdir -p "${RAW_DIR}"

cp "${IMAGE_FILE}" "${RAW_DIR}/Image"
cp "${IMAGE_GZ_FILE}" "${RAW_DIR}/Image.gz"
cp "${DTB_FILE}" "${RAW_DIR}/dtb"
cp "${OUT_DIR}/.config" "${RAW_DIR}/kernel.config"
if [[ -f "${OUT_DIR}/defconfig" ]]; then
    cp "${OUT_DIR}/defconfig" "${RAW_DIR}/savedefconfig"
fi

if [[ -f "${DTBO_FILE}" ]]; then
    mkdir -p "${RAW_DIR}/reference-do-not-flash"
    cp "${DTBO_FILE}" "${RAW_DIR}/reference-do-not-flash/dtbo.img"
    cat > "${RAW_DIR}/reference-do-not-flash/README.txt" <<'EOF'
Reference dtbo.img built from kernel sources.
DO NOT flash this onto stock psyche MIUI/HyperOS firmware by default:
keep stock psyche dtbo to avoid lockscreen max-brightness and panel bugs.
EOF
fi

METADATA_JSON="$(python3 -c '
import json, sys
print(json.dumps({
    "device": sys.argv[1],
    "variant": sys.argv[2],
    "selinux_mode": sys.argv[3],
    "uname_spoof": sys.argv[4],
    "uname_spoof_extended": sys.argv[5],
    "root_solution": sys.argv[6],
    "debug_bringup": sys.argv[7],
    "upstream_repo": sys.argv[8],
    "upstream_sha": sys.argv[9],
    "compiler": sys.argv[10],
    "zip_filename": sys.argv[11],
}))
' "${TARGET_DEVICE}" "${VARIANT}" "${SELINUX_MODE}" "${UNAME_SPOOF}" \
  "${UNAME_SPOOF_EXTENDED}" "${ROOT_SOLUTION}" "${DEBUG_BRINGUP}" \
  "${UPSTREAM_REPO}" "${UPSTREAM_SHA}" "${COMPILER_STR}" "${ZIP_FILENAME}")"

python3 "${REPO_ROOT}/scripts/generate_manifest.py" \
    --assets-dir "${RAW_DIR}" \
    --metadata-json "${METADATA_JSON}" \
    --patches-file "${APPLIED_LOG}"

echo "[package] Phase-2 raw boot assets ready in: ${RAW_DIR}"
