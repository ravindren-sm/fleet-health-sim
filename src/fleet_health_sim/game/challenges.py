# =============================================================================
# Fleet Health Simulator - Challenge Definitions
# =============================================================================
# Defines all levels and challenges for the learning game.
# Each challenge has:
# - Description: What to do
# - Learning: What you'll learn
# - Hint: Help if stuck
# - Verify: How completion is checked
# =============================================================================

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from fleet_health_sim.game.progress import GameProgress


@dataclass
class Challenge:
    """
    A single challenge within a level.

    Challenges are the atomic units of learning. Each one teaches
    a specific concept and requires the player to demonstrate understanding.
    """
    id: str                    # e.g., "1.1"
    name: str                  # e.g., "First Run"
    description: str           # What to do
    learning: str              # What you'll learn
    task: str                  # Specific task instructions
    hint: str                  # Help if stuck
    verify_type: str           # How to verify: "auto", "quiz", "code", "manual"
    verify_data: Optional[dict] = None  # Data for verification


@dataclass
class Level:
    """
    A level containing multiple challenges.

    Levels represent major milestones in the learning journey.
    Each level focuses on a specific skill area.
    """
    number: int                # 1-7
    name: str                  # e.g., "Observer"
    emoji: str                 # e.g., "👁️"
    goal: str                  # Level goal description
    challenges: list[Challenge]


# =============================================================================
# Level 1: Observer - Learn to see the data
# =============================================================================

LEVEL_1 = Level(
    number=1,
    name="Observer",
    emoji="👁️",
    goal="Understand what GPU telemetry looks like",
    challenges=[
        Challenge(
            id="1.1",
            name="First Run",
            description="Run the simulator and generate your first telemetry",
            learning="How to run the simulator and where output goes",
            task="""Run the simulator with a small configuration:

    python -m fleet_health_sim run --config config.yaml --ticks 10

Check that output files were created in ./output/""",
            hint="Look for .jsonl files in the output directory after running",
            verify_type="auto",
            verify_data={"check": "output_exists"},
        ),
        Challenge(
            id="1.2",
            name="Read the Data",
            description="Open the output file and understand the telemetry structure",
            learning="Structure of telemetry events and key metrics",
            task="""Open an output .jsonl file and answer:
1. What is the GPU ID format? (e.g., "gpu-00001")
2. What temperature range do you see?
3. Are any GPUs throttled? (check throttle.is_throttled)

Use: cat output/*.jsonl | head -5 | python -m json.tool""",
            hint="Each line is a JSON object. Look for the 'gpu_id', 'metrics.temperature_c', and 'throttle' fields",
            verify_type="quiz",
            verify_data={
                "questions": [
                    {"q": "What prefix do GPU IDs have?", "a": "gpu-"},
                    {"q": "Are temperatures typically between 30-90°C?", "a": "yes"},
                ]
            },
        ),
        Challenge(
            id="1.3",
            name="JSON Explorer",
            description="Extract and analyze data from the telemetry",
            learning="Using command-line tools to parse JSONL",
            task="""Extract all unique rack IDs from the output using jq or Python:

Option A (jq):
    cat output/*.jsonl | jq -s '[.[].rack_id] | unique'

Option B (Python):
    python -c "
import json, glob
racks = set()
for f in glob.glob('output/*.jsonl'):
    for line in open(f):
        racks.add(json.loads(line)['rack_id'])
print(sorted(racks))
"

How many unique racks are there?""",
            hint="With default config (10 racks), you should see rack-000 through rack-009",
            verify_type="quiz",
            verify_data={
                "questions": [
                    {"q": "How many racks in default config?", "a": "10"},
                ]
            },
        ),
        Challenge(
            id="1.4",
            name="Metrics Deep Dive",
            description="Understand each metric and its meaning",
            learning="What each telemetry field represents and why it matters",
            task="""For each metric, write down:
1. temperature_c: What causes it to rise?
2. utilization_pct: What does 0% vs 100% mean?
3. power_watts: How does it relate to utilization?
4. ecc_correctable: What does this error mean?
5. throttle.is_throttled: When does this happen?

Write your answers in a file: docs/metrics-notes.md""",
            hint="Check DESIGN.md for explanations of each metric",
            verify_type="manual",
            verify_data={"file": "docs/metrics-notes.md"},
        ),
    ],
)

# =============================================================================
# Level 2: Analyst - Query and analyze the data
# =============================================================================

LEVEL_2 = Level(
    number=2,
    name="Analyst",
    emoji="📊",
    goal="Query and analyze fleet telemetry",
    challenges=[
        Challenge(
            id="2.1",
            name="Hot Spotting",
            description="Find the hottest GPUs in the fleet",
            learning="Filtering and sorting telemetry data",
            task="""Run a simulation and find the 5 hottest GPUs:

    python -m fleet_health_sim run -c config.yaml -n 100 -t 50

Then analyze the output to find GPUs with highest max temperature.
Write a Python script: scripts/find_hot_gpus.py""",
            hint="""Use this pattern:
import json, glob
from collections import defaultdict

max_temps = defaultdict(float)
for f in glob.glob('output/*.jsonl'):
    for line in open(f):
        data = json.loads(line)
        gpu = data['gpu_id']
        temp = data['metrics']['temperature_c']
        max_temps[gpu] = max(max_temps[gpu], temp)

# Sort and get top 5
top5 = sorted(max_temps.items(), key=lambda x: -x[1])[:5]
print(top5)""",
            verify_type="code",
            verify_data={"file": "scripts/find_hot_gpus.py"},
        ),
        Challenge(
            id="2.2",
            name="Rack Analysis",
            description="Calculate average temperature per rack",
            learning="Aggregating metrics by organizational unit",
            task="""Write a script that:
1. Reads all telemetry from output/
2. Groups by rack_id
3. Calculates mean temperature per rack
4. Identifies the hottest rack

Save as: scripts/rack_analysis.py""",
            hint="Use a dict to accumulate (sum, count) per rack, then compute mean",
            verify_type="code",
            verify_data={"file": "scripts/rack_analysis.py"},
        ),
        Challenge(
            id="2.3",
            name="Throttle Detective",
            description="Find GPUs that throttled frequently",
            learning="Analyzing boolean time-series data",
            task="""Find all GPUs that were throttled for more than 10 seconds total.

Remember: Each telemetry event has a throttle.duration_sec field.
Write: scripts/throttle_analysis.py""",
            hint="Sum up the max throttle duration seen for each GPU",
            verify_type="code",
            verify_data={"file": "scripts/throttle_analysis.py"},
        ),
        Challenge(
            id="2.4",
            name="Error Rate Calculator",
            description="Calculate fleet-wide ECC error rates",
            learning="Computing rates from cumulative counters",
            task="""Calculate:
1. Total ECC correctable errors across fleet
2. Total ECC uncorrectable errors across fleet
3. Error rate per GPU per hour

Note: ecc_correctable is cumulative, so look at final values.
Write: scripts/error_rates.py""",
            hint="Use the last event per GPU to get final cumulative counts",
            verify_type="code",
            verify_data={"file": "scripts/error_rates.py"},
        ),
    ],
)

# =============================================================================
# Level 3: Feature Engineer - Build derived metrics
# =============================================================================

LEVEL_3 = Level(
    number=3,
    name="Feature Engineer",
    emoji="🔧",
    goal="Understand and extend the feature engineering pipeline",
    challenges=[
        Challenge(
            id="3.1",
            name="EMA Deep Dive",
            description="Experiment with EMA alpha values",
            learning="How exponential moving average smoothing works",
            task="""Modify config.yaml to try different EMA alphas:
1. alpha_5m: 0.1 (fast response)
2. alpha_5m: 0.001 (slow response)

Run each and compare the temp_ema_5m values in output.
Document your findings in: docs/ema-experiment.md""",
            hint="Higher alpha = faster response to changes. Lower alpha = more smoothing.",
            verify_type="manual",
            verify_data={"file": "docs/ema-experiment.md"},
        ),
        Challenge(
            id="3.2",
            name="Add Power EMA",
            description="Add a new power_ema_5m feature",
            learning="How to extend the feature engine",
            task="""Edit src/fleet_health_sim/agent/features.py to add:
- power_ema_5m: EMA of power_watts

Steps:
1. Add power_ema array in __init__
2. Update it in process() like temp_ema
3. Add to ComputedFeatures in schemas/telemetry.py
4. Run tests to verify

Run: python -m pytest tests/test_features.py -v""",
            hint="Copy the pattern used for temp_ema, but for power_watts",
            verify_type="auto",
            verify_data={"check": "feature_exists", "feature": "power_ema_5m"},
        ),
        Challenge(
            id="3.3",
            name="Memory Bound Proof",
            description="Prove feature engine memory doesn't grow",
            learning="Why ring buffers are important for streaming",
            task="""Write a script that:
1. Creates a FeatureEngine
2. Processes 100 events, measures memory
3. Processes 10000 events, measures memory
4. Asserts memory growth is < 10%

Save as: scripts/memory_test.py
Use: import tracemalloc for memory measurement""",
            hint="tracemalloc.start() / tracemalloc.get_traced_memory()",
            verify_type="code",
            verify_data={"file": "scripts/memory_test.py"},
        ),
        Challenge(
            id="3.4",
            name="Max Temperature Window",
            description="Add a temp_max_1h feature",
            learning="Implementing custom window functions",
            task="""Add a new feature: temp_max_1h
- Maximum temperature seen in the rolling window
- Uses the existing temp_history RingBuffer
- Add method to RingBuffer: max() -> np.ndarray

Update:
1. agent/features.py - add the feature
2. schemas/telemetry.py - add to ComputedFeatures
3. tests/test_features.py - add test

Run: python -m pytest tests/ -v""",
            hint="Add a max() method to RingBuffer that returns self.data[:, :self.count].max(axis=1)",
            verify_type="auto",
            verify_data={"check": "feature_exists", "feature": "temp_max_1h"},
        ),
    ],
)

# =============================================================================
# Level 4: Anomaly Hunter - Detect problems
# =============================================================================

LEVEL_4 = Level(
    number=4,
    name="Anomaly Hunter",
    emoji="🔍",
    goal="Detect unhealthy GPUs and anomalies",
    challenges=[
        Challenge(
            id="4.1",
            name="Health Correlation",
            description="Analyze correlation between health and errors",
            learning="Statistical correlation in telemetry",
            task="""Run a large simulation:
    python -m fleet_health_sim run -c config.yaml -n 1000 -t 500

Analyze:
1. Do GPUs with more ECC errors have lower health scores?
2. Do they run hotter?

You'll need to access latent params. Modify the simulator to log them,
or add a --dump-fleet flag.

Document in: docs/health-correlation.md""",
            hint="Add a method to Fleet that exports latent params to JSON",
            verify_type="manual",
            verify_data={"file": "docs/health-correlation.md"},
        ),
        Challenge(
            id="4.2",
            name="Threshold Alerter",
            description="Build a simple rule-based alerter",
            learning="Threshold-based anomaly detection",
            task="""Create src/fleet_health_sim/alerter.py with:

class ThresholdAlerter:
    def check(self, event: TelemetryEvent) -> list[Alert]

Alert if:
- Temperature > 80°C
- ECC rate > 1/hour (from features)
- Throttle duty > 20% (from features)

Add CLI command: python -m fleet_health_sim alert --config config.yaml""",
            hint="Create an Alert dataclass with severity, gpu_id, message",
            verify_type="code",
            verify_data={"file": "src/fleet_health_sim/alerter.py"},
        ),
        Challenge(
            id="4.3",
            name="Z-Score Detector",
            description="Implement statistical anomaly detection",
            learning="Z-score based outlier detection",
            task="""Add to alerter.py:

class ZScoreDetector:
    def __init__(self, threshold: float = 3.0):
        self.threshold = threshold

    def fit(self, events: list[TelemetryEvent]) -> None:
        # Calculate mean and std of temperatures

    def detect(self, event: TelemetryEvent) -> bool:
        # Return True if temp is > threshold std devs from mean

Test with injected anomalies.""",
            hint="Use numpy for mean/std. Z-score = (value - mean) / std",
            verify_type="code",
            verify_data={"file": "src/fleet_health_sim/alerter.py", "class": "ZScoreDetector"},
        ),
        Challenge(
            id="4.4",
            name="Predictive Signal",
            description="Find leading indicators for throttling",
            learning="Predictive analytics concepts",
            task="""Analyze data to find: what metric best predicts throttling?

Hypothesis: Temperature rise precedes throttling.

Test:
1. For each throttle event, look at temp 5 ticks before
2. Compare to non-throttle baseline
3. Calculate predictive power

Document findings in: docs/predictive-signals.md""",
            hint="Use time-shifted correlation analysis",
            verify_type="manual",
            verify_data={"file": "docs/predictive-signals.md"},
        ),
    ],
)

# =============================================================================
# Level 5: Failure Injector - Create chaos
# =============================================================================

LEVEL_5 = Level(
    number=5,
    name="Failure Injector",
    emoji="💥",
    goal="Understand and create failure scenarios",
    challenges=[
        Challenge(
            id="5.1",
            name="Enable Failures",
            description="Turn on failure injection",
            learning="Configuration of failure modes",
            task="""Modify config.yaml:

failure_injection:
  enabled: true
  thermal_spike:
    enabled: true
    probability_per_tick: 0.001

Run simulation and observe thermal spikes in output.
Document observed spikes in: docs/failure-observations.md""",
            hint="Look for sudden temperature jumps in the telemetry",
            verify_type="manual",
            verify_data={"file": "docs/failure-observations.md"},
        ),
        Challenge(
            id="5.2",
            name="Memory Leak Injection",
            description="Implement memory leak failure mode",
            learning="Simulating gradual degradation",
            task="""In simulator/engine.py, implement memory leak injection:

When enabled:
1. Select GPUs randomly (based on probability)
2. Gradually increase their memory_used each tick
3. Eventually they should hit memory_total

Add the logic in _simulate_tick() method.""",
            hint="Add a _memory_leak_targets array and increment their memory each tick",
            verify_type="code",
            verify_data={"file": "src/fleet_health_sim/simulator/engine.py", "contains": "memory_leak"},
        ),
        Challenge(
            id="5.3",
            name="Cascading Failures",
            description="Make failures spread to neighbors",
            learning="Modeling correlated failures",
            task="""Implement cascade logic:

When a GPU fails (uncorrectable ECC or hard failure):
1. Find GPUs on the same node
2. Increase their stress (higher error rates)
3. Model thermal cascade (shared cooling)

Add: simulator/cascade.py with CascadeModel class""",
            hint="Use fleet.node_indices to find neighbors",
            verify_type="code",
            verify_data={"file": "src/fleet_health_sim/simulator/cascade.py"},
        ),
        Challenge(
            id="5.4",
            name="Chaos Scenario",
            description="Design a complex failure scenario",
            learning="Chaos engineering concepts",
            task="""Create config-chaos.yaml that simulates:
"Data center cooling failure"

Effects:
1. All GPUs gradually heat up (ambient temp rises)
2. Throttling spreads rack by rack
3. Some GPUs fail completely (hard failure)
4. Duration: 100 ticks

Run and capture metrics. Document in: docs/chaos-scenario.md""",
            hint="Use multiple failure modes together with increasing probabilities",
            verify_type="manual",
            verify_data={"file": "config-chaos.yaml"},
        ),
    ],
)

# =============================================================================
# Level 6: ML Engineer - Apply machine learning
# =============================================================================

LEVEL_6 = Level(
    number=6,
    name="ML Engineer",
    emoji="🤖",
    goal="Apply machine learning to fleet health",
    challenges=[
        Challenge(
            id="6.1",
            name="Dataset Export",
            description="Export training data for ML",
            learning="Data preparation for machine learning",
            task="""Create src/fleet_health_sim/export.py:

def export_to_csv(input_dir: str, output_file: str) -> None:
    '''Export JSONL to flat CSV for ML training'''

Flatten nested fields:
- metrics.temperature_c -> temperature_c
- features.temp_ema_5m -> temp_ema_5m
- etc.

Add CLI: python -m fleet_health_sim export --input output/ --output data.csv""",
            hint="Use pandas DataFrame for easy CSV export",
            verify_type="code",
            verify_data={"file": "src/fleet_health_sim/export.py"},
        ),
        Challenge(
            id="6.2",
            name="Isolation Forest",
            description="Train unsupervised anomaly detection",
            learning="Isolation Forest for anomaly detection",
            task="""Create notebooks/isolation_forest.ipynb:

1. Load exported data
2. Split: 80% normal, 20% with failures
3. Train IsolationForest on normal data
4. Evaluate on test set
5. Calculate precision/recall

Target: >80% recall on failures""",
            hint="pip install scikit-learn; from sklearn.ensemble import IsolationForest",
            verify_type="manual",
            verify_data={"file": "notebooks/isolation_forest.ipynb"},
        ),
        Challenge(
            id="6.3",
            name="Time Series Prediction",
            description="Predict future throttling",
            learning="Sequence modeling for prediction",
            task="""Create notebooks/throttle_predictor.ipynb:

Build a model that predicts: "Will this GPU throttle in the next 10 ticks?"

Options:
- LSTM with PyTorch/TensorFlow
- XGBoost with lagged features
- Simple logistic regression baseline

Compare performance against random baseline.""",
            hint="Create features: temp_t, temp_t-1, temp_t-2, ..., temp_t-10",
            verify_type="manual",
            verify_data={"file": "notebooks/throttle_predictor.ipynb"},
        ),
        Challenge(
            id="6.4",
            name="Online Inference",
            description="Integrate model into pipeline",
            learning="Real-time ML inference",
            task="""Add model inference to the pipeline:

1. Create src/fleet_health_sim/ml/predictor.py
2. Load trained model at startup
3. Add prediction to EnrichedTelemetryEvent:
   - predicted_throttle_prob: float
4. Log predictions

Run end-to-end with live predictions.""",
            hint="Add a ModelPredictor class that loads from pickle/ONNX",
            verify_type="code",
            verify_data={"file": "src/fleet_health_sim/ml/predictor.py"},
        ),
    ],
)

# =============================================================================
# Level 7: Architect - Scale and optimize
# =============================================================================

LEVEL_7 = Level(
    number=7,
    name="Architect",
    emoji="🏗️",
    goal="Scale and optimize the system",
    challenges=[
        Challenge(
            id="7.1",
            name="Performance Profile",
            description="Profile the simulator bottlenecks",
            learning="Python profiling techniques",
            task="""Profile the simulator at 10k GPUs:

python -m cProfile -o profile.out -m fleet_health_sim run \\
    -c config.yaml -n 10000 -t 100

Analyze:
python -c "import pstats; p = pstats.Stats('profile.out'); p.sort_stats('cumtime').print_stats(20)"

Document bottlenecks in: docs/profiling-report.md""",
            hint="Look for time spent in Pydantic validation and JSON serialization",
            verify_type="manual",
            verify_data={"file": "docs/profiling-report.md"},
        ),
        Challenge(
            id="7.2",
            name="Optimize Serialization",
            description="Speed up JSON serialization",
            learning="Performance optimization techniques",
            task="""The bottleneck is likely Pydantic/JSON. Optimize:

Option 1: Use orjson instead of json
    pip install orjson

Option 2: Batch serialize with model_dump()

Option 3: Use __slots__ in dataclasses

Target: 2x throughput improvement
Document changes in: docs/optimization.md""",
            hint="orjson.dumps() is 10x faster than json.dumps()",
            verify_type="manual",
            verify_data={"file": "docs/optimization.md"},
        ),
        Challenge(
            id="7.3",
            name="Kafka Integration",
            description="Implement real Kafka sink",
            learning="Kafka producer patterns",
            task="""Complete the KafkaSink in pipeline/sinks.py:

1. pip install confluent-kafka
2. Create Producer with config
3. Implement produce() with proper error handling
4. Handle backpressure with poll()

Test with local Kafka/Redpanda:
    docker run -p 9092:9092 vectorized/redpanda""",
            hint="Use producer.poll(0) to handle delivery callbacks",
            verify_type="code",
            verify_data={"file": "src/fleet_health_sim/pipeline/sinks.py", "contains": "confluent_kafka"},
        ),
        Challenge(
            id="7.4",
            name="50K Scale",
            description="Run at maximum scale",
            learning="Large-scale systems thinking",
            task="""Run at 50,000 GPUs:

1. Create config-50k.yaml with optimized settings
2. Monitor memory usage (should stay under 4GB)
3. Measure throughput (target: >5000 events/sec)
4. Run for 1000 ticks without issues

Document your configuration and results in: docs/scale-report.md

Congratulations - you are now a FLEET MASTER! 🏆""",
            hint="Disable realtime mode, increase tick interval, batch writes",
            verify_type="manual",
            verify_data={"file": "docs/scale-report.md"},
        ),
    ],
)

# =============================================================================
# All Levels
# =============================================================================

LEVELS = [LEVEL_1, LEVEL_2, LEVEL_3, LEVEL_4, LEVEL_5, LEVEL_6, LEVEL_7]


def get_level(level_num: int) -> Optional[Level]:
    """Get a level by number (1-7)."""
    if 1 <= level_num <= 7:
        return LEVELS[level_num - 1]
    return None


def get_challenge(level_num: int, challenge_num: int) -> Optional[Challenge]:
    """Get a specific challenge."""
    level = get_level(level_num)
    if level and 1 <= challenge_num <= len(level.challenges):
        return level.challenges[challenge_num - 1]
    return None


def get_current_challenge(progress: GameProgress) -> Optional[Challenge]:
    """Get the current challenge based on progress."""
    return get_challenge(progress.current_level, progress.current_challenge)
