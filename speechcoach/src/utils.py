"""
Utility functions for SpeechCoach.

This module provides common utilities for WPM calculation, logging setup,
GPU monitoring, and other helper functions.
"""

import logging
import re
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import List, Tuple

try:
    import pynvml
    PYNVML_AVAILABLE = True
except ImportError:
    PYNVML_AVAILABLE = False


def calculate_wpm(text: str, duration_seconds: float) -> float:
    """
    Calculate words per minute from text and duration.

    Args:
        text: Transcribed text
        duration_seconds: Duration of speech in seconds

    Returns:
        Words per minute (WPM)
    """
    if duration_seconds <= 0:
        return 0.0

    # Split on whitespace and filter empty strings
    words = [w for w in text.split() if w.strip()]
    word_count = len(words)

    # Convert to WPM
    wpm = (word_count / duration_seconds) * 60.0
    return wpm


def count_filler_words(text: str) -> Tuple[int, List[str]]:
    """
    Count filler words in text.

    Args:
        text: Transcribed text

    Returns:
        Tuple of (count, list of detected fillers)
    """
    # Common English filler words
    fillers = [
        r'\bum\b', r'\buh\b', r'\blike\b', r'\byou know\b',
        r'\bsort of\b', r'\bkind of\b', r'\bbasically\b',
        r'\bactually\b', r'\bliterally\b', r'\bso\b'
    ]

    detected = []
    text_lower = text.lower()

    for filler_pattern in fillers:
        matches = re.findall(filler_pattern, text_lower)
        detected.extend(matches)

    return len(detected), detected


def setup_logger(
    name: str,
    log_file: str,
    level: str = "INFO",
    max_bytes: int = 10 * 1024 * 1024,  # 10 MB
    backup_count: int = 5
) -> logging.Logger:
    """
    Set up a rotating file logger.

    Args:
        name: Logger name
        log_file: Path to log file
        level: Log level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        max_bytes: Maximum size of log file before rotation
        backup_count: Number of backup files to keep

    Returns:
        Configured logger instance
    """
    logger = logging.getLogger(name)
    logger.setLevel(getattr(logging, level.upper()))

    # Create log directory if needed
    log_path = Path(log_file)
    log_path.parent.mkdir(parents=True, exist_ok=True)

    # Rotating file handler
    handler = RotatingFileHandler(
        log_file,
        maxBytes=max_bytes,
        backupCount=backup_count
    )

    # Format
    formatter = logging.Formatter(
        '%(asctime)s | %(levelname)-8s | %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    handler.setFormatter(formatter)

    logger.addHandler(handler)

    return logger


def setup_transcript_logger(log_dir: str = "./logs") -> logging.Logger:
    """
    Set up transcript-specific logger.

    Args:
        log_dir: Directory to store transcript logs

    Returns:
        Configured transcript logger
    """
    return setup_logger(
        name="transcript",
        log_file=f"{log_dir}/transcript.log",
        level="INFO"
    )


class GPUMonitor:
    """
    Monitor NVIDIA GPU memory usage and temperature.

    Requires: nvidia-ml-py3 (pynvml)
    """

    def __init__(self, device_index: int = 0):
        """
        Initialize GPU monitor.

        Args:
            device_index: GPU device index (0 for first GPU)

        Raises:
            RuntimeError: If NVIDIA Management Library is not available
        """
        if not PYNVML_AVAILABLE:
            raise RuntimeError("pynvml not available. Install with: pip install nvidia-ml-py3")

        pynvml.nvmlInit()
        self.device_index = device_index
        self.handle = pynvml.nvmlDeviceGetHandleByIndex(device_index)

        # Get device name
        self.device_name = pynvml.nvmlDeviceGetName(self.handle)

    def get_memory_usage(self) -> Tuple[float, float, float]:
        """
        Get current GPU memory usage.

        Returns:
            Tuple of (used_mb, total_mb, used_percentage)
        """
        mem_info = pynvml.nvmlDeviceGetMemoryInfo(self.handle)

        used_mb = mem_info.used / (1024 ** 2)
        total_mb = mem_info.total / (1024 ** 2)
        used_pct = (mem_info.used / mem_info.total) * 100.0

        return used_mb, total_mb, used_pct

    def get_temperature(self) -> int:
        """
        Get current GPU temperature in Celsius.

        Returns:
            Temperature in Celsius
        """
        temp = pynvml.nvmlDeviceGetTemperature(
            self.handle,
            pynvml.NVML_TEMPERATURE_GPU
        )
        return temp

    def get_utilization(self) -> int:
        """
        Get current GPU utilization percentage.

        Returns:
            Utilization percentage (0-100)
        """
        util = pynvml.nvmlDeviceGetUtilizationRates(self.handle)
        return util.gpu

    def check_critical(self, vram_threshold_pct: float = 90.0) -> bool:
        """
        Check if GPU memory usage is critical.

        Args:
            vram_threshold_pct: Threshold percentage to consider critical

        Returns:
            True if VRAM usage exceeds threshold
        """
        _, _, used_pct = self.get_memory_usage()
        return used_pct > vram_threshold_pct

    def get_status_summary(self) -> dict:
        """
        Get comprehensive GPU status.

        Returns:
            Dictionary with GPU status information
        """
        used_mb, total_mb, used_pct = self.get_memory_usage()
        temp = self.get_temperature()
        util = self.get_utilization()

        return {
            "device_name": self.device_name,
            "device_index": self.device_index,
            "vram_used_mb": used_mb,
            "vram_total_mb": total_mb,
            "vram_used_pct": used_pct,
            "temperature_c": temp,
            "utilization_pct": util,
            "timestamp": time.time()
        }

    def __del__(self):
        """Cleanup NVML on destruction."""
        try:
            pynvml.nvmlShutdown()
        except:
            pass


class RollingWindow:
    """
    Maintain a rolling time-based window of values.

    Useful for calculating rolling averages (e.g., WPM over 10 seconds).
    """

    def __init__(self, window_duration_seconds: float):
        """
        Initialize rolling window.

        Args:
            window_duration_seconds: Duration of window in seconds
        """
        self.window_duration = window_duration_seconds
        self.values = []  # List of (timestamp, value) tuples

    def add(self, value: float, timestamp: float = None) -> None:
        """
        Add a value to the window.

        Args:
            value: Value to add
            timestamp: Optional timestamp (defaults to current time)
        """
        if timestamp is None:
            timestamp = time.time()

        self.values.append((timestamp, value))
        self._prune(timestamp)

    def _prune(self, current_time: float) -> None:
        """Remove values outside the window."""
        cutoff = current_time - self.window_duration
        self.values = [(t, v) for t, v in self.values if t >= cutoff]

    def get_average(self) -> float:
        """
        Get average of values in window.

        Returns:
            Average value, or 0.0 if window is empty
        """
        if not self.values:
            return 0.0

        return sum(v for _, v in self.values) / len(self.values)

    def get_count(self) -> int:
        """
        Get count of values in window.

        Returns:
            Number of values
        """
        return len(self.values)

    def clear(self) -> None:
        """Clear all values from window."""
        self.values.clear()


def format_duration(seconds: float) -> str:
    """
    Format duration in seconds to human-readable string.

    Args:
        seconds: Duration in seconds

    Returns:
        Formatted string (e.g., "1h 23m 45s")
    """
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)

    parts = []
    if hours > 0:
        parts.append(f"{hours}h")
    if minutes > 0:
        parts.append(f"{minutes}m")
    if secs > 0 or not parts:
        parts.append(f"{secs}s")

    return " ".join(parts)


def format_bytes(bytes_value: int) -> str:
    """
    Format bytes to human-readable string.

    Args:
        bytes_value: Size in bytes

    Returns:
        Formatted string (e.g., "1.5 GB")
    """
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if bytes_value < 1024.0:
            return f"{bytes_value:.2f} {unit}"
        bytes_value /= 1024.0
    return f"{bytes_value:.2f} PB"


if __name__ == "__main__":
    # Test utilities
    print("=== Testing Utilities ===\n")

    # Test WPM calculation
    text = "This is a test of the word per minute calculation"
    wpm = calculate_wpm(text, duration_seconds=3.0)
    print(f"WPM: {wpm:.1f} (text: '{text}')")

    # Test filler word detection
    text_with_fillers = "So like, um, you know, I think this is basically good"
    count, fillers = count_filler_words(text_with_fillers)
    print(f"\nFiller words: {count} detected - {fillers}")

    # Test rolling window
    window = RollingWindow(window_duration_seconds=5.0)
    for i in range(10):
        window.add(float(i), timestamp=time.time() + i)
        time.sleep(0.1)

    print(f"\nRolling window average: {window.get_average():.2f}")
    print(f"Rolling window count: {window.get_count()}")

    # Test formatting
    print(f"\nDuration: {format_duration(3725)}")  # 1h 2m 5s
    print(f"Bytes: {format_bytes(1536 * 1024 * 1024)}")  # 1.5 GB

    # Test GPU monitor (if available)
    if PYNVML_AVAILABLE:
        try:
            gpu = GPUMonitor()
            status = gpu.get_status_summary()
            print(f"\n=== GPU Status ===")
            print(f"Device: {status['device_name']}")
            print(f"VRAM: {status['vram_used_mb']:.0f}/{status['vram_total_mb']:.0f} MB ({status['vram_used_pct']:.1f}%)")
            print(f"Temperature: {status['temperature_c']}°C")
            print(f"Utilization: {status['utilization_pct']}%")
        except Exception as e:
            print(f"\nGPU monitoring not available: {e}")
    else:
        print("\npynvml not installed. GPU monitoring unavailable.")
