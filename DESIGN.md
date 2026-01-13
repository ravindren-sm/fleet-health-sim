# Fleet Health Simulator - Design Document

This document explains the key design decisions, component boundaries, and architectural trade-offs in the fleet health simulator.

## Component Boundaries

The system is divided into three distinct layers with clear interfaces between them. This separation enables independent development, testing, and future replacement of components.

```
┌─────────────┐     TelemetryEvent      ┌─────────────┐     EnrichedEvent      ┌─────────────┐
│  SIMULATOR  │ ───────────────────────▶│    AGENT    │ ───────────────────────▶│  PIPELINE   │
│   (Source)  │  Raw telemetry data     │  (Process)  │  With computed features │   (Sink)    │
└─────────────┘                         └─────────────┘                         └─────────────┘
```

### Simulator Layer (Source)

**Responsibility**: Generate synthetic telemetry that mimics real GPU behavior.

**Boundary Contract**:
- Input: Configuration (fleet size, tick interval, seed)
- Output: Stream of `TelemetryEvent` objects

**Key Design Decisions**:

1. **Latent Parameters**: Each GPU has hidden characteristics that aren't directly observed but affect behavior:
   - `health_score` (0-1): Overall health, affects error rates
   - `aging_rate` (0-0.01): How fast the GPU degrades over time
   - `thermal_resistance` (0.8-1.2): How well it dissipates heat
   - `error_susceptibility` (0.5-2.0): Multiplier for error rates

   **WHY**: Real GPUs have manufacturing variance. This creates realistic fleet diversity where some GPUs are inherently more problematic than others.

2. **Vectorized Simulation**: All GPUs are simulated in batch using NumPy arrays.
   - Temperature: `temps = base + load * thermal_factor + noise`
   - Errors: `errors = np.random.poisson(rate * susceptibility, size=n_gpus)`

   **WHY**: 50,000 GPUs with individual threads would be unmanageable. NumPy vectorization gives us O(1) complexity per tick regardless of fleet size.

3. **Deterministic Randomness**: All random operations use a seeded `np.random.Generator`.

   **WHY**: Reproducibility is essential for debugging, testing, and comparing experiments.

### Agent Layer (Feature Engineering)

**Responsibility**: Compute rolling features from raw telemetry without unbounded memory growth.

**Boundary Contract**:
- Input: `TelemetryEvent` stream
- Output: `EnrichedTelemetryEvent` stream (original + computed features)

**Key Design Decisions**:

1. **Memory-Bounded Windows**: Features use fixed-size ring buffers, not growing lists.
   ```python
   # BAD: Grows forever
   self.history.append(value)
   ema = sum(self.history[-100:]) / 100

   # GOOD: Fixed memory
   self.buffer[self.index % WINDOW_SIZE] = value
   ema = exponential_moving_average(self.buffer, alpha)
   ```

   **WHY**: At 50k GPUs × 1 event/sec × 1 hour = 180 million events. We cannot store history.

2. **Per-GPU State**: Each GPU maintains its own feature state in a pre-allocated array.
   ```python
   # All GPUs' EMA temps in one array
   self.ema_temps = np.zeros(n_gpus)
   ```

   **WHY**: Enables vectorized feature updates across all GPUs simultaneously.

3. **Feature Definitions**:
   - `temp_ema_5m`: Exponential moving average of temperature (α chosen for 5-minute half-life)
   - `ecc_rate_1h`: Rolling rate of ECC errors per hour
   - `throttle_duty_cycle_1h`: Fraction of time spent throttled in last hour

   **WHY**: These are standard signals used in real GPU health monitoring.

### Pipeline Layer (Sink)

**Responsibility**: Deliver enriched telemetry to downstream consumers.

**Boundary Contract**:
- Input: `EnrichedTelemetryEvent` stream
- Output: Depends on sink type (files, Kafka, etc.)

**Key Design Decisions**:

1. **Sink Abstraction**: All sinks implement a common interface:
   ```python
   class Sink(Protocol):
       def write(self, events: list[EnrichedTelemetryEvent]) -> None: ...
       def flush(self) -> None: ...
       def close(self) -> None: ...
   ```

   **WHY**: Easy to swap between local development (JSONL) and production (Kafka) without changing upstream code.

2. **Batch Writing**: Events are written in batches, not individually.

   **WHY**: I/O operations have fixed overhead. Batching amortizes this cost.

3. **JSONL Format**: One JSON object per line.
   ```json
   {"timestamp": "...", "gpu_id": "...", "metrics": {...}}
   {"timestamp": "...", "gpu_id": "...", "metrics": {...}}
   ```

   **WHY**: Easy to parse line-by-line (no need to load entire file), works with `jq`, grep-able, human-readable.

4. **File Rotation**: Files rotate by size (default 100MB) or time.

   **WHY**: Prevents single massive files, enables parallel processing of chunks, manageable for debugging.

## Failure Injection

Failures are injected at the simulator layer based on latent parameters and configurable probabilities.

### Thermal Events

```python
# GPU with poor thermal_resistance (< 0.9) under high load
# has elevated probability of thermal throttling
throttle_prob = base_prob * (1 / thermal_resistance) * load_factor
```

**Types**:
- Thermal throttling (temp > threshold)
- Power throttling (power draw exceeds limit)
- Memory throttling (high memory utilization)

### ECC Errors

```python
# GPUs with low health_score have higher error rates
# error_susceptibility amplifies this further
ecc_rate = base_rate * (1 - health_score) * error_susceptibility
```

**Types**:
- Correctable ECC (SRAM bit flips, corrected by hardware)
- Uncorrectable ECC (data corruption, often fatal)
- XID errors (driver-reported issues)

### Cascading Failures (Future)

```python
# When one GPU fails, nearby GPUs on same node may be affected
# due to shared thermals, power supply, or network
if gpu_failed:
    for neighbor in same_node_gpus:
        neighbor.stress_factor *= 1.2
```

**WHY**: Real failures are correlated. A failing power supply affects all GPUs in a node. This creates realistic failure patterns that are useful for training ML models.

## Observability Design

### Log Categories

1. **Explainer Logs**: What is happening and why
   ```
   INFO | Starting simulation with 1000 GPUs across 10 racks
   INFO | Using seed 42 for reproducible randomness
   INFO | Fleet initialized: 15 GPUs (1.5%) have health_score < 0.8
   ```

2. **Execution Logs**: What ran
   ```
   INFO | Tick 100/1000 completed in 45ms
   INFO | Generated 1000 events, wrote 245KB
   ```

3. **Error Logs**: Actionable messages with context
   ```
   ERROR | Failed to write to output/telemetry.jsonl: Permission denied
   ERROR | Suggestion: Check write permissions on output directory
   ERROR | Stack trace: ...
   ```

### Throughput Metrics

Logged periodically (every N ticks or every M seconds):

```
INFO | Throughput: 8,500 events/sec, 2.1 MB/sec
INFO | Lag: simulation 50ms behind wall clock
INFO | Drops: 0 events dropped (buffer full)
```

### Debug Mode

When `--log-level DEBUG` is set:

```
DEBUG | Sample event (GPU rack-003/node-007/gpu-002):
DEBUG |   temp=72.5°C, util=85%, mem=38.2GB, power=285W
DEBUG |   features: temp_ema=71.8°C, ecc_rate=0.002/h
```

Only samples 1 GPU per rack to avoid log spam at scale.

## Trade-offs and Alternatives Considered

### Why Pydantic over dataclasses?

**Chose Pydantic because**:
- Runtime validation catches config errors early
- JSON serialization is built-in
- Good error messages help users fix issues

**Alternative (dataclasses)**: Faster, but no validation.

### Why NumPy over raw Python?

**Chose NumPy because**:
- Vectorized operations are 100x+ faster for large arrays
- Memory layout is cache-friendly
- Standard in the ecosystem

**Alternative (Python lists)**: Simpler, but too slow for 50k GPUs.

### Why JSONL over CSV?

**Chose JSONL because**:
- Nested data (metrics, errors, throttle) fits naturally
- Self-describing (field names in every line)
- Easy to extend with new fields

**Alternative (CSV)**: Smaller files, but hard to represent nested data.

### Why Click over argparse?

**Chose Click because**:
- Cleaner decorator syntax
- Better help text formatting
- Easy to add subcommands later

**Alternative (argparse)**: Standard library, no extra dependency.

## Future Extensions

1. **Kafka Sink**: Real implementation with configurable batching, compression, and acknowledgment modes.

2. **Prometheus Metrics**: Expose `/metrics` endpoint for Grafana dashboards.

3. **GPU Failure Scenarios**: Library of realistic failure patterns (stuck at 100% util, thermal runaway, memory leaks).

4. **Cluster Topology**: Model network topology for realistic distributed failures.

5. **ML Integration**: Export features in format suitable for anomaly detection training.
