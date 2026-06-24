# Project 2 Hospital Implementation Plan

## Scope

Build a stochastic simulation of the temporary hospital ward system over `t = 0,...,365` days. The model should estimate blocking/overflow probabilities, relocated patients, and bed utilization for wards A, B, and C under different bed distributions, LOS assumptions, and total bed counts.

Assignment assumptions to encode explicitly:

- Ward A receives regular epidemic patients with `lambda_1(t) = -(1 / 3650)t^2 + (1 / 10)t`.
- Ward B receives intensive-care epidemic patients with `lambda_2(t) = lambda_1(t) / 5`.
- Ward C receives other patients with constant `lambda_3 = 6` patients/day.
- LOS is lognormal in the main model:
  - A: mean and standard deviation 8 days, `mu = log(4*sqrt(2))`, `sigma^2 = log(2)`.
  - B: mean and standard deviation 12 days, `mu = log(6*sqrt(2))`, `sigma^2 = log(2)`.
  - C: mean and standard deviation 10 days, `mu = log(5*sqrt(2))`, `sigma^2 = log(2)`.
- Exponential LOS sensitivity should use the same means: 8, 12, and 10 days.
- Total beds are distributed as `(beds_A, beds_B, beds_C)`, with `beds_C = total_beds - beds_A - beds_B`.
- If Ward B is full, an intensive-care patient overflows to Ward A. If Ward A is also full, count the patient as relocated.
- If Ward A is full for a regular patient, relocate them.
- If Ward C is full for a Ward C patient, relocate them.
- Start empty at `t = 0` unless we decide to add an extra warm-start sensitivity.

## Proposed Repository Structure

```text
Project2/
  Project 2 - Hospital.pdf
  implementation_plan.md
  hospital_model.py        # core simulator and data classes
  experiments.py           # bed-search and sensitivity experiments
  result_formatters.py     # tables/LaTeX/CSV summaries
  run_all.py               # one command to generate all outputs
  tests/
    test_hospital_model.py
  report/
    main.tex
    sources/
    generated/
      figures/
      results/
      formatted/
```

This mirrors the Project 1 pattern: simulation code produces stable JSON/CSV results and generated figures, then the report consumes those outputs.

## Core Simulation Design

Use a continuous-time discrete-event simulation.

1. Generate arrival events for each patient type.
   - For Ward C, use exponential interarrival times with rate 6/day.
   - For Wards A and B, use non-homogeneous Poisson arrivals. The simplest robust method is thinning with maximum rates `max(lambda_1) = 9.125/day` and `max(lambda_2) = 1.825/day`.
2. Generate LOS at admission.
   - Main run: lognormal using NumPy's `lognormal(mean=mu, sigma=sqrt(log(2)))`.
   - Sensitivity run: exponential with matching mean.
3. Process arrivals and departures in time order.
   - Maintain current occupancy for each ward.
   - On admission, schedule a departure at `arrival_time + LOS`.
   - Track occupancy integrals between event times for utilization.
4. Return one replication result containing:
   - Arrival counts by patient type.
   - Full/blocked counts by patient type.
   - ICU overflow count from B to A.
   - Relocated counts by patient type and total.
   - Ward utilization fractions.
   - Optional time-series snapshots for plotting.
5. Repeat many independent replications and report sample means with 95% confidence intervals.

## Whole-Team Plan

1. Agree on assumptions and interfaces.
   - Confirm the Ward B overflow rule when both B and A are full.
   - Decide whether baseline starts empty or includes an initial occupancy sensitivity.
   - Fix the output schema so both people can work independently.
2. Implement and validate the simulator.
   - Validate arrival rates, LOS means/standard deviations, occupancy bounds, and deterministic edge cases.
   - Use fixed seeds for reproducible debugging.
3. Produce baseline results.
   - Choose an initial plausible allocation, for example `(A=25, B=10, C=40)` or a small set of alternatives.
   - Run enough replications to get stable confidence intervals.
4. Search over 75-bed distributions.
   - First pass: evaluate all feasible `(A, B, C)` combinations with a modest number of replications.
   - Second pass: rerun the best candidates with more replications.
   - Objective: minimize mean total relocated patients.
   - Also report tradeoffs: ICU overflow, Ward A utilization, Ward C relocation, and total utilization.
5. Run sensitivity analyses.
   - Replace lognormal LOS with exponential LOS.
   - Repeat bed-count experiments for fewer beds and more beds, e.g. `60, 70, 75, 80, 100`.
   - Compare optimal allocations and performance measures.
6. Write the report.
   - Describe model, assumptions, validation, baseline results, optimization, LOS sensitivity, bed-count sensitivity, and recommendations.
   - Include confidence intervals and plots/tables rather than only point estimates.
7. Final QA.
   - Re-run `run_all.py` from a clean state.
   - Check generated tables and figures.
   - Build the report and sanity-check all conclusions against the output files.

## Person A Plan: Simulator Owner

Primary responsibility: make the hospital simulation correct, tested, and easy to call.

Deliverables:

- `hospital_model.py`
- `tests/test_hospital_model.py`
- Baseline replication output for a chosen allocation

Tasks:

1. Define the core data structures.
   - `BedAllocation(total_beds, beds_A, beds_B)`.
   - `SimulationConfig(horizon_days, los_distribution, seed, track_timeseries)`.
   - `ReplicationResult`.
2. Implement arrival generation.
   - Homogeneous Poisson generator for Ward C.
   - Thinning-based non-homogeneous Poisson generator for A and B.
   - Unit checks for approximate arrival counts over many generated years.
3. Implement LOS sampling.
   - Lognormal sampler using the assignment parameters.
   - Exponential sampler with matching means.
   - Tests for sample means and nonnegative LOS.
4. Implement the event loop.
   - Process departures before arrivals at the same timestamp.
   - Handle B-to-A overflow.
   - Count relocation when no eligible bed is available.
   - Integrate ward occupancies over time for utilization.
5. Add validation tests.
   - Zero beds means all relevant patients relocate.
   - Very large bed capacities imply near-zero relocation.
   - Occupancy never exceeds capacity.
   - Utilization is always between 0 and 1.
   - Same seed gives identical results.
6. Hand off a stable API to Person B.
   - Example: `run_replications(allocation, config, n_replications) -> SummaryResult`.
   - Include docstrings for all public functions.

## Person B Plan: Experiments and Report Owner

Primary responsibility: turn the simulator into project results, figures, and report material.

Deliverables:

- `experiments.py`
- `result_formatters.py`
- `run_all.py`
- Report skeleton and generated result tables/figures

Tasks:

1. Build the experiment runner around Person A's API.
   - Run many replications for one allocation.
   - Compute means, standard errors, and 95% confidence intervals.
   - Save results as JSON/CSV.
2. Implement bed-distribution search.
   - Enumerate feasible allocations for a given total bed count.
   - Run a coarse pass over all allocations.
   - Rerun top candidates with more replications.
   - Use common random numbers across allocations where practical.
3. Implement sensitivity experiments.
   - Compare lognormal vs exponential LOS.
   - Compare total beds such as `60, 70, 75, 80, 100`.
   - Produce compact tables showing optimal allocation and expected relocations.
4. Create plots.
   - Arrival intensity curves for A and B.
   - Heatmap or contour plot of total relocated patients over `(beds_A, beds_B)`.
   - Utilization bar chart for selected allocations.
   - Bed-count sensitivity plot.
5. Build report pipeline.
   - Set up `report/main.tex` using the Project 1 style.
   - Insert generated tables and figures.
   - Draft result interpretation and recommendations.
6. Integration checks.
   - Ensure `python run_all.py` regenerates all results.
   - Verify filenames are stable and report paths work.
   - Review simulator assumptions with Person A before final conclusions.

## Interface Contract Between A and B

Person A should expose functions like:

```python
def simulate_one_year(allocation, config, rng) -> ReplicationResult:
    ...

def run_replications(allocation, config, n_replications, seed) -> list[ReplicationResult]:
    ...
```

Person B should not depend on internal event-loop details. Person B only consumes replication results and summary functions.

Recommended result fields:

```text
regular_arrivals
icu_arrivals
ward_c_arrivals
regular_full_on_arrival
icu_b_full_on_arrival
icu_relocated
ward_c_full_on_arrival
regular_relocated
ward_c_relocated
total_relocated
icu_overflow_to_a
utilization_a
utilization_b
utilization_c
```

For the report, distinguish clearly between:

- `icu_b_full_on_arrival`: Ward B was full, so the ICU patient overflowed to Ward A.
- `icu_relocated`: both Ward B and Ward A were unavailable.

## Suggested Milestones

1. Day 1: Agree assumptions, create skeleton files, implement arrival/LOS generators.
2. Day 2: Finish event-loop simulator and basic tests.
3. Day 3: Implement replication summaries and baseline experiments.
4. Day 4: Run bed allocation search for 75 beds.
5. Day 5: Run LOS and total-bed sensitivity experiments.
6. Day 6: Draft report with figures and tables.
7. Day 7: Final rerun, report polish, and consistency checks.

## Main Risks

- Ambiguity around intensive-care patients when both Ward B and Ward A are full. We should state the chosen interpretation.
- Empty initial state may understate early Ward C occupancy. If time permits, add a warm-start sensitivity.
- Exhaustive search can become slow if replication counts are too high. Use a coarse-to-fine search.
- Lognormal LOS can create long stays, so use enough replications and confidence intervals.
- Optimization by only total relocated patients may hide unacceptable ICU overflow. Report secondary metrics even if the objective is total relocations.
