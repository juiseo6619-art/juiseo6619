"""아카이빙 모듈 - 오래된 파일을 Archive 폴더로 이동"""

import logging
from pathlib import Path
from collections import defaultdict

from .config import DOWNLOADS_DIR, ARCHIVE_DIR, ARCHIVE_AGE_DAYS
from .utils import is_excluded, safe_move, get_file_age_days, format_size

logger = logging.getLogger("organizer")


def archive_old_files(age_days: int = ARCHIVE_AGE_DAYS, dry_run: bool = False) -> dict[str, int]:
    """지정 일수 이상 된 파일을 Archive 폴더로 이동한다.

    다운로드 폴더 루트와 카테고리 하위폴더 모두 검색한다.

    Args:
        age_days: 이 일수 이상 된 파일을 아카이빙한다.
        dry_run: True이면 실제 이동 없이 미리보기만 한다.

    Returns:
        원본 위치별 아카이빙된(될) 파일 수.
    """
    stats: dict[str, int] = defaultdict(int)
    total_size = 0

    # 루트 파일 + 하위폴더 내 파일 수집 (Archive 폴더 자체는 제외)
    targets: list[Path] = []
    for item in DOWNLOADS_DIR.rglob("*"):
        if not item.is_file():
            continue
        if is_excluded(item):
            continue
        # Archive 폴더 내 파일은 건너뜀
        try:
            item.relative_to(ARCHIVE_DIR)
            continue
        except ValueError:
            pass

        if get_file_age_days(item) >= age_days:
            targets.append(item)

    if not targets:
        logger.info("%d일 이상 된 파일이 없습니다.", age_days)
        return dict(stats)

    from .history import track_operation

    mode_label = "[미리보기]" if dry_run else "[아카이빙]"
    logger.info("%s %d일 이상 된 파일 %d개를 아카이빙합니다...", mode_label, age_days, len(targets))

    with track_operation("archive", dry_run=dry_run) as op:
        for filepath in sorted(targets, key=lambda f: f.name):
            age = get_file_age_days(filepath)
            size = filepath.stat().st_size
            total_size += size

            # 원본의 상대 경로 구조를 Archive 안에서도 유지
            rel = filepath.relative_to(DOWNLOADS_DIR)
            dest_dir = ARCHIVE_DIR / rel.parent if rel.parent != Path(".") else ARCHIVE_DIR

            source_label = str(rel.parent) if rel.parent != Path(".") else "루트"

            if dry_run:
                logger.info("  %s (%d일, %s) → Archive/%s", filepath.name, age, format_size(size), rel.parent)
            else:
                safe_move(filepath, dest_dir, operation=op)

            stats[source_label] += 1

    logger.info("총 %s 크기의 파일 %d개 %s", format_size(total_size), len(targets),
                "이동 예정" if dry_run else "아카이빙 완료")
    return dict(stats)
