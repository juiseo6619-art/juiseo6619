"""CLI 모듈 - 명령행 인터페이스"""

import sys
import os
import subprocess
import argparse
import logging

# Windows 콘솔 UTF-8 출력 설정
if sys.platform == "win32":
    os.system("")  # ANSI escape 활성화
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from .config import DOWNLOADS_DIR, ARCHIVE_AGE_DAYS

logger = logging.getLogger("organizer")

REQUIRED_PACKAGES = ["watchdog"]


def _ensure_dependencies() -> None:
    """필요한 패키지가 없으면 자동 설치한다."""
    missing = []
    for pkg in REQUIRED_PACKAGES:
        try:
            __import__(pkg)
        except ImportError:
            missing.append(pkg)

    if missing:
        print(f"필요한 패키지를 설치합니다: {', '.join(missing)}")
        subprocess.check_call([sys.executable, "-m", "pip", "install", *missing, "-q"])
        print("설치 완료!")


def _print_summary(stats: dict[str, int], action: str) -> None:
    """작업 결과 요약을 출력한다."""
    if not stats:
        return
    total = sum(stats.values())
    print(f"\n{'='*50}")
    print(f"  {action} 요약: 총 {total}개 파일")
    print(f"{'='*50}")
    for category, count in sorted(stats.items(), key=lambda x: -x[1]):
        bar = "█" * min(count, 40)
        print(f"  {category:<15} {count:>4}개  {bar}")
    print(f"{'='*50}")


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="download-organizer",
        description="다운로드 폴더 정리 도구",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="상세 로그 출력")

    sub = parser.add_subparsers(dest="command", required=True)

    # classify 명령
    cls_parser = sub.add_parser("classify", help="파일을 카테고리별로 분류")
    cls_parser.add_argument("--dry-run", action="store_true", help="실제 이동 없이 미리보기")

    # archive 명령
    arc_parser = sub.add_parser("archive", help="오래된 파일을 아카이빙")
    arc_parser.add_argument("--days", type=int, default=ARCHIVE_AGE_DAYS,
                            help=f"아카이빙 기준 일수 (기본: {ARCHIVE_AGE_DAYS}일)")
    arc_parser.add_argument("--dry-run", action="store_true", help="실제 이동 없이 미리보기")

    # reorganize 명령
    reorg_parser = sub.add_parser("reorganize", help="기존 분류 파일을 월별 폴더로 재정리")
    reorg_parser.add_argument("--dry-run", action="store_true", help="실제 이동 없이 미리보기")

    # watch 명령
    sub.add_parser("watch", help="실시간 파일 분류 감시 시작")

    # history 명령
    hist_parser = sub.add_parser("history", help="파일 이동 이력 조회")
    hist_parser.add_argument("-n", "--limit", type=int, default=10, help="표시할 이력 수 (기본: 10)")
    hist_parser.add_argument("--all", action="store_true", help="되돌린 이력도 포함")
    hist_parser.add_argument("--filter", choices=["classify", "archive", "reorganize", "watch"],
                             dest="cmd_filter", help="특정 명령 이력만 표시")

    # undo 명령
    undo_parser = sub.add_parser("undo", help="마지막 작업을 되돌리기")
    undo_parser.add_argument("--id", type=str, default=None, help="되돌릴 작업 ID (미지정 시 마지막 작업)")
    undo_parser.add_argument("--dry-run", action="store_true", help="실제 되돌리기 없이 미리보기")

    # status 명령
    sub.add_parser("status", help="다운로드 폴더 현황 조회")

    args = parser.parse_args()

    # 의존성 확인 (watch 명령일 때만)
    if args.command == "watch":
        _ensure_dependencies()
        # watchdog import를 다시 시도
        import importlib
        from . import watcher
        importlib.reload(watcher)

    from .utils import setup_logging
    setup_logging(args.verbose)

    if args.command == "classify":
        from .classifier import classify_files
        stats = classify_files(dry_run=args.dry_run)
        _print_summary(stats, "분류 미리보기" if args.dry_run else "분류")

    elif args.command == "reorganize":
        from .classifier import reorganize_existing
        stats = reorganize_existing(dry_run=args.dry_run)
        _print_summary(stats, "재정리 미리보기" if args.dry_run else "재정리")

    elif args.command == "archive":
        from .archiver import archive_old_files
        stats = archive_old_files(age_days=args.days, dry_run=args.dry_run)
        _print_summary(stats, "아카이빙 미리보기" if args.dry_run else "아카이빙")

    elif args.command == "watch":
        from .watcher import watch
        watch()

    elif args.command == "history":
        _show_history(limit=args.limit, show_all=args.all, command_filter=args.cmd_filter)

    elif args.command == "undo":
        _run_undo(operation_id=args.id, dry_run=args.dry_run)

    elif args.command == "status":
        _show_status()


def _show_history(limit: int, show_all: bool, command_filter: str | None) -> None:
    """이력을 테이블 형태로 출력한다."""
    from .history import load_operations

    status_filter = None if show_all else "completed"
    operations = load_operations(limit=limit, status_filter=status_filter,
                                 command_filter=command_filter)

    if not operations:
        print("이력이 없습니다.")
        return

    print(f"\n{'ID':<22} {'시간':<20} {'명령':<12} {'파일수':>5}  {'상태'}")
    print("─" * 70)

    COMMAND_LABELS = {"classify": "분류", "archive": "아카이빙", "reorganize": "재정리", "watch": "실시간"}

    for op in operations:
        status_display = "완료" if op.status == "completed" else "되돌림"
        cmd_label = COMMAND_LABELS.get(op.command, op.command)
        print(f"  {op.id:<22} {op.timestamp:<20} {cmd_label:<10} {len(op.moves):>5}개  {status_display}")

    print(f"\n총 {len(operations)}개 이력 표시")
    print("되돌리기: python main.py undo [--id <ID>]")


def _run_undo(operation_id: str | None, dry_run: bool) -> None:
    """되돌리기를 실행하고 결과를 출력한다."""
    from pathlib import Path
    from .history import undo_operation, get_operation_by_id, load_operations

    # 대상 Operation 찾기
    if operation_id:
        target = get_operation_by_id(operation_id)
    else:
        ops = load_operations(limit=1, status_filter="completed")
        target = ops[0] if ops else None

    if target is None:
        print("되돌릴 작업이 없습니다.")
        return

    if target.status == "undone":
        print(f"이미 되돌린 작업입니다. (되돌린 시각: {target.undone_at})")
        return

    COMMAND_LABELS = {"classify": "분류", "archive": "아카이빙", "reorganize": "재정리", "watch": "실시간"}
    cmd_label = COMMAND_LABELS.get(target.command, target.command)

    print(f"\n되돌릴 작업: {target.id} ({cmd_label}, {len(target.moves)}개 파일)")
    print("─" * 60)
    for move in target.moves:
        dest_name = Path(move.dest).name
        src_rel = move.src.replace(str(DOWNLOADS_DIR), "Downloads")
        print(f"  {dest_name} → {src_rel}")

    if dry_run:
        print(f"\n[미리보기] 실제 되돌리기는 수행하지 않았습니다.")
        return

    success, failed, warnings = undo_operation(operation_id=target.id)

    if warnings:
        print()
        for w in warnings:
            print(f"  ! {w}")

    print(f"\n{'='*50}")
    print(f"  되돌리기 완료: 성공 {success}개, 실패 {failed}개")
    print(f"{'='*50}")


def _show_status() -> None:
    """다운로드 폴더 현황을 보여준다."""
    from .config import get_category, ARCHIVE_DIR
    from .utils import is_excluded, get_file_age_days, format_size
    from collections import defaultdict

    print(f"\n📂 다운로드 폴더: {DOWNLOADS_DIR}")
    print(f"{'='*60}")

    # 루트 파일 분석
    root_files = [f for f in DOWNLOADS_DIR.iterdir() if f.is_file() and not is_excluded(f)]
    category_stats: dict[str, list] = defaultdict(list)

    for f in root_files:
        cat = get_category(f.suffix)
        category_stats[cat].append(f)

    if root_files:
        print(f"\n  미분류 파일 ({len(root_files)}개):")
        for cat, files in sorted(category_stats.items(), key=lambda x: -len(x[1])):
            total_size = sum(f.stat().st_size for f in files)
            print(f"    {cat:<15} {len(files):>4}개  ({format_size(total_size)})")
    else:
        print("\n  미분류 파일 없음 (깔끔합니다!)")

    # 하위폴더 현황
    subdirs = [d for d in DOWNLOADS_DIR.iterdir()
               if d.is_dir() and not d.name.startswith(".")]
    if subdirs:
        print(f"\n  하위폴더:")
        for d in sorted(subdirs, key=lambda x: x.name):
            files = list(d.rglob("*"))
            file_count = sum(1 for f in files if f.is_file())
            total_size = sum(f.stat().st_size for f in files if f.is_file())
            print(f"    {d.name:<20} {file_count:>4}개  ({format_size(total_size)})")

    # 아카이빙 대상 파일 수
    old_count = sum(1 for f in root_files if get_file_age_days(f) >= ARCHIVE_AGE_DAYS)
    if old_count:
        print(f"\n  ⏰ {ARCHIVE_AGE_DAYS}일 이상 된 미분류 파일: {old_count}개")

    print(f"{'='*60}")
