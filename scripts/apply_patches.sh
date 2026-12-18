#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 1 ]]; then
    echo "Usage: $0 <kernel_dir> [applied_patches_file]" >&2
    exit 1
fi

KERNEL_DIR="$(realpath "$1")"
APPLIED_LOG="${2:-$(dirname "${KERNEL_DIR}")/applied_patches.txt}"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# shellcheck source=../config/upstream.env
source "${REPO_ROOT}/config/upstream.env"

SELINUX_MODE="${SELINUX_MODE:-permissive}"
UNAME_SPOOF="${UNAME_SPOOF:-5.10.248}"
UNAME_SPOOF_EXTENDED="${UNAME_SPOOF_EXTENDED:-false}"
ROOT_SOLUTION="${ROOT_SOLUTION:-none}"

mkdir -p "$(dirname "${APPLIED_LOG}")"
: > "${APPLIED_LOG}"

# 1. Apply any drop-in patches in patches/always/*.patch in sorted order
shopt -s nullglob
always_patches=("${REPO_ROOT}"/patches/always/*.patch)
shopt -u nullglob

for patch_file in "${always_patches[@]}"; do
    patch_name="$(basename "${patch_file}")"
    echo "[patches] Checking always-patch: ${patch_name}"
    git -C "${KERNEL_DIR}" apply --check "${patch_file}"
    git -C "${KERNEL_DIR}" apply "${patch_file}"
    echo "always/${patch_name}" >> "${APPLIED_LOG}"
done

# 2. SELinux bring-up permissive patch (when SELINUX_MODE=permissive)
if [[ "${SELINUX_MODE}" == "permissive" ]]; then
    echo "[patches] Applying SELinux bring-up permissive patch..."
    python3 "${REPO_ROOT}/patches/optional/apply_selinux_permissive.py" "${KERNEL_DIR}"
    echo "optional/apply_selinux_permissive.py (selinux_mode=permissive)" >> "${APPLIED_LOG}"
elif [[ "${SELINUX_MODE}" == "enforcing" ]]; then
    echo "[patches] SELinux enforcing mode selected — leaving SELinux enforcement untouched."
else
    echo "ERROR: Invalid SELINUX_MODE='${SELINUX_MODE}' (expected permissive|enforcing)" >&2
    exit 1
fi

# 3. Targeted newuname spoof configuration (always validates upstream anchor)
UNAME_ARGS=(--mode "${UNAME_SPOOF}")
if [[ "${UNAME_SPOOF_EXTENDED}" == "true" ]]; then
    UNAME_ARGS+=(--extended)
fi
echo "[patches] Configuring uname spoof (${UNAME_ARGS[*]})..."
python3 "${REPO_ROOT}/patches/optional/apply_uname_spoof.py" "${KERNEL_DIR}" "${UNAME_ARGS[@]}"
echo "optional/apply_uname_spoof.py (mode=${UNAME_SPOOF}, extended=${UNAME_SPOOF_EXTENDED})" >> "${APPLIED_LOG}"

# 4. Optional BakaSU + SuSFS integration
if [[ "${ROOT_SOLUTION}" == "bakasu-susfs" ]]; then
    echo "[patches] Setting up pinned BakaSU @ ${BAKASU_COMMIT}..."
    (
        cd "${KERNEL_DIR}"
        curl -fsSL "${BAKASU_SETUP_URL}" | bash -s "${BAKASU_COMMIT}"
        ACTUAL_BAKASU_SHA="$(git -C "${KERNEL_DIR}/KernelSU" rev-parse HEAD)"
        if [[ "${ACTUAL_BAKASU_SHA}" != "${BAKASU_COMMIT}" ]]; then
            echo "ERROR: BakaSU checkout mismatch: expected ${BAKASU_COMMIT}, got ${ACTUAL_BAKASU_SHA}" >&2
            exit 1
        fi
        if [[ ! -f "${KERNEL_DIR}/KernelSU/kernel/feature/sucompat.c" ]]; then
            echo "ERROR: Expected BakaSU sucompat.c not found after setup" >&2
            exit 1
        fi
        if [[ -f "${KERNEL_DIR}/patch_sucompat.py" ]]; then
            echo "[patches] Applying upstream sucompat hardening..."
            python3 "${KERNEL_DIR}/patch_sucompat.py" "${KERNEL_DIR}/KernelSU/kernel/feature/sucompat.c"
        fi
    )
    echo "optional/bakasu-susfs (${BAKASU_COMMIT})" >> "${APPLIED_LOG}"
elif [[ "${ROOT_SOLUTION}" == "none" ]]; then
    echo "[patches] Rootless build selected (ROOT_SOLUTION=none)."
else
    echo "ERROR: Invalid ROOT_SOLUTION='${ROOT_SOLUTION}' (expected none|bakasu-susfs)" >&2
    exit 1
fi
