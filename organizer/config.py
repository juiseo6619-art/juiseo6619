"""설정 모듈 - 경로, 카테고리, 상수 관리"""

import os
from pathlib import Path

DOWNLOADS_DIR = Path(os.path.expanduser("~/Downloads"))
ARCHIVE_DIR = DOWNLOADS_DIR / "Archive"
ARCHIVE_AGE_DAYS = 90

# 이력 파일 경로 (Downloads 폴더 밖에 저장)
HISTORY_DIR = Path(os.path.expanduser("~/.download_organizer"))
HISTORY_FILE = HISTORY_DIR / "history.jsonl"

# 확장자별 카테고리 매핑
CATEGORIES = {
    "Images": {
        ".jpg", ".jpeg", ".png", ".gif", ".bmp", ".svg", ".webp",
        ".ico", ".tiff", ".tif", ".heic", ".heif", ".raw",
    },
    "Documents": {
        ".pdf", ".doc", ".docx", ".txt", ".rtf", ".odt",
        ".hwp", ".hwpx", ".hwt",
        ".xls", ".xlsx", ".csv", ".ods",
        ".ppt", ".pptx", ".odp",
        ".md", ".tex", ".epub",
    },
    "Videos": {
        ".mp4", ".avi", ".mkv", ".mov", ".wmv", ".flv",
        ".webm", ".m4v", ".mpg", ".mpeg", ".3gp",
    },
    "Audio": {
        ".mp3", ".wav", ".flac", ".aac", ".ogg", ".wma",
        ".m4a", ".opus", ".aiff",
    },
    "Archives": {
        ".zip", ".rar", ".7z", ".tar", ".gz", ".bz2",
        ".xz", ".iso", ".dmg",
    },
    "Programs": {
        ".exe", ".msi", ".deb", ".rpm", ".appimage",
        ".bat", ".sh", ".cmd",
    },
    "Code": {
        ".py", ".js", ".ts", ".html", ".css", ".json",
        ".xml", ".yaml", ".yml", ".sql", ".java", ".c",
        ".cpp", ".h", ".go", ".rs", ".rb", ".php",
        ".ipynb",
    },
}

# 시스템/숨김 파일 패턴
EXCLUDED_PREFIXES = (".", "~$", "desktop.ini", "thumbs.db")


def get_category(ext: str) -> str:
    """확장자로 카테고리를 반환한다. 매칭 없으면 'Others'."""
    ext_lower = ext.lower()
    for category, extensions in CATEGORIES.items():
        if ext_lower in extensions:
            return category
    return "Others"
