#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 1 ]]; then
    echo "Usage: $0 <kernel_dir> [apply|restore]" >&2
    exit 1
fi

KERNEL_DIR="$(realpath "$1")"
ACTION="${2:-apply}"
DTS_DIR="${KERNEL_DIR}/arch/arm64/boot/dts/vendor/qcom"
BACKUP_DIR="${KERNEL_DIR}/.dts.bak"

restore_dts() {
    if [[ -d "${BACKUP_DIR}" ]]; then
        rm -rf "${DTS_DIR}"
        mv "${BACKUP_DIR}" "${DTS_DIR}"
        echo "[dts] Restored original qcom DTS tree."
    fi
}

if [[ "${ACTION}" == "restore" ]]; then
    restore_dts
    exit 0
fi

if [[ "${ACTION}" != "apply" ]]; then
    echo "ERROR: Unsupported action '${ACTION}' (expected apply|restore)" >&2
    exit 1
fi

PSYCHE_PANEL="${DTS_DIR}/dsi-panel-l3a-mp-42-02-0a-dsc-cmd.dtsi"
if [[ ! -f "${PSYCHE_PANEL}" ]]; then
    echo "ERROR: Expected Xiaomi 12X (psyche / L3A) panel DTSI not found: ${PSYCHE_PANEL}" >&2
    exit 1
fi

if [[ ! -d "${BACKUP_DIR}" ]]; then
    cp -a "${DTS_DIR}" "${BACKUP_DIR}"
fi

echo "[dts] Applying MIUI/HyperOS display smart-fps and qsync DTS adjustments..."
shopt -s nullglob
for panel_file in "${DTS_DIR}"/dsi-panel*.dtsi; do
    sed -i \
        -e 's|// mi,mdss-dsi-pan-enable-smart-fps|mi,mdss-dsi-pan-enable-smart-fps|g' \
        -e 's|// mi,mdss-dsi-smart-fps-max_framerate|mi,mdss-dsi-smart-fps-max_framerate|g' \
        -e 's|// qcom,mdss-dsi-pan-enable-smart-fps|qcom,mdss-dsi-pan-enable-smart-fps|g' \
        -e 's|qcom,mdss-dsi-qsync-min-refresh-rate|//qcom,mdss-dsi-qsync-min-refresh-rate|g' \
        "${panel_file}"
done
shopt -u nullglob

echo "[dts] MIUI display DTS adjustments applied (verified psyche L3A panel present)."
