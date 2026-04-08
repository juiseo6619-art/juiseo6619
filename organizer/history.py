"""이력 관리 모듈 - 파일 이동 기록 및 되돌리기"""

import json
import shutil
import logging
import secrets
from datetime import datetime
from pathlib import Path
from dataclasses import dataclass, field, asdict
from contextlib import contextmanager

from .config import HISTORY_DIR, HISTORY_FILE, DOWNLOADS_DIR

logger = logging.getLogger("organizer")


@dataclass
class MoveRecord:
    """단일 파일 이동 기록."""
    src: str
    dest: str
    size_bytes: int
    mtime: float


@dataclass
class Operation:
    """하나의 명령 실행에서 발생한 이동 묶음."""
    id: str
    timestamp: str
    command: str
    dry_run: bool = False
    status: str = "completed"
    moves: list[MoveRecord] = field(default_factory=list)
    undone_at: str | None = None

    def to_json_line(self) -> str:
        data = asdict(self)
        return json.dumps(data, ensure_ascii=False)

    @classmethod
    def from_json_line(cls, line: str) -> "Operation":
        data = json.loads(line)
        moves = [MoveRecord(**m) for m in data.pop("moves", [])]
        return cls(**data, moves=moves)


def _generate_operation_id() -> str:
    now = datetime.now()
    return f"{now.strftime('%Y%m%d_%H%M%S')}_{secrets.token_hex(2)}"


def record_move(operation: "Operation", src: Path, dest: Path) -> None:
    """Operation에 단일 MoveRecord를 추가한다."""
    stat = dest.stat()
    operation.moves.append(MoveRecord(
        src=str(src),
        dest=str(dest),
        size_bytes=stat.st_size,
        mtime=stat.st_mtime,
    ))


def _append_operation(operation: Operation) -> None:
    """Operation을 history.jsonl에 한 줄로 추가 기록한다."""
    HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    with open(HISTORY_FILE, "a", encoding="utf-8") as f:
        f.write(operation.to_json_line() + "\n")


@contextmanager
def track_operation(command: str, dry_run: bool = False):
    """블록 안에서 발생하는 모든 파일 이동을 하나의 Operation으로 묶는다.

    dry_run=True이면 이력에 기록하지 않는다.
    """
    op = Operation(
        id=_generate_operation_id(),
        timestamp=datetime.now().isoformat(timespec="seconds"),
        command=command,
        dry_run=dry_run,
    )
    try:
        yield op
    finally:
        if not dry_run and op.moves:
            _append_operation(op)
            logger.debug("이력 기록: %s (%d개 파일)", op.id, len(op.moves))


def load_operations(
    limit: int = 20,
    status_filter: str | None = None,
    command_filter: str | None = None,
) -> list[Operation]:
    """이력 파일에서 Operation 목록을 최신순으로 로드한다."""
    if not HISTORY_FILE.exists():
        return []

    operations = []
    with open(HISTORY_FILE, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                op = Operation.from_json_line(line)
            except (json.JSONDecodeError, TypeError, KeyError):
                logger.debug("손상된 이력 줄 건너뜀")
                continue

            if status_filter and op.status != status_filter:
                continue
            if command_filter and op.command != command_filter:
                continue
            operations.append(op)

    operations.reverse()
    return operations[:limit]


def get_operation_by_id(operation_id: str) -> Operation | None:
    """ID로 특정 Operation을 찾는다."""
    if not HISTORY_FILE.exists():
        return None

    with open(HISTORY_FILE, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                op = Operation.from_json_line(line)
                if op.id == operation_id:
                    return op
            except (json.JSONDecodeError, TypeError, KeyError):
                continue
    return None


def _update_operation_status(operation_id: str, status: str, undone_at: str) -> None:
    """기존 Operation의 status를 갱신한다."""
    if not HISTORY_FILE.exists():
        return

    lines = []
    with open(HISTORY_FILE, "r", encoding="utf-8") as f:
        for line in f:
            stripped = line.strip()
            if not stripped:
                lines.append(line)
                continue
            try:
                op = Operation.from_json_line(stripped)
                if op.id == operation_id:
                    op.status = status
                    op.undone_at = undone_at
                    lines.append(op.to_json_line() + "\n")
                else:
                    lines.append(line)
            except (json.JSONDecodeError, TypeError, KeyError):
                lines.append(line)

    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        f.writelines(lines)


def _cleanup_empty_dirs(dir_path: Path, stop_at: Path) -> None:
    """디렉토리가 비었으면 삭제. stop_at까지만 거슬러 올라간다."""
    current = dir_path
    while current != stop_at and current.is_relative_to(stop_at):
        try:
            if current.is_dir() and not any(current.iterdir()):
                current.rmdir()
                logger.debug("빈 폴더 삭제: %s", current.name)
            else:
                break
        except OSError:
            break
        current = current.parent


def undo_operation(operation_id: str | None = None) -> tuple[int, int, list[str]]:
    """Operation을 되돌린다 (파일들을 원래 위치로 복원).

    Args:
        operation_id: 되돌릴 Operation ID. None이면 가장 최근 completed Operation.

    Returns:
        (성공 수, 실패 수, 경고 메시지 목록)
    """
    if operation_id:
        target = get_operation_by_id(operation_id)
    else:
        ops = load_operations(limit=1, status_filter="completed")
        target = ops[0] if ops else None

    if target is None:
        return 0, 0, ["되돌릴 작업이 없습니다."]

    if target.status == "undone":
        return 0, 0, [f"이미 되돌린 작업입니다. (되돌린 시각: {target.undone_at})"]

    success = 0
    failed = 0
    warnings: list[str] = []

    # 역순으로 되돌리기
    for move in reversed(target.moves):
        dest = Path(move.dest)
        src = Path(move.src)

        # 1. dest 파일 존재 확인
        if not dest.exists():
            warnings.append(f"파일 없음 (건너뜀): {dest.name}")
            failed += 1
            continue

        # 2. 무결성 검증 (경고만)
        try:
            stat = dest.stat()
            if stat.st_size != move.size_bytes:
                warnings.append(f"크기 변경됨: {dest.name} ({move.size_bytes} → {stat.st_size})")
            if abs(stat.st_mtime - move.mtime) > 1.0:
                warnings.append(f"수정됨: {dest.name}")
        except OSError:
            pass

        # 3. 원래 위치로 복원
        src_dir = src.parent
        src_dir.mkdir(parents=True, exist_ok=True)

        restore_path = src
        if restore_path.exists():
            stem = src.stem
            suffix = src.suffix
            counter = 1
            while restore_path.exists():
                restore_path = src_dir / f"{stem} ({counter}){suffix}"
                counter += 1
            warnings.append(f"이름 충돌로 변경: {src.name} → {restore_path.name}")

        try:
            shutil.move(str(dest), str(restore_path))
            logger.info("  %s → %s", dest.name, restore_path.relative_to(DOWNLOADS_DIR) if restore_path.is_relative_to(DOWNLOADS_DIR) else restore_path)
            success += 1

            # 4. 빈 폴더 정리
            _cleanup_empty_dirs(dest.parent, DOWNLOADS_DIR)
        except Exception as e:
            warnings.append(f"이동 실패: {dest.name} ({e})")
            failed += 1

    # 5. 상태 갱신
    if success > 0:
        _update_operation_status(
            target.id,
            status="undone",
            undone_at=datetime.now().isoformat(timespec="seconds"),
        )

    return success, failed, warnings
