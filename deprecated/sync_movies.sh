#!/usr/bin/env bash
set -euo pipefail

# 사용법:
#   1) 실제 변경 전 미리보기 (강력 권장):
#      ./sync_movies.sh /원본/영화폴더 /대상/NAS_또는_USB폴더 --dry-run
#   2) 실제 미러링 동기화 실행:
#      ./sync_movies.sh /원본/영화폴더 /대상/NAS_또는_USB폴더

if [[ $# -lt 2 ]]; then
  echo "사용법: $0 <원본_폴더> <대상_폴더> [--dry-run]"
  exit 1
fi

SRC="${1%/}/"
DST="${2%/}/"
DRY_RUN=""

if [[ "${3:-}" == "--dry-run" ]]; then
  DRY_RUN="--dry-run"
  echo "[미리보기 모드] 실제 복사·삭제는 하지 않고 변경될 내역만 출력합니다."
fi

if [[ ! -d "$SRC" ]]; then
  echo "오류: 원본 폴더 '$SRC' 를 찾을 수 없습니다." >&2
  exit 1
fi

# 대상 폴더가 빈 상태이거나 실수로 잘못 마운트되지 않았는지 기본 확인
if [[ ! -d "$DST" ]]; then
  mkdir -p "$DST"
fi

# --delete : 원본에 없는 파일과 폴더를 대상에서도 삭제 (원드라이브/구글드라이브 미러링 방식)
# --delete-delay : 복사가 모두 끝난 뒤 삭제 진행 (도중 중단 시 안전)
# --modify-window=1 : SAMBA / exFAT / NTFS의 시간 오차(1~2초)로 인한 불필요한 재복사 방지
# --exclude : 썸네일이나 OS 숨김 파일 등 제외 (필요 없으면 제거 가능)
rsync -rthP --delete --delete-delay --modify-window=1 \
  --no-perms --no-owner --no-group \
  --exclude='.DS_Store' \
  --exclude='Thumbs.db' \
  $DRY_RUN \
  "$SRC" "$DST"

echo "미러링 동기화 완료!"