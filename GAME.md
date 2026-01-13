# Fleet Health Simulator - Learning Game

Welcome to the Fleet Health Simulator learning game! Progress through 7 levels to master GPU fleet monitoring, from basic observation to ML-powered anomaly detection.

## How It Works

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                           YOUR LEARNING JOURNEY                              │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│   Level 1        Level 2        Level 3        Level 4                      │
│   ┌──────┐       ┌──────┐       ┌──────┐       ┌──────┐                     │
│   │ 👁️  │──────▶│ 📊  │──────▶│ 🔧  │──────▶│ 🔍  │                     │
│   │Observer│     │Analyst│      │Engineer│     │Hunter│                     │
│   └──────┘       └──────┘       └──────┘       └──────┘                     │
│                                                                              │
│   Level 5        Level 6        Level 7                                      │
│   ┌──────┐       ┌──────┐       ┌──────┐                                    │
│   │ 💥  │──────▶│ 🤖  │──────▶│ 🏗️  │                                    │
│   │Injector│    │ML Eng │      │Architect│                                  │
│   └──────┘       └──────┘       └──────┘                                    │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

## Quick Start

```bash
# Check your current progress
python -m fleet_health_sim game status

# Start the current challenge
python -m fleet_health_sim game challenge

# Verify you completed a challenge
python -m fleet_health_sim game verify

# Get a hint for the current challenge
python -m fleet_health_sim game hint
```

---

## Level 1: Observer 👁️
**Goal**: Understand what GPU telemetry looks like

### What You'll Learn
- How to run the simulator
- Structure of telemetry events
- Key metrics: temperature, utilization, power, ECC errors
- How to read JSONL output

### Challenges

#### 1.1 First Run
Run the simulator and generate your first telemetry.
```bash
python -m fleet_health_sim run --config config.yaml --ticks 10
```
**Verify**: Output file exists in `./output/`

#### 1.2 Read the Data
Open the output file and find:
- What is the GPU ID format?
- What temperature range do you see?
- Are any GPUs throttled?

**Verify**: Answer quiz questions correctly

#### 1.3 JSON Explorer
Use `jq` or Python to extract all unique rack IDs from the output.
```bash
# Hint: Try this
cat output/*.jsonl | jq -s '[.[].rack_id] | unique'
```
**Verify**: List all rack IDs correctly

### Achievements
- 🏆 **First Blood**: Generated your first telemetry
- 🏆 **Data Reader**: Successfully parsed JSONL output
- 🏆 **Fleet Mapper**: Identified all racks in the fleet

---

## Level 2: Analyst 📊
**Goal**: Query and analyze fleet telemetry

### What You'll Learn
- Filtering telemetry by GPU, rack, or metric
- Understanding metric distributions
- Identifying statistical outliers
- Time-series patterns

### Challenges

#### 2.1 Hot Spotting
Find the 5 hottest GPUs (by max temperature) in a simulation run.
```bash
python -m fleet_health_sim run -c config.yaml -n 100 -t 50
# Then analyze the output...
```
**Verify**: Submit the 5 GPU IDs

#### 2.2 Rack Analysis
Calculate the average temperature per rack. Which rack runs hottest?
**Verify**: Identify the hottest rack

#### 2.3 Throttle Detective
Find all GPUs that were throttled for more than 10 seconds total.
**Verify**: Count matches expected number

#### 2.4 Error Rates
Calculate the ECC error rate (errors per GPU per hour) for the fleet.
**Verify**: Rate within expected range

### Achievements
- 🏆 **Hot Spotter**: Found the hottest GPUs
- 🏆 **Rack Master**: Analyzed per-rack statistics
- 🏆 **Throttle Hunter**: Identified throttled GPUs
- 🏆 **Error Analyst**: Calculated fleet error rates

---

## Level 3: Feature Engineer 🔧
**Goal**: Understand and extend the feature engineering pipeline

### What You'll Learn
- How EMA (Exponential Moving Average) works
- Ring buffers for memory-bounded computation
- Rolling window calculations
- Adding new features

### Challenges

#### 3.1 EMA Deep Dive
Modify the EMA alpha value and observe how it affects smoothing.
- Run with alpha=0.1 (fast response)
- Run with alpha=0.001 (slow response)
- Compare the temp_ema_5m values

**Verify**: Explain the difference in your own words

#### 3.2 New Feature: Power EMA
Add a new feature `power_ema_5m` to the FeatureEngine.
Edit `src/fleet_health_sim/agent/features.py`

**Verify**: Run tests, new feature appears in output

#### 3.3 Memory Bound Proof
Prove that the feature engine memory doesn't grow over time:
- Run for 100 ticks, measure memory
- Run for 10000 ticks, measure memory
- Memory should be similar

**Verify**: Submit memory measurements

#### 3.4 Custom Window
Add a configurable `temp_max_1h` feature that tracks the maximum temperature seen in the last hour.

**Verify**: Feature works correctly in tests

### Achievements
- 🏆 **EMA Master**: Understand exponential smoothing
- 🏆 **Feature Creator**: Added a new feature
- 🏆 **Memory Guardian**: Proved memory bounds
- 🏆 **Window Wizard**: Implemented custom window function

---

## Level 4: Anomaly Hunter 🔍
**Goal**: Detect unhealthy GPUs and anomalies

### What You'll Learn
- Signs of GPU degradation
- Threshold-based detection
- Statistical anomaly detection
- Correlation between metrics

### Challenges

#### 4.1 Health Score Correlation
Run a large simulation (1000 GPUs, 500 ticks) and analyze:
- Do GPUs with low health_score have more errors?
- Do they run hotter?

**Verify**: Submit correlation analysis

#### 4.2 Threshold Alerter
Write a simple alerter that flags GPUs when:
- Temperature > 80°C for 5+ consecutive ticks
- ECC rate > 1 error/hour
- Throttle duty cycle > 20%

Create `src/fleet_health_sim/alerter.py`

**Verify**: Alerter catches known-bad GPUs in test

#### 4.3 Anomaly Detector
Implement a Z-score based anomaly detector:
- Flag GPUs whose temperature is >3 std devs from fleet mean

**Verify**: Detector identifies outliers correctly

#### 4.4 Predictive Signal
Find a leading indicator: which metric predicts throttling before it happens?

**Verify**: Document your finding

### Achievements
- 🏆 **Correlation Detective**: Found health correlations
- 🏆 **Alert Builder**: Created threshold alerter
- 🏆 **Anomaly Finder**: Built statistical detector
- 🏆 **Prophet**: Found predictive signals

---

## Level 5: Failure Injector 💥
**Goal**: Understand and create failure scenarios

### What You'll Learn
- How failure injection works
- Realistic failure patterns
- Cascading failures
- Testing with controlled chaos

### Challenges

#### 5.1 Enable Failures
Modify `config.yaml` to enable thermal spike injection.
Run and observe the effects.

**Verify**: Capture a thermal spike event

#### 5.2 Implement Memory Leak
Complete the memory leak failure injection in the simulator.
Edit `src/fleet_health_sim/simulator/engine.py`

**Verify**: Memory leak causes OOM-like behavior

#### 5.3 Cascading Doom
Implement cascading failures where one GPU failure increases stress on neighbors.

**Verify**: Cascade spreads across node

#### 5.4 Chaos Scenario
Create a "stress test" config that simulates a data center cooling failure:
- All GPUs gradually heat up
- Throttling cascades across racks
- Some GPUs fail completely

**Verify**: Scenario runs as designed

### Achievements
- 🏆 **Chaos Beginner**: Enabled first failure
- 🏆 **Leak Creator**: Implemented memory leak
- 🏆 **Cascade Master**: Built cascading failures
- 🏆 **Chaos Architect**: Designed complex scenario

---

## Level 6: ML Engineer 🤖
**Goal**: Apply machine learning to fleet health

### What You'll Learn
- Feature export for ML
- Training anomaly detection models
- Model evaluation
- Online vs offline inference

### Challenges

#### 6.1 Dataset Export
Export simulation data in ML-ready format (CSV or Parquet).
Create `src/fleet_health_sim/export.py`

**Verify**: Export works, data is valid

#### 6.2 Isolation Forest
Train a scikit-learn Isolation Forest on the telemetry.
- Split data: 80% normal, 20% with injected failures
- Train on normal, test on both

**Verify**: Model achieves >80% recall on failures

#### 6.3 LSTM Predictor
Build a simple LSTM that predicts if a GPU will throttle in the next 10 ticks.

**Verify**: Model beats random baseline

#### 6.4 Online Inference
Integrate your best model into the pipeline:
- Add predictions to EnrichedTelemetryEvent
- Log predicted failures

**Verify**: End-to-end pipeline works

### Achievements
- 🏆 **Data Exporter**: Created ML dataset
- 🏆 **Forest Ranger**: Trained Isolation Forest
- 🏆 **Time Traveler**: Built LSTM predictor
- 🏆 **ML Pipeline Master**: Integrated model

---

## Level 7: Architect 🏗️
**Goal**: Scale and optimize the system

### What You'll Learn
- Performance profiling
- Scaling to 50k GPUs
- Kafka integration
- Production considerations

### Challenges

#### 7.1 Profile It
Profile the simulator at 10k GPUs:
- Where is time spent?
- What are the bottlenecks?

**Verify**: Submit profiling report

#### 7.2 Optimize Serialization
The slowest part is creating Pydantic objects. Optimize it:
- Try orjson for faster JSON
- Consider batch serialization

**Verify**: 2x throughput improvement

#### 7.3 Kafka Integration
Implement the real Kafka sink:
- Install confluent-kafka
- Produce to local Kafka/Redpanda
- Handle backpressure

**Verify**: Messages appear in Kafka topic

#### 7.4 50K Scale
Run at 50,000 GPUs:
- Tune config for performance
- Monitor memory usage
- Achieve >5000 events/sec

**Verify**: Performance metrics achieved

### Achievements
- 🏆 **Profiler**: Identified bottlenecks
- 🏆 **Speed Demon**: Optimized performance
- 🏆 **Kafka Master**: Integrated Kafka
- 🏆 **Scale Lord**: Ran at 50k GPUs
- 🏆 **FLEET MASTER**: Completed all levels!

---

## Progress Tracking

Your progress is saved in `.fleet-game/progress.json`:

```json
{
  "current_level": 1,
  "completed_challenges": [],
  "achievements": [],
  "started_at": "2024-01-15T10:00:00Z"
}
```

## Tips

1. **Read the code**: The best way to learn is to read the source
2. **Use DEBUG logging**: `--log-level DEBUG` shows what's happening
3. **Small scale first**: Test with 100 GPUs before scaling up
4. **Check the tests**: Tests show expected behavior
5. **Ask for hints**: `python -m fleet_health_sim game hint`

## Leaderboard (Local)

Track your completion time:
```bash
python -m fleet_health_sim game leaderboard
```

Good luck, Fleet Commander! 🚀
