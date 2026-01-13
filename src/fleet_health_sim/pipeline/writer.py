# =============================================================================
# Fleet Health Simulator - Rotating JSONL Writer
# =============================================================================
# This module implements a file writer with automatic rotation.
#
# ROTATION STRATEGIES:
# 1. Size-based: Rotate when file exceeds size threshold
# 2. Time-based: Rotate after time interval (optional)
#
# FILE NAMING:
# - Active file: {base_path}.jsonl
# - Rotated file: {base_path}.{timestamp}.jsonl
# - Compressed:   {base_path}.{timestamp}.jsonl.gz
#
# WHY JSONL?
# - One record per line = easy to parse line-by-line
# - No need to load entire file into memory
# - Can process with unix tools (grep, head, tail)
# - Append-only = good for streaming
# =============================================================================

from __future__ import annotations

import gzip
import logging
import os
import shutil
import time
from datetime import datetime
from pathlib import Path
from typing import Optional, TextIO

logger = logging.getLogger(__name__)


class RotatingJSONLWriter:
    """
    Writes JSONL data with automatic file rotation.

    The writer maintains an active file and rotates it when:
    - File size exceeds max_size_mb, or
    - Time since last rotation exceeds rotate_interval_sec

    Rotated files can optionally be compressed with gzip.

    Thread Safety: NOT thread-safe. Use one writer per thread.

    Example:
        writer = RotatingJSONLWriter("./output/data", max_size_mb=100)
        writer.write('{"event": "data"}\\n')
        writer.write('{"event": "more"}\\n')
        writer.close()
    """

    def __init__(
        self,
        base_path: str,
        max_size_mb: int = 100,
        rotate_interval_sec: int = 0,
        compress: bool = False,
    ) -> None:
        """
        Initialize the rotating writer.

        Args:
            base_path: Base path for output files (without extension)
            max_size_mb: Rotate when file exceeds this size (MB)
            rotate_interval_sec: Rotate after this duration (0 = disabled)
            compress: Compress rotated files with gzip
        """
        self.base_path = Path(base_path)
        self.max_size_bytes = max_size_mb * 1024 * 1024
        self.rotate_interval_sec = rotate_interval_sec
        self.compress = compress

        # Current file state
        self._file: Optional[TextIO] = None
        self._current_size = 0
        self._last_rotation_time = time.time()
        self._files_written = 0

        # Ensure output directory exists
        self._ensure_directory()

        # Open initial file
        self._open_new_file()

        logger.info(
            f"Rotating JSONL writer initialized: "
            f"base_path={self.base_path}, max_size={max_size_mb}MB, "
            f"compress={compress}"
        )

    def _ensure_directory(self) -> None:
        """Create output directory if it doesn't exist."""
        directory = self.base_path.parent
        if not directory.exists():
            directory.mkdir(parents=True, exist_ok=True)
            logger.info(f"Created output directory: {directory}")

    def _get_active_path(self) -> Path:
        """Get path for the active (current) file."""
        return self.base_path.with_suffix(".jsonl")

    def _get_rotated_path(self) -> Path:
        """Get path for a rotated file with timestamp."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        suffix = ".jsonl.gz" if self.compress else ".jsonl"
        return self.base_path.parent / f"{self.base_path.stem}.{timestamp}{suffix}"

    def _open_new_file(self) -> None:
        """Open a new active file for writing."""
        path = self._get_active_path()
        self._file = open(path, "w", encoding="utf-8")
        self._current_size = 0
        self._last_rotation_time = time.time()
        logger.debug(f"Opened new file: {path}")

    def _should_rotate(self) -> bool:
        """Check if rotation is needed based on size or time."""
        # Size-based rotation
        if self._current_size >= self.max_size_bytes:
            return True

        # Time-based rotation (if enabled)
        if self.rotate_interval_sec > 0:
            elapsed = time.time() - self._last_rotation_time
            if elapsed >= self.rotate_interval_sec:
                return True

        return False

    def _rotate(self) -> None:
        """Rotate the current file and open a new one."""
        if self._file is None:
            return

        # Close current file
        self._file.close()

        # Rename to rotated path
        active_path = self._get_active_path()
        rotated_path = self._get_rotated_path()

        if self.compress:
            # Compress the file
            temp_path = active_path.with_suffix(".jsonl.tmp")
            active_path.rename(temp_path)
            with open(temp_path, "rb") as f_in:
                with gzip.open(rotated_path, "wb") as f_out:
                    shutil.copyfileobj(f_in, f_out)
            temp_path.unlink()
            logger.info(f"Rotated and compressed: {rotated_path}")
        else:
            # Just rename
            active_path.rename(rotated_path)
            logger.info(f"Rotated: {rotated_path}")

        self._files_written += 1

        # Open new file
        self._open_new_file()

    def write(self, data: str) -> int:
        """
        Write data to the file, rotating if necessary.

        Args:
            data: String data to write (should include newline)

        Returns:
            Number of bytes written
        """
        if self._file is None:
            raise RuntimeError("Writer is closed")

        # Check if rotation is needed before writing
        if self._should_rotate():
            self._rotate()

        # Write data
        bytes_written = self._file.write(data)
        self._current_size += bytes_written

        return bytes_written

    def flush(self) -> None:
        """Flush buffered data to disk."""
        if self._file is not None:
            self._file.flush()
            os.fsync(self._file.fileno())

    def close(self) -> None:
        """Close the writer and finalize output."""
        if self._file is not None:
            self._file.close()
            self._file = None

        # Rename final file to include timestamp if it has content
        active_path = self._get_active_path()
        if active_path.exists() and active_path.stat().st_size > 0:
            final_path = self._get_rotated_path()
            if self.compress:
                with open(active_path, "rb") as f_in:
                    with gzip.open(final_path, "wb") as f_out:
                        shutil.copyfileobj(f_in, f_out)
                active_path.unlink()
            else:
                active_path.rename(final_path)
            logger.info(f"Finalized: {final_path}")
            self._files_written += 1
        elif active_path.exists():
            # Empty file, just delete
            active_path.unlink()

        logger.info(f"Writer closed. Total files written: {self._files_written}")

    @property
    def current_file_size(self) -> int:
        """Get current file size in bytes."""
        return self._current_size

    @property
    def files_written(self) -> int:
        """Get count of files written (including rotations)."""
        return self._files_written

    def __enter__(self) -> "RotatingJSONLWriter":
        """Context manager entry."""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        """Context manager exit."""
        self.close()
