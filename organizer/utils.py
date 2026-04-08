"""유틸리티 모듈 - 파일 이동, 로깅, 필터링"""

import shutil
import logging
from pathlib import Path
from datetime import datetime

from .config import EXCLUDED_PREFIXES

logger = logging.getLogger("organizer")


def setup_logging(verbose: bool = False) -> None:
    """콘솔 로거를 설정한다."""
    level = logging.DEBUG if verbose else logging.INFO
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", datefmt="%H:%M:%S"))
    logger.setLevel(level)
    logger.addHandler(handler)


def is_excluded(path: Path) -> bool:
    """시스템 파일이나 숨김 파일인지 확인한다."""
    name = path.name.lower()
    return any(name.startswith(p) for p in EXCLUDED_PREFIXES)


def safe_move(src: Path, dest_dir: Path, operation=None) -> Path | None:
    """파일을 안전하게 이동한다. 동일 이름 충돌 시 번호를 붙인다.
    파일 메타데이터(날짜 등)를 보존한다.

    Args:
        src: 원본 파일 경로.
        dest_dir: 대상 디렉토리.
        operation: 이력 기록용 Operation 객체. 제공되면 이동 성공 시 기록.
    """
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / src.name

    if dest.exists():
        stem = src.stem
        suffix = src.suffix
        counter = 1
        while dest.exists():
            dest = dest_dir / f"{stem} ({counter}){suffix}"
            counter += 1

    try:
        # shutil.move는 메타데이터를 보존함
        shutil.move(str(src), str(dest))
        logger.info("  %s → %s", src.name, dest.relative_to(src.parent.parent) if dest_dir.parent == src.parent.parent else dest_dir.name)

        if operation is not None:
            from .history import record_move
            record_move(operation, src, dest)

        return dest
    except Exception as e:
        logger.error("  이동 실패: %s (%s)", src.name, e)
        return None


def get_file_month(path: Path) -> str:
    """파일의 수정일 기준 YYYY-MM 문자열을 반환한다."""
    mtime = datetime.fromtimestamp(path.stat().st_mtime)
    return mtime.strftime("%Y-%m")


def get_file_age_days(path: Path) -> int:
    """파일의 수정일 기준 경과 일수를 반환한다."""
    mtime = datetime.fromtimestamp(path.stat().st_mtime)
    return (datetime.now() - mtime).days


def format_size(size_bytes: int) -> str:
    """바이트를 읽기 쉬운 형식으로 변환한다."""
    for unit in ("B", "KB", "MB", "GB"):
        if size_bytes < 1024:
            return f"{size_bytes:.1f}{unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f}TB"
