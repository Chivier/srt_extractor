"""Test utilities for environment setup and cleanup."""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

TEST_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = TEST_DIR.parent
SRC_DIR = PROJECT_ROOT / "src"
DATA_DIR = TEST_DIR / "data"
LOG_FILE = PROJECT_ROOT / "oss_upload_log.csv"
OUTPUT_DIR = PROJECT_ROOT / "srt_files"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


def add_test_dir_to_path() -> None:
    """Ensure the test directory is available on sys.path."""
    if str(TEST_DIR) not in sys.path:
        sys.path.insert(0, str(TEST_DIR))


def reset_environment() -> None:
    """Remove log/output artifacts so each test starts clean."""
    if LOG_FILE.exists():
        LOG_FILE.unlink()

    if OUTPUT_DIR.exists():
        for item in OUTPUT_DIR.iterdir():
            if item.is_dir():
                shutil.rmtree(item)
            else:
                item.unlink()
    else:
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


__all__ = [
    "add_test_dir_to_path",
    "reset_environment",
    "PROJECT_ROOT",
    "DATA_DIR",
]
