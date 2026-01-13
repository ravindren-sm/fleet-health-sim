# Fleet Health Simulator

A GPU fleet health monitoring simulator designed for learning and iteration. Simulates realistic telemetry from up to 50,000 GPUs without requiring real hardware.

## Features

- **Realistic Telemetry**: Generates temperature, utilization, memory, ECC errors, and throttling events
- **Latent GPU Parameters**: Each GPU has hidden characteristics (health, aging rate, thermal resistance) that affect behavior
- **Vectorized Simulation**: Efficient batch processing - no per-GPU threads
- **Feature Engineering**: Built-in rolling window features (EMA temperature, ECC rates, throttle duty cycles)
- **Flexible Output**: JSONL files with rotation, pluggable sink architecture
- **Deterministic**: Seed-based randomness for reproducible experiments

## Quickstart

```bash
# Clone the repository
git clone https://github.com/your-org/fleet-health-sim.git
cd fleet-health-sim

# Setup (creates virtual environment and installs dependencies)
make setup-dev

# Activate virtual environment
# Windows:
.venv\Scripts\activate
# Unix:
source .venv/bin/activate

# Run with default config (1000 GPUs)
make run

# Or run directly with Python
python -m fleet_health_sim run --config config.yaml
```

## Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                          FLEET HEALTH SIMULATOR                              │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  ┌──────────────────────────────────────────────────────────────────────┐   │
│  │                         SIMULATOR LAYER                               │   │
│  │                                                                       │   │
│  │   ┌─────────────┐    ┌─────────────┐    ┌─────────────────────┐     │   │
│  │   │   Fleet     │    │  Telemetry  │    │    Failure          │     │   │
│  │   │  Manager    │───▶│  Generator  │───▶│    Injector         │     │   │
│  │   │             │    │ (vectorized)│    │  (thermal/ecc/etc)  │     │   │
│  │   └─────────────┘    └─────────────┘    └─────────────────────┘     │   │
│  │         │                   │                     │                  │   │
│  │         │  Latent Params    │  Raw Telemetry      │  Events          │   │
│  │         ▼                   ▼                     ▼                  │   │
│  └──────────────────────────────────────────────────────────────────────┘   │
│                                    │                                         │
│                                    │ TelemetryEvent (per GPU per tick)       │
│                                    ▼                                         │
│  ┌──────────────────────────────────────────────────────────────────────┐   │
│  │                          AGENT LAYER                                  │   │
│  │                    (Feature Engineering)                              │   │
│  │                                                                       │   │
│  │   ┌─────────────────┐  ┌─────────────────┐  ┌─────────────────┐     │   │
│  │   │  EMA Temp       │  │  Rolling ECC    │  │  Throttle Duty  │     │   │
│  │   │  Calculator     │  │  Rate Counter   │  │  Cycle Tracker  │     │   │
│  │   │  (per GPU)      │  │  (per GPU)      │  │  (per GPU)      │     │   │
│  │   └─────────────────┘  └─────────────────┘  └─────────────────┘     │   │
│  │                                                                       │   │
│  │   Memory bounded: O(num_gpus * window_size), not O(history)          │   │
│  └──────────────────────────────────────────────────────────────────────┘   │
│                                    │                                         │
│                                    │ EnrichedTelemetry (with features)       │
│                                    ▼                                         │
│  ┌──────────────────────────────────────────────────────────────────────┐   │
│  │                         PIPELINE LAYER                                │   │
│  │                       (Sink Abstraction)                              │   │
│  │                                                                       │   │
│  │   ┌─────────────────┐  ┌─────────────────┐  ┌─────────────────┐     │   │
│  │   │  JSONL Writer   │  │  Kafka Producer │  │  Custom Sink    │     │   │
│  │   │  (with rotate)  │  │  (placeholder)  │  │  (interface)    │     │   │
│  │   └─────────────────┘  └─────────────────┘  └─────────────────┘     │   │
│  │                                                                       │   │
│  └──────────────────────────────────────────────────────────────────────┘   │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

## Data Flow

```
1. TICK ──▶ Fleet generates raw metrics for all GPUs (vectorized NumPy)
         │
         ▼
2. Each GPU produces a TelemetryEvent:
   {
     "timestamp": "2024-01-15T10:30:00Z",
     "gpu_id": "gpu-00042",
     "rack_id": "rack-003",
     "node_id": "node-007",
     "metrics": {
       "temperature_c": 72.5,
       "utilization_pct": 85.0,
       "memory_used_gb": 38.2,
       "power_watts": 285
     },
     "errors": {
       "ecc_correctable": 0,
       "ecc_uncorrectable": 0,
       "xid_errors": []
     },
     "throttle": {
       "is_throttled": false,
       "reason": null
     }
   }
         │
         ▼
3. Agent enriches with rolling features:
   {
     ...original fields...,
     "features": {
       "temp_ema_5m": 71.8,
       "ecc_rate_1h": 0.002,
       "throttle_duty_cycle_1h": 0.05
     }
   }
         │
         ▼
4. Pipeline writes to sink (JSONL with rotation)
```

## Configuration

See `config.yaml` for all options. Key settings:

```yaml
fleet:
  total_gpus: 1000          # Scale from 100 to 50,000
  racks: 10                  # Organizational hierarchy
  gpus_per_node: 8           # GPUs in each compute node

simulation:
  tick_interval_ms: 1000     # How often to generate telemetry
  ticks: 100                 # Total simulation steps (0 = infinite)
  seed: 42                   # For reproducibility

output:
  sink_type: jsonl           # jsonl | kafka (placeholder)
  path: ./output/telemetry   # Base path for JSONL files
  rotate_size_mb: 100        # Rotate files at this size
```

## How to Scale Up

The simulator is designed to run on a laptop at small scale (1k GPUs) by default:

### 1. Increase Fleet Size
```yaml
fleet:
  total_gpus: 50000  # Up from 1000
```

### 2. Adjust Tick Interval
```yaml
simulation:
  tick_interval_ms: 100  # Faster telemetry (10x)
```

### 3. Enable Kafka Output (when available)
```yaml
output:
  sink_type: kafka
  kafka:
    bootstrap_servers: localhost:9092
    topic: gpu-telemetry
```

### 4. Run with Larger Memory
```bash
# NumPy operations benefit from available RAM
# For 50k GPUs, recommend 8GB+ available
python -m fleet_health_sim run --config config-large.yaml
```

### Performance Guidelines

| Fleet Size | Memory Usage | Events/sec (approx) |
|------------|--------------|---------------------|
| 1,000      | ~100 MB      | ~10,000            |
| 10,000     | ~500 MB      | ~8,000             |
| 50,000     | ~2 GB        | ~5,000             |

## Development

```bash
# Install dev dependencies
make setup-dev

# Run linter
make lint

# Run type checker
make typecheck

# Run tests
make test

# Run all checks
make all

# Format code
make format
```

## Project Structure

```
fleet-health-sim/
├── src/fleet_health_sim/
│   ├── __init__.py          # Package version
│   ├── __main__.py          # CLI entrypoint
│   ├── cli.py               # Click CLI commands
│   ├── config.py            # Configuration loading
│   ├── logging_setup.py     # Structured logging
│   ├── schemas/
│   │   └── telemetry.py     # Pydantic models
│   ├── simulator/
│   │   ├── fleet.py         # Fleet with latent params
│   │   └── engine.py        # Vectorized simulation
│   ├── agent/
│   │   └── features.py      # Rolling features
│   └── pipeline/
│       ├── sinks.py         # Sink abstraction
│       └── writer.py        # JSONL writer
├── tests/                   # Unit tests
├── config.yaml              # Default configuration
├── pyproject.toml           # Project config
├── Makefile                 # Build commands
├── README.md                # This file
└── DESIGN.md                # Design decisions
```

## License

MIT
