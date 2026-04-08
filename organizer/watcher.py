"""실시간 감시 모듈 - 다운로드 폴더 변경 감지"""

import time
import logging
from pathlib import Path

from .config import DOWNLOADS_DIR
from .classifier import classify_single

logger = logging.getLogger("organizer")

# watchdog은 cli.py에서 설치를 보장함
WATCHDOG_AVAILABLE = False
try:
    from watchdog.observers import Observer
    from watchdog.events import FileSystemEventHandler, FileCreatedEvent, FileMovedEvent
    WATCHDOG_AVAILABLE = True
except ImportError:
    pass


if WATCHDOG_AVAILABLE:
    class _DownloadHandler(FileSystemEventHandler):
        """새 파일 생성/이동 이벤트를 처리한다."""

        def _handle(self, path_str: str) -> None:
            filepath = Path(path_str)
            # 루트 폴더의 파일만 처리 (하위폴더 파일은 무시)
            if filepath.parent != DOWNLOADS_DIR:
                return
            # 파일 쓰기 완료 대기 (브라우저 다운로드 등)
            time.sleep(1)
            if filepath.exists():
                result = classify_single(filepath)
                if result:
                    logger.info("[실시간] %s → %s", filepath.name, result)

        def on_created(self, event: FileCreatedEvent) -> None:
            if not event.is_directory:
                self._handle(event.src_path)

        def on_moved(self, event: FileMovedEvent) -> None:
            if not event.is_directory:
                self._handle(event.dest_path)


def watch(poll_interval: float = 1.0) -> None:
    """다운로드 폴더를 실시간 감시한다. Ctrl+C로 종료."""
    if not WATCHDOG_AVAILABLE:
        logger.error("watchdog 패키지가 필요합니다. 설치 중 오류가 발생했습니다.")
        return

    logger.info("실시간 감시를 시작합니다: %s", DOWNLOADS_DIR)
    logger.info("새 파일이 감지되면 자동으로 분류합니다. (Ctrl+C로 종료)")

    observer = Observer()
    observer.schedule(_DownloadHandler(), str(DOWNLOADS_DIR), recursive=False)
    observer.start()

    try:
        while True:
            time.sleep(poll_interval)
    except KeyboardInterrupt:
        logger.info("\n감시를 종료합니다.")
        observer.stop()
    observer.join()
