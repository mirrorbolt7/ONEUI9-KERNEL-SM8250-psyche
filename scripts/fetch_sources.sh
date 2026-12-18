#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 1 ]]; then
    echo "Usage: $0 <work_dir>" >&2
    exit 1
fi

WORK_DIR="$(realpath -m "$1")"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# shellcheck source=../config/upstream.env
source "${REPO_ROOT}/config/upstream.env"

KERNEL_REPO="${UPSTREAM_REPO:-${UPSTREAM_KERNEL_REPO}}"
KERNEL_REF="${UPSTREAM_REF:-${UPSTREAM_KERNEL_SHA}}"

KERNEL_DIR="${WORK_DIR}/kernel"
ANYKERNEL_DIR="${WORK_DIR}/anykernel"

shallow_fetch() {
    local repo_url="$1"
    local ref="$2"
    local dest_dir="$3"

    rm -rf "${dest_dir}"
    mkdir -p "${dest_dir}"
    git -C "${dest_dir}" init -q
    git -C "${dest_dir}" remote add origin "${repo_url}"
    echo "[fetch] Fetching ${repo_url} @ ${ref}..."
    git -C "${dest_dir}" fetch --depth 1 origin "${ref}"
    git -C "${dest_dir}" checkout --detach -q FETCH_HEAD
    echo "[fetch] Checked out $(git -C "${dest_dir}" rev-parse HEAD) into ${dest_dir}"
}

mkdir -p "${WORK_DIR}"
shallow_fetch "${KERNEL_REPO}" "${KERNEL_REF}" "${KERNEL_DIR}"
shallow_fetch "${ANYKERNEL_REPO}" "${ANYKERNEL_SHA}" "${ANYKERNEL_DIR}"
