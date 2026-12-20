#!/usr/bin/env bash
# Source this script (in bash or zsh) to activate workspace-isolated runtimes & caches:
#   source scripts/env.sh

if [[ -n "${ZSH_VERSION:-}" ]]; then
  _ENV_SCRIPT_PATH="${(%):-%x}"
  if [[ "${ZSH_EVAL_CONTEXT:-}" != *:file* ]]; then
    echo "Please source this script instead of executing it: source scripts/env.sh" >&2
    return 1 2>/dev/null || exit 1
  fi
elif [[ -n "${BASH_VERSION:-}" ]]; then
  _ENV_SCRIPT_PATH="${BASH_SOURCE[0]}"
  if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
    echo "Please source this script instead of executing it: source scripts/env.sh" >&2
    exit 1
  fi
else
  _ENV_SCRIPT_PATH="$0"
fi

SCRIPT_DIR="$(cd "$(dirname "${_ENV_SCRIPT_PATH}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
unset _ENV_SCRIPT_PATH

export SHAADISETU_ROOT="${ROOT_DIR}"

# Route all tool, package, and build caches strictly inside the workspace
export XDG_CACHE_HOME="${ROOT_DIR}/.cache/xdg"
export XDG_DATA_HOME="${ROOT_DIR}/.cache/xdg-data"
export PIP_CACHE_DIR="${ROOT_DIR}/.cache/pip"
export UV_CACHE_DIR="${ROOT_DIR}/.cache/uv"
export UV_PYTHON_INSTALL_DIR="${ROOT_DIR}/.tools/python"
export UV_PYTHON_BIN_DIR="${ROOT_DIR}/.tools/bin"
export npm_config_cache="${ROOT_DIR}/.cache/npm"
export npm_config_userconfig="${ROOT_DIR}/.cache/npmrc"
export npm_config_update_notifier="false"
export VITE_CACHE_DIR="${ROOT_DIR}/.cache/vite"
export TMPDIR="${ROOT_DIR}/.cache/tmp"
export TF_PLUGIN_CACHE_DIR="${ROOT_DIR}/.cache/terraform"
export AWS_CONFIG_FILE="${ROOT_DIR}/.local-data/aws/config"
export AWS_SHARED_CREDENTIALS_FILE="${ROOT_DIR}/.local-data/aws/credentials"
export AWS_DEFAULT_REGION="${AWS_DEFAULT_REGION:-ap-south-1}"
export DOCKER_CONFIG="${ROOT_DIR}/.local-data/docker"

mkdir -p \
  "${XDG_CACHE_HOME}" \
  "${XDG_DATA_HOME}" \
  "${PIP_CACHE_DIR}" \
  "${UV_CACHE_DIR}" \
  "${UV_PYTHON_INSTALL_DIR}" \
  "${UV_PYTHON_BIN_DIR}" \
  "${npm_config_cache}" \
  "${VITE_CACHE_DIR}" \
  "${TMPDIR}" \
  "${TF_PLUGIN_CACHE_DIR}" \
  "${ROOT_DIR}/.local-data/aws" \
  "${ROOT_DIR}/.local-data/docker"

# Prepend workspace-isolated Node.js 22 LTS, uv, and Python 3.11 virtualenv to PATH
if [[ -d "${ROOT_DIR}/.tools/node/bin" ]]; then
  export PATH="${ROOT_DIR}/.tools/node/bin:${PATH}"
fi

if [[ -d "${ROOT_DIR}/.tools/bin" ]]; then
  export PATH="${ROOT_DIR}/.tools/bin:${PATH}"
fi

if [[ -f "${ROOT_DIR}/.venv/bin/activate" ]]; then
  # shellcheck disable=SC1091
  source "${ROOT_DIR}/.venv/bin/activate"
fi
