# =============================================================================
# Fleet Health Simulator - Game Progress Tracking
# =============================================================================
# Tracks player progress through levels and challenges.
# Progress is saved locally in .fleet-game/progress.json
# =============================================================================

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

# Default progress file location
PROGRESS_DIR = Path(".fleet-game")
PROGRESS_FILE = PROGRESS_DIR / "progress.json"


@dataclass
class GameProgress:
    """
    Tracks player progress through the learning game.

    Attributes:
        current_level: Current level (1-7)
        current_challenge: Current challenge within level (1-4)
        completed_challenges: List of "level.challenge" strings
        achievements: List of achievement names earned
        started_at: When the player started
        total_time_sec: Total time spent (tracked per session)
        hints_used: Number of hints requested
    """
    current_level: int = 1
    current_challenge: int = 1
    completed_challenges: list[str] = field(default_factory=list)
    achievements: list[str] = field(default_factory=list)
    started_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    total_time_sec: float = 0.0
    hints_used: int = 0

    def complete_challenge(self, level: int, challenge: int) -> list[str]:
        """
        Mark a challenge as completed.

        Returns:
            List of newly earned achievements
        """
        challenge_id = f"{level}.{challenge}"
        new_achievements = []

        if challenge_id not in self.completed_challenges:
            self.completed_challenges.append(challenge_id)
            logger.info(f"Challenge {challenge_id} completed!")

            # Check for level completion achievement
            level_challenges = [c for c in self.completed_challenges if c.startswith(f"{level}.")]
            if len(level_challenges) >= 4:  # All challenges in level
                achievement = self._get_level_achievement(level)
                if achievement and achievement not in self.achievements:
                    self.achievements.append(achievement)
                    new_achievements.append(achievement)

                # Advance to next level
                if level < 7:
                    self.current_level = level + 1
                    self.current_challenge = 1
            else:
                # Advance to next challenge
                self.current_challenge = challenge + 1

        return new_achievements

    def add_achievement(self, achievement: str) -> bool:
        """Add an achievement if not already earned."""
        if achievement not in self.achievements:
            self.achievements.append(achievement)
            return True
        return False

    def _get_level_achievement(self, level: int) -> Optional[str]:
        """Get the completion achievement for a level."""
        achievements = {
            1: "Observer Complete",
            2: "Analyst Complete",
            3: "Feature Engineer Complete",
            4: "Anomaly Hunter Complete",
            5: "Failure Injector Complete",
            6: "ML Engineer Complete",
            7: "FLEET MASTER",
        }
        return achievements.get(level)

    def get_progress_pct(self) -> float:
        """Get overall progress percentage."""
        total_challenges = 7 * 4  # 7 levels, 4 challenges each
        return (len(self.completed_challenges) / total_challenges) * 100

    def get_level_progress(self, level: int) -> tuple[int, int]:
        """Get progress for a specific level (completed, total)."""
        completed = len([c for c in self.completed_challenges if c.startswith(f"{level}.")])
        return completed, 4

    def to_dict(self) -> dict:
        """Convert to dictionary for JSON serialization."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "GameProgress":
        """Create from dictionary."""
        return cls(**data)


def load_progress(path: Optional[Path] = None) -> GameProgress:
    """
    Load progress from file, or create new if doesn't exist.

    Args:
        path: Optional custom path to progress file

    Returns:
        GameProgress instance
    """
    progress_file = path or PROGRESS_FILE

    if progress_file.exists():
        try:
            with open(progress_file, "r") as f:
                data = json.load(f)
            logger.debug(f"Loaded progress from {progress_file}")
            return GameProgress.from_dict(data)
        except (json.JSONDecodeError, KeyError) as e:
            logger.warning(f"Failed to load progress: {e}. Starting fresh.")
            return GameProgress()
    else:
        logger.debug("No existing progress found, starting fresh")
        return GameProgress()


def save_progress(progress: GameProgress, path: Optional[Path] = None) -> None:
    """
    Save progress to file.

    Args:
        progress: GameProgress instance to save
        path: Optional custom path to progress file
    """
    progress_file = path or PROGRESS_FILE
    progress_dir = progress_file.parent

    # Create directory if needed
    if not progress_dir.exists():
        progress_dir.mkdir(parents=True, exist_ok=True)
        logger.debug(f"Created progress directory: {progress_dir}")

    with open(progress_file, "w") as f:
        json.dump(progress.to_dict(), f, indent=2)

    logger.debug(f"Saved progress to {progress_file}")


def reset_progress(path: Optional[Path] = None) -> GameProgress:
    """
    Reset progress to beginning.

    Args:
        path: Optional custom path to progress file

    Returns:
        Fresh GameProgress instance
    """
    progress = GameProgress()
    save_progress(progress, path)
    logger.info("Progress reset to beginning")
    return progress
