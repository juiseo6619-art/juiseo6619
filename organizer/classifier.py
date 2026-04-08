"""분류 모듈 - 확장자 기반 파일 분류 (월별 하위폴더 포함)"""

import logging
from pathlib import Path
from collections import defaultdict

from .config import DOWNLOADS_DIR, CATEGORIES, get_category
from .utils import is_excluded, safe_move, get_file_month

logger = logging.getLogger("organizer")

# 카테고리 폴더명 집합 (재정리 시 사용)
CATEGORY_NAMES = set(CATEGORIES.keys()) | {"Others"}


def classify_files(dry_run: bool = False) -> dict[str, int]:
    """다운로드 폴더 루트의 파일들을 카테고리/월별 하위폴더로 분류한다.

    구조: Downloads/카테고리/YYYY-MM/파일
    """
    from .history import track_operation

    stats: dict[str, int] = defaultdict(int)
    files = [f for f in DOWNLOADS_DIR.iterdir() if f.is_file() and not is_excluded(f)]

    if not files:
        logger.info("분류할 파일이 없습니다.")
        return dict(stats)

    mode_label = "[미리보기]" if dry_run else "[분류]"
    logger.info("%s %d개 파일을 분류합니다...", mode_label, len(files))

    with track_operation("classify", dry_run=dry_run) as op:
        for filepath in sorted(files, key=lambda f: f.name):
            category = get_category(filepath.suffix)
            month = get_file_month(filepath)
            dest_dir = DOWNLOADS_DIR / category / month

            if dry_run:
                logger.info("  %s → %s/%s/", filepath.name, category, month)
            else:
                safe_move(filepath, dest_dir, operation=op)

            stats[category] += 1

    return dict(stats)


def reorganize_existing(dry_run: bool = False) -> dict[str, int]:
    """이미 카테고리 폴더에 있는 파일들을 월별 하위폴더로 재정리한다."""
    from .history import track_operation

    stats: dict[str, int] = defaultdict(int)

    with track_operation("reorganize", dry_run=dry_run) as op:
        for category_name in sorted(CATEGORY_NAMES):
            category_dir = DOWNLOADS_DIR / category_name
            if not category_dir.is_dir():
                continue

            files = [f for f in category_dir.iterdir() if f.is_file() and not is_excluded(f)]
            if not files:
                continue

            mode_label = "[미리보기]" if dry_run else "[재정리]"
            logger.info("%s %s/ 폴더: %d개 파일", mode_label, category_name, len(files))

            for filepath in sorted(files, key=lambda f: f.name):
                month = get_file_month(filepath)
                dest_dir = category_dir / month

                if dry_run:
                    logger.info("  %s → %s/%s/", filepath.name, category_name, month)
                else:
                    safe_move(filepath, dest_dir, operation=op)

                stats[category_name] += 1

    if not stats:
        logger.info("재정리할 파일이 없습니다. (이미 월별 정리 완료)")

    return dict(stats)


def classify_single(filepath: Path) -> str | None:
    """단일 파일을 분류하고 이동한다. (실시간 감시용)"""
    from .history import track_operation

    if not filepath.is_file() or is_excluded(filepath):
        return None

    category = get_category(filepath.suffix)
    month = get_file_month(filepath)
    dest_dir = DOWNLOADS_DIR / category / month

    with track_operation("watch") as op:
        result = safe_move(filepath, dest_dir, operation=op)

    return f"{category}/{month}" if result else None
