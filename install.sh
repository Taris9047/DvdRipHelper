#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "$0")" && pwd)"
APP_DIR="${HOME}/.local/share/applications"
DESKTOP_FILE="${APP_DIR}/dvdriphelper-sync.desktop"

echo "=== DvdRipHelper 설치를 시작합니다 ==="
echo "설치 경로: ${REPO_DIR}"

# 1. 배포판 감지 및 필수 패키지 설치
install_deps() {
  if command -v apt-get >/dev/null 2>&1; then
    echo "[1/3] Debian/Ubuntu/Linux Mint 계열 감지 (apt-get)"
    sudo apt-get update
    sudo apt-get install -y python3-tk rsync mkvtoolnix ffmpeg gvfs-backends
  elif command -v dnf >/dev/null 2>&1; then
    echo "[1/3] Fedora 계열 감지 (dnf)"
    sudo dnf install -y python3-tkinter rsync mkvtoolnix ffmpeg gvfs-smb
  else
    echo "[1/3] 지원하지 않는 패키지 관리자입니다. python3-tk, rsync, mkvtoolnix, ffmpeg를 수동으로 설치해 주세요."
  fi
}

install_deps

# 2. 스크립트 실행 권한 부여
echo "[2/3] 실행 권한 부여 중..."
chmod +x "${REPO_DIR}/run.sh" "${REPO_DIR}/install.sh"
[[ -f "${REPO_DIR}/sync_movies_gui.py" ]] && chmod +x "${REPO_DIR}/sync_movies_gui.py"
for sh_file in "${REPO_DIR}"/*.sh; do
  [[ -e "$sh_file" ]] && chmod +x "$sh_file"
done

# 3. GUI 앱 메뉴(.desktop) 등록
echo "[3/3] 데스크톱 앱 메뉴 등록 중..."
mkdir -p "${APP_DIR}"
cat > "${DESKTOP_FILE}" <<EOF
[Desktop Entry]
Type=Application
Name=DvdRipHelper - Movie Mirror Sync
Comment=DVD 리핑 및 NAS/USB 미러링 동기화 (rsync GUI)
Exec="${REPO_DIR}/run.sh"
Icon=folder-sync
Terminal=false
Categories=Utility;AudioVideo;
EOF
chmod +x "${DESKTOP_FILE}"

echo ""
echo "=== 설치 완료! ==="
echo "- 이제 앱 메뉴에서 'DvdRipHelper - Movie Mirror Sync'를 검색해 클릭 한 번으로 실행할 수 있습니다."
echo "- 터미널에서 실행하려면: ${REPO_DIR}/run.sh"