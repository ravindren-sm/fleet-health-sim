"""
Configuration management for SpeechCoach.

This module provides a centralized configuration system using dataclasses
and YAML file loading. Settings are validated at load time.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
import yaml


@dataclass
class AudioConfig:
    """Audio capture configuration."""
    sample_rate: int = 16000  # Whisper's native rate
    buffer_seconds: float = 1.0
    chunk_duration_ms: int = 100  # 100ms chunks for smooth capture
    vad_threshold: float = 0.5  # Silero VAD confidence threshold
    enable_loopback: bool = True  # Capture system audio


@dataclass
class ModelConfig:
    """Whisper model configuration."""
    model_name: str = "base.en"
    device: str = "cuda"
    compute_type: str = "float16"  # float16 | int8 | float32
    num_workers: int = 1
    download_root: str = "./models"
    beam_size: int = 5


@dataclass
class CoachingConfig:
    """LLM coaching configuration."""
    enabled: bool = True
    groq_api_key: Optional[str] = None
    model_name: str = "mixtral-8x7b-32768"
    window_duration_seconds: int = 15
    min_utterances: int = 5
    wpm_threshold: int = 180
    filler_word_threshold: int = 10  # Percentage


@dataclass
class UIConfig:
    """User interface configuration."""
    window_width: int = 800
    window_height: int = 600
    max_transcript_utterances: int = 50
    update_fps: int = 60
    wpm_gauge_max: int = 250
    toast_duration_ms: int = 3000


@dataclass
class LoggingConfig:
    """Logging configuration."""
    log_dir: str = "./logs"
    transcript_log_enabled: bool = True
    max_log_size_mb: int = 10
    backup_count: int = 5
    log_level: str = "INFO"


@dataclass
class SystemConfig:
    """System-level configuration."""
    queue_max_size: int = 10  # Backpressure threshold
    shutdown_timeout_seconds: float = 2.0
    gpu_monitor_interval_seconds: int = 60
    vram_warning_threshold_pct: float = 90.0


@dataclass
class SpeechCoachConfig:
    """Master configuration for SpeechCoach application."""
    audio: AudioConfig = field(default_factory=AudioConfig)
    model: ModelConfig = field(default_factory=ModelConfig)
    coaching: CoachingConfig = field(default_factory=CoachingConfig)
    ui: UIConfig = field(default_factory=UIConfig)
    logging: LoggingConfig = field(default_factory=LoggingConfig)
    system: SystemConfig = field(default_factory=SystemConfig)

    @classmethod
    def from_yaml(cls, config_path: str) -> "SpeechCoachConfig":
        """
        Load configuration from YAML file.

        Args:
            config_path: Path to YAML configuration file

        Returns:
            SpeechCoachConfig instance

        Raises:
            FileNotFoundError: If config file doesn't exist
            ValueError: If config file is invalid
        """
        path = Path(config_path)
        if not path.exists():
            raise FileNotFoundError(f"Config file not found: {config_path}")

        with open(path, 'r') as f:
            data = yaml.safe_load(f)

        if not data:
            data = {}

        return cls(
            audio=AudioConfig(**data.get('audio', {})),
            model=ModelConfig(**data.get('model', {})),
            coaching=CoachingConfig(**data.get('coaching', {})),
            ui=UIConfig(**data.get('ui', {})),
            logging=LoggingConfig(**data.get('logging', {})),
            system=SystemConfig(**data.get('system', {}))
        )

    def to_yaml(self, config_path: str) -> None:
        """
        Save configuration to YAML file.

        Args:
            config_path: Path to save YAML configuration
        """
        data = {
            'audio': {
                'sample_rate': self.audio.sample_rate,
                'buffer_seconds': self.audio.buffer_seconds,
                'chunk_duration_ms': self.audio.chunk_duration_ms,
                'vad_threshold': self.audio.vad_threshold,
                'enable_loopback': self.audio.enable_loopback
            },
            'model': {
                'model_name': self.model.model_name,
                'device': self.model.device,
                'compute_type': self.model.compute_type,
                'num_workers': self.model.num_workers,
                'download_root': self.model.download_root,
                'beam_size': self.model.beam_size
            },
            'coaching': {
                'enabled': self.coaching.enabled,
                'model_name': self.coaching.model_name,
                'window_duration_seconds': self.coaching.window_duration_seconds,
                'min_utterances': self.coaching.min_utterances,
                'wpm_threshold': self.coaching.wpm_threshold,
                'filler_word_threshold': self.coaching.filler_word_threshold
            },
            'ui': {
                'window_width': self.ui.window_width,
                'window_height': self.ui.window_height,
                'max_transcript_utterances': self.ui.max_transcript_utterances,
                'update_fps': self.ui.update_fps,
                'wpm_gauge_max': self.ui.wpm_gauge_max,
                'toast_duration_ms': self.ui.toast_duration_ms
            },
            'logging': {
                'log_dir': self.logging.log_dir,
                'transcript_log_enabled': self.logging.transcript_log_enabled,
                'max_log_size_mb': self.logging.max_log_size_mb,
                'backup_count': self.logging.backup_count,
                'log_level': self.logging.log_level
            },
            'system': {
                'queue_max_size': self.system.queue_max_size,
                'shutdown_timeout_seconds': self.system.shutdown_timeout_seconds,
                'gpu_monitor_interval_seconds': self.system.gpu_monitor_interval_seconds,
                'vram_warning_threshold_pct': self.system.vram_warning_threshold_pct
            }
        }

        path = Path(config_path)
        path.parent.mkdir(parents=True, exist_ok=True)

        with open(path, 'w') as f:
            yaml.safe_dump(data, f, default_flow_style=False, sort_keys=False)

    def validate(self) -> None:
        """
        Validate configuration values.

        Raises:
            ValueError: If any configuration value is invalid
        """
        # Audio validation
        if self.audio.sample_rate not in [8000, 16000, 22050, 44100, 48000]:
            raise ValueError(f"Invalid sample_rate: {self.audio.sample_rate}")

        if self.audio.buffer_seconds <= 0:
            raise ValueError("buffer_seconds must be positive")

        if not 0 <= self.audio.vad_threshold <= 1:
            raise ValueError("vad_threshold must be between 0 and 1")

        # Model validation
        valid_compute_types = ["float16", "int8", "float32", "int8_float16"]
        if self.model.compute_type not in valid_compute_types:
            raise ValueError(f"Invalid compute_type: {self.model.compute_type}")

        if self.model.device not in ["cuda", "cpu"]:
            raise ValueError(f"Invalid device: {self.model.device}")

        # Coaching validation
        if self.coaching.enabled and not self.coaching.groq_api_key:
            raise ValueError("Groq API key required when coaching is enabled")

        if self.coaching.wpm_threshold < 0:
            raise ValueError("wpm_threshold must be non-negative")

        # System validation
        if self.system.queue_max_size < 1:
            raise ValueError("queue_max_size must be at least 1")

        if not 0 <= self.system.vram_warning_threshold_pct <= 100:
            raise ValueError("vram_warning_threshold_pct must be between 0 and 100")


def load_config(config_path: str = "config/config.yaml") -> SpeechCoachConfig:
    """
    Convenience function to load and validate configuration.

    Args:
        config_path: Path to configuration file

    Returns:
        Validated SpeechCoachConfig instance
    """
    config = SpeechCoachConfig.from_yaml(config_path)
    config.validate()
    return config


def load_secrets(secrets_path: str = "config/secrets.yaml") -> dict:
    """
    Load secrets from YAML file (API keys, etc.).

    Args:
        secrets_path: Path to secrets file

    Returns:
        Dictionary of secrets
    """
    path = Path(secrets_path)
    if not path.exists():
        return {}

    with open(path, 'r') as f:
        return yaml.safe_load(f) or {}


if __name__ == "__main__":
    # Example: Create default config
    config = SpeechCoachConfig()
    config.to_yaml("config/config.yaml")
    print("Default configuration saved to config/config.yaml")

    # Example: Load and validate
    loaded = load_config("config/config.yaml")
    print(f"Loaded config: {loaded.model.model_name} on {loaded.model.device}")
