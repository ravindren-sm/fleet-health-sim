# =============================================================================
# Fleet Health Simulator - Game Module
# =============================================================================
# This module provides gamified learning with levels, challenges, and
# achievements. Progress through 7 levels to master GPU fleet monitoring.
#
# The game system is layered ON TOP of the original framework:
# - All original functionality is preserved
# - Game adds challenges that use the real simulator
# - Verification checks actual output/behavior
# =============================================================================

from fleet_health_sim.game.progress import GameProgress, load_progress, save_progress
from fleet_health_sim.game.challenges import (
    Challenge,
    Level,
    LEVELS,
    get_current_challenge,
    get_level,
)
from fleet_health_sim.game.verify import verify_challenge

__all__ = [
    "GameProgress",
    "load_progress",
    "save_progress",
    "Challenge",
    "Level",
    "LEVELS",
    "get_current_challenge",
    "get_level",
    "verify_challenge",
]
