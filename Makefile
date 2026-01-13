# =============================================================================
# Fleet Health Simulator - Build Commands
# =============================================================================
# This Makefile provides convenient shortcuts for common development tasks.
# All commands are designed to work on both Unix and Windows (via make).
#
# Usage:
#   make setup    - Create venv and install dependencies
#   make lint     - Run ruff linter and formatter check
#   make typecheck - Run mypy type checker
#   make test     - Run pytest with coverage
#   make run      - Run the simulator with default config
#   make all      - Run lint, typecheck, and test
# =============================================================================

# Use bash for more consistent behavior across platforms
SHELL := /bin/bash

# Python interpreter - use the venv if it exists
VENV := .venv
PYTHON := $(VENV)/Scripts/python
PIP := $(VENV)/Scripts/pip

# For Unix systems, adjust paths
ifeq ($(OS),Windows_NT)
    PYTHON := $(VENV)/Scripts/python
    PIP := $(VENV)/Scripts/pip
else
    PYTHON := $(VENV)/bin/python
    PIP := $(VENV)/bin/pip
endif

# Default target
.DEFAULT_GOAL := help

# =============================================================================
# Help
# =============================================================================
.PHONY: help
help:
	@echo "Fleet Health Simulator - Development Commands"
	@echo "============================================="
	@echo ""
	@echo "Setup:"
	@echo "  make setup      - Create virtual environment and install dependencies"
	@echo "  make setup-dev  - Setup + install dev dependencies (ruff, mypy, pytest)"
	@echo ""
	@echo "Quality:"
	@echo "  make lint       - Run ruff linter (check mode)"
	@echo "  make format     - Run ruff formatter (fix mode)"
	@echo "  make typecheck  - Run mypy type checker"
	@echo "  make test       - Run pytest with coverage"
	@echo "  make all        - Run lint, typecheck, and test"
	@echo ""
	@echo "Run:"
	@echo "  make run        - Run simulator with default config (1k GPUs)"
	@echo "  make run-small  - Run with minimal config (100 GPUs, 10 ticks)"
	@echo "  make run-debug  - Run with debug logging enabled"
	@echo ""
	@echo "Clean:"
	@echo "  make clean      - Remove build artifacts and cache"
	@echo "  make clean-all  - Remove everything including venv"

# =============================================================================
# Setup Targets
# =============================================================================
.PHONY: setup setup-dev

# Create virtual environment and install base dependencies
setup:
	@echo "Creating virtual environment..."
	python -m venv $(VENV)
	@echo "Installing dependencies..."
	$(PIP) install --upgrade pip
	$(PIP) install -e .
	@echo ""
	@echo "Setup complete! Activate with:"
	@echo "  Windows: .venv\\Scripts\\activate"
	@echo "  Unix:    source .venv/bin/activate"

# Setup with development dependencies
setup-dev: setup
	@echo "Installing development dependencies..."
	$(PIP) install -e ".[dev]"
	@echo "Development setup complete!"

# =============================================================================
# Quality Targets
# =============================================================================
.PHONY: lint format typecheck test all

# Run ruff linter in check mode (no fixes)
lint:
	@echo "Running ruff linter..."
	$(PYTHON) -m ruff check src/ tests/
	$(PYTHON) -m ruff format --check src/ tests/
	@echo "Lint passed!"

# Run ruff formatter to fix issues
format:
	@echo "Running ruff formatter..."
	$(PYTHON) -m ruff check --fix src/ tests/
	$(PYTHON) -m ruff format src/ tests/
	@echo "Formatting complete!"

# Run mypy type checker
typecheck:
	@echo "Running mypy type checker..."
	$(PYTHON) -m mypy src/
	@echo "Type check passed!"

# Run pytest with coverage
test:
	@echo "Running tests with coverage..."
	$(PYTHON) -m pytest tests/ --cov=src/fleet_health_sim --cov-report=term-missing
	@echo "Tests passed!"

# Run all quality checks
all: lint typecheck test
	@echo ""
	@echo "All checks passed!"

# =============================================================================
# Run Targets
# =============================================================================
.PHONY: run run-small run-debug

# Run with default configuration (1000 GPUs)
run:
	@echo "Starting Fleet Health Simulator..."
	$(PYTHON) -m fleet_health_sim run --config config.yaml

# Run with minimal configuration for quick testing
run-small:
	@echo "Starting Fleet Health Simulator (small scale)..."
	$(PYTHON) -m fleet_health_sim run --config config.yaml \
		--fleet-size 100 \
		--ticks 10 \
		--log-level INFO

# Run with debug logging for development
run-debug:
	@echo "Starting Fleet Health Simulator (debug mode)..."
	$(PYTHON) -m fleet_health_sim run --config config.yaml \
		--fleet-size 100 \
		--ticks 5 \
		--log-level DEBUG \
		--sample-rate 0.5

# =============================================================================
# Clean Targets
# =============================================================================
.PHONY: clean clean-all

# Remove build artifacts and caches
clean:
	@echo "Cleaning build artifacts..."
	rm -rf build/
	rm -rf dist/
	rm -rf *.egg-info/
	rm -rf src/*.egg-info/
	rm -rf .pytest_cache/
	rm -rf .mypy_cache/
	rm -rf .ruff_cache/
	rm -rf htmlcov/
	rm -rf .coverage
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete 2>/dev/null || true
	@echo "Clean complete!"

# Remove everything including virtual environment
clean-all: clean
	@echo "Removing virtual environment..."
	rm -rf $(VENV)
	rm -rf output/
	@echo "Full clean complete!"
