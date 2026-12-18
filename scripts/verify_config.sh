#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 1 ]]; then
    echo "Usage: $0 <out_dir>" >&2
    exit 1
fi

OUT_DIR="$(realpath "$1")"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

VARIANT="${VARIANT:-miui}"
DEBUG_BRINGUP="${DEBUG_BRINGUP:-true}"
ROOT_SOLUTION="${ROOT_SOLUTION:-none}"

python3 "${REPO_ROOT}/scripts/verify_config.py" \
    --config "${OUT_DIR}/.config" \
    --variant "${VARIANT}" \
    --debug-bringup "${DEBUG_BRINGUP}" \
    --root-solution "${ROOT_SOLUTION}"
