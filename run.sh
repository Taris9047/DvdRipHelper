#!/usr/bin/env bash
set -euo pipefail

# Making sure rsync is newest one from Homebrew
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"

REPO_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "${REPO_DIR}"

PYTHON_BIN="/usr/bin/python3"
if [[ ! -x "${PYTHON_BIN}" ]]; then
  PYTHON_BIN="$(command -v python3)"
fi

if ! "${PYTHON_BIN}" -c "import tkinter" 2>/dev/null; then
  echo "오류: tkinter가 설치되어 있지 않습니다. 먼저 ./install.sh 를 실행해 주세요." >&2
  exit 1
fi

exec "${PYTHON_BIN}" "${REPO_DIR}/sync_movies_gui.py" "$@"