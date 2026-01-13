# =============================================================================
# Fleet Health Simulator - Test Suite
# =============================================================================
# This package contains unit tests for the fleet health simulator.
#
# RUN TESTS:
#   pytest tests/                    # Run all tests
#   pytest tests/ -v                 # Verbose output
#   pytest tests/ -k "test_schema"   # Run specific tests
#   pytest tests/ --cov              # With coverage
#
# TEST ORGANIZATION:
#   test_schemas.py   - Telemetry schema validation
#   test_simulator.py - Fleet and engine tests
#   test_features.py  - Feature engineering tests
#   test_writer.py    - JSONL writer tests
# =============================================================================
