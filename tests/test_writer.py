# =============================================================================
# Tests for JSONL Writer
# =============================================================================
# These tests verify that:
# - Writer creates valid JSONL output
# - File rotation works correctly
# - Output is readable and valid JSON
# =============================================================================

import json
import os
import tempfile
from pathlib import Path

import pytest

from fleet_health_sim.pipeline.writer import RotatingJSONLWriter


class TestRotatingJSONLWriter:
    """Tests for the RotatingJSONLWriter class."""

    @pytest.fixture
    def temp_dir(self):
        """Create a temporary directory for test output."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield Path(tmpdir)

    def test_writer_creates_file(self, temp_dir):
        """Test writer creates output file."""
        base_path = temp_dir / "output" / "test"
        writer = RotatingJSONLWriter(str(base_path), max_size_mb=100)

        writer.write('{"test": 1}\n')
        writer.close()

        # Should have created at least one file
        output_files = list(temp_dir.glob("**/*.jsonl"))
        assert len(output_files) == 1

    def test_write_produces_valid_jsonl(self, temp_dir):
        """Test that output is valid JSONL (one JSON per line)."""
        base_path = temp_dir / "test"
        writer = RotatingJSONLWriter(str(base_path), max_size_mb=100)

        # Write multiple JSON lines
        writer.write('{"event": 1, "value": "a"}\n')
        writer.write('{"event": 2, "value": "b"}\n')
        writer.write('{"event": 3, "value": "c"}\n')
        writer.close()

        # Read and validate
        output_file = list(temp_dir.glob("*.jsonl"))[0]
        with open(output_file, "r") as f:
            lines = f.readlines()

        assert len(lines) == 3

        for line in lines:
            data = json.loads(line.strip())
            assert "event" in data
            assert "value" in data

    def test_rotation_by_size(self, temp_dir):
        """Test file rotation when size threshold is exceeded."""
        base_path = temp_dir / "test"
        # Very small rotation size for testing
        writer = RotatingJSONLWriter(str(base_path), max_size_mb=0.0001)  # ~100 bytes

        # Write enough data to trigger rotation
        for i in range(100):
            writer.write(f'{{"event": {i}, "data": "some padding data here"}}\n')

        writer.close()

        # Should have created multiple files
        output_files = list(temp_dir.glob("*.jsonl*"))
        assert len(output_files) >= 2

    def test_all_data_preserved_after_rotation(self, temp_dir):
        """Test that no data is lost during rotation."""
        base_path = temp_dir / "test"
        writer = RotatingJSONLWriter(str(base_path), max_size_mb=0.001)

        # Write numbered events
        num_events = 50
        for i in range(num_events):
            writer.write(f'{{"event_id": {i}}}\n')

        writer.close()

        # Read all files and count events
        all_events = []
        for output_file in temp_dir.glob("*.jsonl*"):
            with open(output_file, "r") as f:
                for line in f:
                    if line.strip():
                        all_events.append(json.loads(line))

        # All events should be present
        event_ids = {e["event_id"] for e in all_events}
        assert len(event_ids) == num_events
        assert event_ids == set(range(num_events))

    def test_creates_parent_directories(self, temp_dir):
        """Test writer creates parent directories if needed."""
        base_path = temp_dir / "nested" / "dirs" / "test"
        writer = RotatingJSONLWriter(str(base_path), max_size_mb=100)

        writer.write('{"test": 1}\n')
        writer.close()

        assert (temp_dir / "nested" / "dirs").exists()

    def test_context_manager(self, temp_dir):
        """Test writer works as context manager."""
        base_path = temp_dir / "test"

        with RotatingJSONLWriter(str(base_path), max_size_mb=100) as writer:
            writer.write('{"test": 1}\n')

        # File should be finalized
        output_files = list(temp_dir.glob("*.jsonl*"))
        assert len(output_files) == 1

    def test_flush(self, temp_dir):
        """Test flush writes data to disk."""
        base_path = temp_dir / "test"
        writer = RotatingJSONLWriter(str(base_path), max_size_mb=100)

        writer.write('{"test": 1}\n')
        writer.flush()

        # Data should be on disk even before close
        active_file = base_path.with_suffix(".jsonl")
        assert active_file.exists()
        with open(active_file, "r") as f:
            content = f.read()
        assert '{"test": 1}' in content

        writer.close()

    def test_bytes_returned(self, temp_dir):
        """Test write returns correct byte count."""
        base_path = temp_dir / "test"
        writer = RotatingJSONLWriter(str(base_path), max_size_mb=100)

        data = '{"test": 1}\n'
        bytes_written = writer.write(data)

        assert bytes_written == len(data)
        assert writer.current_file_size == len(data)

        writer.close()

    def test_files_written_count(self, temp_dir):
        """Test files_written property tracks rotations."""
        base_path = temp_dir / "test"
        writer = RotatingJSONLWriter(str(base_path), max_size_mb=0.0001)

        # Write enough to trigger rotations
        for i in range(50):
            writer.write(f'{{"event": {i}, "padding": "some data"}}\n')

        # Check rotation count before close
        rotations = writer.files_written

        writer.close()

        # After close, should have one more file (the final one)
        assert writer.files_written == rotations + 1
