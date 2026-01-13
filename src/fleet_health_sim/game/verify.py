# =============================================================================
# Fleet Health Simulator - Challenge Verification
# =============================================================================
# Verifies that challenges have been completed correctly.
# Different verification types:
# - auto: Automatic checks (file exists, feature exists, etc.)
# - quiz: Answer questions correctly
# - code: Code file exists and passes basic checks
# - manual: Self-reported completion
# =============================================================================

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Optional

from fleet_health_sim.game.challenges import Challenge

logger = logging.getLogger(__name__)


class VerificationResult:
    """Result of a challenge verification attempt."""

    def __init__(self, passed: bool, message: str, details: Optional[str] = None):
        self.passed = passed
        self.message = message
        self.details = details

    def __bool__(self) -> bool:
        return self.passed

    def __str__(self) -> str:
        status = "✅ PASSED" if self.passed else "❌ FAILED"
        result = f"{status}: {self.message}"
        if self.details:
            result += f"\n   {self.details}"
        return result


def verify_challenge(challenge: Challenge, user_input: Optional[str] = None) -> VerificationResult:
    """
    Verify that a challenge has been completed.

    Args:
        challenge: The challenge to verify
        user_input: Optional user input (for quizzes, manual confirmation)

    Returns:
        VerificationResult indicating pass/fail and details
    """
    verify_type = challenge.verify_type
    verify_data = challenge.verify_data or {}

    if verify_type == "auto":
        return _verify_auto(challenge, verify_data)
    elif verify_type == "quiz":
        return _verify_quiz(verify_data, user_input)
    elif verify_type == "code":
        return _verify_code(verify_data)
    elif verify_type == "manual":
        return _verify_manual(verify_data, user_input)
    else:
        return VerificationResult(False, f"Unknown verification type: {verify_type}")


def _verify_auto(challenge: Challenge, data: dict) -> VerificationResult:
    """Automatic verification based on system state."""
    check = data.get("check", "")

    if check == "output_exists":
        output_dir = Path("output")
        if output_dir.exists():
            jsonl_files = list(output_dir.glob("*.jsonl")) + list(output_dir.glob("*.jsonl.gz"))
            if jsonl_files:
                return VerificationResult(
                    True,
                    "Output files found!",
                    f"Found {len(jsonl_files)} file(s) in output/"
                )
        return VerificationResult(
            False,
            "No output files found",
            "Run the simulator first: python -m fleet_health_sim run --config config.yaml"
        )

    elif check == "feature_exists":
        feature_name = data.get("feature", "")
        try:
            from fleet_health_sim.schemas.telemetry import ComputedFeatures
            fields = ComputedFeatures.model_fields
            if feature_name in fields:
                return VerificationResult(
                    True,
                    f"Feature '{feature_name}' exists in schema!",
                    "Don't forget to run tests: python -m pytest tests/"
                )
            else:
                return VerificationResult(
                    False,
                    f"Feature '{feature_name}' not found in ComputedFeatures",
                    f"Available features: {list(fields.keys())}"
                )
        except Exception as e:
            return VerificationResult(False, f"Error checking feature: {e}")

    elif check == "file_exists":
        filepath = Path(data.get("file", ""))
        if filepath.exists():
            return VerificationResult(True, f"File exists: {filepath}")
        return VerificationResult(False, f"File not found: {filepath}")

    return VerificationResult(False, f"Unknown auto check: {check}")


def _verify_quiz(data: dict, user_input: Optional[str]) -> VerificationResult:
    """Verify quiz answers."""
    questions = data.get("questions", [])

    if not user_input:
        # Return the questions to ask
        quiz_text = "\n".join(
            f"  Q{i+1}: {q['q']}" for i, q in enumerate(questions)
        )
        return VerificationResult(
            False,
            "Please answer the quiz questions:",
            quiz_text
        )

    # Parse answers (comma-separated or newline-separated)
    answers = [a.strip().lower() for a in user_input.replace("\n", ",").split(",")]

    if len(answers) < len(questions):
        return VerificationResult(
            False,
            f"Expected {len(questions)} answers, got {len(answers)}",
            "Provide all answers separated by commas"
        )

    # Check answers
    correct = 0
    feedback = []
    for i, (q, user_ans) in enumerate(zip(questions, answers)):
        expected = q["a"].lower()
        if expected in user_ans or user_ans in expected:
            correct += 1
            feedback.append(f"  Q{i+1}: ✅ Correct")
        else:
            feedback.append(f"  Q{i+1}: ❌ Expected '{q['a']}'")

    if correct == len(questions):
        return VerificationResult(
            True,
            f"All {correct} answers correct!",
            "\n".join(feedback)
        )
    else:
        return VerificationResult(
            False,
            f"{correct}/{len(questions)} correct",
            "\n".join(feedback)
        )


def _verify_code(data: dict) -> VerificationResult:
    """Verify code file exists and meets requirements."""
    filepath = Path(data.get("file", ""))

    if not filepath.exists():
        return VerificationResult(
            False,
            f"File not found: {filepath}",
            f"Create the file and implement the required functionality"
        )

    # Read file content
    content = filepath.read_text()

    # Check for required content
    contains = data.get("contains")
    if contains:
        if contains not in content:
            return VerificationResult(
                False,
                f"File missing required content: '{contains}'",
                "Make sure you've implemented the required functionality"
            )

    # Check for required class
    class_name = data.get("class")
    if class_name:
        if f"class {class_name}" not in content:
            return VerificationResult(
                False,
                f"Class '{class_name}' not found in {filepath}",
                "Make sure you've defined the required class"
            )

    # Basic syntax check (try to compile)
    if filepath.suffix == ".py":
        try:
            compile(content, str(filepath), "exec")
        except SyntaxError as e:
            return VerificationResult(
                False,
                f"Syntax error in {filepath}",
                str(e)
            )

    return VerificationResult(
        True,
        f"Code file verified: {filepath}",
        f"File has {len(content.splitlines())} lines"
    )


def _verify_manual(data: dict, user_input: Optional[str]) -> VerificationResult:
    """Manual verification - user confirms completion."""
    filepath = data.get("file")

    if filepath:
        path = Path(filepath)
        if not path.exists():
            return VerificationResult(
                False,
                f"Expected file not found: {filepath}",
                "Create the file to complete this challenge"
            )

        # File exists, but ask for confirmation
        if user_input and user_input.lower() in ("yes", "y", "done", "complete"):
            return VerificationResult(
                True,
                f"Challenge completed! File: {filepath}",
                "Great work! Moving to next challenge."
            )

        # Ask for confirmation
        return VerificationResult(
            False,
            f"File exists: {filepath}",
            "Type 'yes' or 'done' to confirm you've completed this challenge"
        )

    # No file required, just confirmation
    if user_input and user_input.lower() in ("yes", "y", "done", "complete"):
        return VerificationResult(
            True,
            "Challenge marked as complete!",
            "Great work! Moving to next challenge."
        )

    return VerificationResult(
        False,
        "Manual verification required",
        "Type 'yes' or 'done' when you've completed this challenge"
    )


def get_verification_prompt(challenge: Challenge) -> str:
    """Get the prompt to show user for verification."""
    verify_type = challenge.verify_type
    verify_data = challenge.verify_data or {}

    if verify_type == "auto":
        return "Running automatic verification..."
    elif verify_type == "quiz":
        questions = verify_data.get("questions", [])
        lines = ["Answer these questions (comma-separated):"]
        for i, q in enumerate(questions):
            lines.append(f"  Q{i+1}: {q['q']}")
        return "\n".join(lines)
    elif verify_type == "code":
        filepath = verify_data.get("file", "unknown")
        return f"Checking for file: {filepath}"
    elif verify_type == "manual":
        filepath = verify_data.get("file")
        if filepath:
            return f"Create file '{filepath}' and type 'done' to verify"
        return "Type 'done' when you've completed this challenge"
    else:
        return "Unknown verification type"
