#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "${REPO_DIR}"

if [[ "$(uname -s)" == "Darwin" ]]; then
  export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
  if [[ -x "/opt/homebrew/bin/python3" ]]; then
    PYTHON_BIN="/opt/homebrew/bin/python3"
  elif [[ -x "/usr/local/bin/python3" ]]; then
    PYTHON_BIN="/usr/local/bin/python3"
  else
    echo "오류: Homebrew python3를 찾을 수 없습니다. 'brew install python python-tk'를 실행해 주세요." >&2
    exit 1
  fi
else
  PYTHON_BIN="/usr/bin/python3"
  if [[ ! -x "${PYTHON_BIN}" ]]; then
    PYTHON_BIN="$(command -v python3)"
  fi
fi

if ! "${PYTHON_BIN}" -c "import tkinter" 2>/dev/null; then
  echo "오류: ${PYTHON_BIN} 에 tkinter가 설치되어 있지 않습니다." >&2
  if [[ "$(uname -s)" == "Darwin" ]]; then
    echo "터미널에서 실행: brew install python-tk" >&2
  else
    echo "터미널에서 실행: ./install.sh" >&2
  fi
  exit 1
fi

echo "실행 파이썬: ${PYTHON_BIN}"
exec "${PYTHON_BIN}" "${REPO_DIR}/sync_movies_gui.py" "$@"