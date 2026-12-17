#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

# Load workspace-isolated env vars (creates .cache, .local-data, etc.)
# shellcheck disable=SC1091
source "${ROOT_DIR}/scripts/env.sh"

ARCH="$(uname -m)"
if [[ "${ARCH}" != "arm64" && "${ARCH}" != "x86_64" ]]; then
  echo "Unsupported architecture: ${ARCH}" >&2
  exit 1
fi

NODE_ARCH="${ARCH}"
if [[ "${ARCH}" == "x86_64" ]]; then
  NODE_ARCH="x64"
fi

UV_ARCH="aarch64-apple-darwin"
if [[ "${ARCH}" == "x86_64" ]]; then
  UV_ARCH="x86_64-apple-darwin"
fi

DOWNLOAD_DIR="${ROOT_DIR}/.cache/downloads"
mkdir -p "${DOWNLOAD_DIR}" "${ROOT_DIR}/.tools/bin"

# 1. Install workspace-isolated Node.js 22 LTS
if [[ ! -x "${ROOT_DIR}/.tools/node/bin/node" ]]; then
  echo "Fetching latest Node.js v22 LTS index..."
  SHASUMS_URL="https://nodejs.org/dist/latest-v22.x/SHASUMS256.txt"
  TARBALL_NAME="$(curl -fsSL "${SHASUMS_URL}" | awk -v arch="${NODE_ARCH}" '$2 ~ ("darwin-" arch "\\.tar\\.gz$") { print $2; exit }')"
  if [[ -z "${TARBALL_NAME}" ]]; then
    echo "Could not find Node 22 LTS darwin-${NODE_ARCH} tarball in ${SHASUMS_URL}" >&2
    exit 1
  fi
  EXPECTED_SHA="$(curl -fsSL "${SHASUMS_URL}" | awk -v f="${TARBALL_NAME}" '$2 == f { print $1; exit }')"
  TARBALL_PATH="${DOWNLOAD_DIR}/${TARBALL_NAME}"

  echo "Downloading ${TARBALL_NAME} into ${DOWNLOAD_DIR}..."
  curl -fsSL "https://nodejs.org/dist/latest-v22.x/${TARBALL_NAME}" -o "${TARBALL_PATH}"

  ACTUAL_SHA="$(shasum -a 256 "${TARBALL_PATH}" | awk '{print $1}')"
  if [[ "${ACTUAL_SHA}" != "${EXPECTED_SHA}" ]]; then
    echo "Checksum mismatch for ${TARBALL_NAME}: expected ${EXPECTED_SHA}, got ${ACTUAL_SHA}" >&2
    exit 1
  fi

  rm -rf "${ROOT_DIR}/.tools/node"
  mkdir -p "${ROOT_DIR}/.tools/node"
  tar -xzf "${TARBALL_PATH}" -C "${ROOT_DIR}/.tools/node" --strip-components=1
  echo "Installed Node.js $("${ROOT_DIR}/.tools/node/bin/node" --version) into .tools/node"
else
  echo "Node.js already installed: $("${ROOT_DIR}/.tools/node/bin/node" --version)"
fi

# 2. Install workspace-isolated uv binary (used only to fetch & manage Python 3.11 + .venv inside workspace)
if [[ ! -x "${ROOT_DIR}/.tools/bin/uv" ]]; then
  echo "Downloading uv into .tools/bin..."
  UV_TARBALL="${DOWNLOAD_DIR}/uv-${UV_ARCH}.tar.gz"
  curl -fsSL "https://github.com/astral-sh/uv/releases/latest/download/uv-${UV_ARCH}.tar.gz" -o "${UV_TARBALL}"
  tar -xzf "${UV_TARBALL}" -C "${ROOT_DIR}/.tools/bin" --strip-components=1
  chmod +x "${ROOT_DIR}/.tools/bin/uv" "${ROOT_DIR}/.tools/bin/uvx" 2>/dev/null || chmod +x "${ROOT_DIR}/.tools/bin/uv"
fi

# 3. Install Python 3.11 into .tools/python and create .venv
echo "Installing Python 3.11 into .tools/python..."
"${ROOT_DIR}/.tools/bin/uv" python install 3.11

if [[ ! -d "${ROOT_DIR}/.venv" ]]; then
  echo "Creating Python 3.11 virtualenv at .venv..."
  "${ROOT_DIR}/.tools/bin/uv" venv "${ROOT_DIR}/.venv" --python 3.11 --seed
fi

echo "Workspace runtimes ready:"
echo "  Python: $("${ROOT_DIR}/.venv/bin/python" --version)"
echo "  Node:   $("${ROOT_DIR}/.tools/node/bin/node" --version)"
echo "  npm:    $("${ROOT_DIR}/.tools/node/bin/npm" --version)"
