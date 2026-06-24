import sys
import unittest
from pathlib import Path

import numpy as np


PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_DIR))

from hospital_model import BedAllocation, HospitalSimulation, SimulationConfig


class DeterministicHospitalSimulation(HospitalSimulation):
    def __init__(self, bed_allocation, config, arrivals, los):
        super().__init__(bed_allocation, config)
        self.fixed_arrivals = arrivals
        self.fixed_los = los

    def generate_arrivals(self):
        return self.fixed_arrivals

    def sample_los(self, patient_type):
        return self.fixed_los[patient_type]


class HospitalModelTests(unittest.TestCase):
    def test_bed_allocation_computes_ward_c_capacity(self):
        allocation = BedAllocation(total_beds=75, beds_a=25, beds_b=10)

        self.assertEqual(allocation.beds_a, 25)
        self.assertEqual(allocation.beds_b, 10)
        self.assertEqual(allocation.beds_c, 40)
        self.assertEqual(allocation.total_beds, 75)

    def test_bed_allocation_rejects_invalid_values(self):
        with self.assertRaises(ValueError):
            BedAllocation(total_beds=75, beds_a=-1, beds_b=10)

        with self.assertRaises(ValueError):
            BedAllocation(total_beds=75, beds_a=70, beds_b=10)

    def test_simulation_config_rejects_invalid_values(self):
        with self.assertRaises(ValueError):
            SimulationConfig(horizon_days=0)

        with self.assertRaises(ValueError):
            SimulationConfig(los_distribution="normal")

    def test_arrival_rate_functions_match_assignment(self):
        sim = HospitalSimulation(BedAllocation(75, 25, 10), SimulationConfig())

        self.assertAlmostEqual(sim.lambda_A(0), 0)
        self.assertAlmostEqual(sim.lambda_A(365), 0)
        self.assertAlmostEqual(sim.lambda_A(182.5), 9.125)
        self.assertAlmostEqual(sim.lambda_B(182.5), 1.825)
        self.assertEqual(sim.lambda_C(100), 6)

    def test_los_sampler_has_reasonable_means(self):
        sample_size = 20000

        lognormal_sim = HospitalSimulation(
            BedAllocation(75, 25, 10),
            SimulationConfig(seed=1, los_distribution="lognormal"),
        )
        exponential_sim = HospitalSimulation(
            BedAllocation(75, 25, 10),
            SimulationConfig(seed=1, los_distribution="exponential"),
        )

        lognormal_a = np.mean([lognormal_sim.sample_los("A") for _ in range(sample_size)])
        exponential_b = np.mean([exponential_sim.sample_los("B") for _ in range(sample_size)])

        self.assertAlmostEqual(lognormal_a, 8, delta=0.25)
        self.assertAlmostEqual(exponential_b, 12, delta=0.4)

    def test_deterministic_event_loop_handles_icu_overflow_and_departures(self):
        sim = DeterministicHospitalSimulation(
            BedAllocation(total_beds=2, beds_a=1, beds_b=1),
            SimulationConfig(horizon_days=20),
            arrivals={
                "A": [],
                "B": [1, 2, 12],
                "C": [],
            },
            los={
                "A": 10,
                "B": 10,
                "C": 10,
            },
        )

        result = sim.simulate_one_year()

        self.assertEqual(result.arrivals["B"], 3)
        self.assertEqual(result.full_on_arrival["B"], 1)
        self.assertEqual(result.overflow_b_to_a, 1)
        self.assertEqual(result.relocated["B"], 0)
        self.assertEqual(result.total_relocated, 0)
        self.assertAlmostEqual(result.utilization["A"], 0.5)
        self.assertAlmostEqual(result.utilization["B"], 0.9)
        self.assertEqual(result.utilization["C"], 0)

    def test_zero_beds_relocates_every_arrival(self):
        sim = HospitalSimulation(
            BedAllocation(total_beds=0, beds_a=0, beds_b=0),
            SimulationConfig(seed=2),
        )

        result = sim.simulate_one_year()

        self.assertEqual(result.total_relocated, sum(result.arrivals.values()))
        self.assertEqual(result.utilization, {"A": 0, "B": 0, "C": 0})

    def test_large_capacity_has_no_relocations(self):
        sim = HospitalSimulation(
            BedAllocation(total_beds=30000, beds_a=10000, beds_b=10000),
            SimulationConfig(seed=3),
        )

        result = sim.simulate_one_year()

        self.assertEqual(result.total_relocated, 0)
        self.assertEqual(result.relocated, {"A": 0, "B": 0, "C": 0})

    def test_one_year_result_invariants(self):
        sim = HospitalSimulation(
            BedAllocation(total_beds=75, beds_a=25, beds_b=10),
            SimulationConfig(seed=4),
        )

        result = sim.simulate_one_year()

        self.assertEqual(result.total_relocated, sum(result.relocated.values()))
        for ward in ["A", "B", "C"]:
            self.assertGreaterEqual(result.arrivals[ward], 0)
            self.assertGreaterEqual(result.relocated[ward], 0)
            self.assertGreaterEqual(result.full_on_arrival[ward], result.relocated[ward])
            self.assertGreaterEqual(result.utilization[ward], 0)
            self.assertLessEqual(result.utilization[ward], 1)

    def test_run_replications_returns_independent_results(self):
        sim = HospitalSimulation(
            BedAllocation(total_beds=75, beds_a=25, beds_b=10),
            SimulationConfig(seed=5),
        )

        results = sim.run_replications(3)

        self.assertEqual(len(results), 3)
        self.assertTrue(all(result.arrivals["C"] > 0 for result in results))

    def test_same_seed_gives_same_single_simulation_result(self):
        allocation = BedAllocation(total_beds=75, beds_a=25, beds_b=10)
        config = SimulationConfig(seed=6)

        first = HospitalSimulation(allocation, config).simulate_one_year()
        second = HospitalSimulation(allocation, config).simulate_one_year()

        self.assertEqual(first.arrivals, second.arrivals)
        self.assertEqual(first.relocated, second.relocated)
        self.assertEqual(first.full_on_arrival, second.full_on_arrival)
        self.assertEqual(first.total_relocated, second.total_relocated)
        self.assertEqual(first.overflow_b_to_a, second.overflow_b_to_a)

    def test_same_simulation_object_can_be_reused(self):
        sim = HospitalSimulation(
            BedAllocation(total_beds=75, beds_a=25, beds_b=10),
            SimulationConfig(seed=7),
        )

        first = sim.simulate_one_year()
        second = sim.simulate_one_year()

        self.assertGreater(sum(first.arrivals.values()), 0)
        self.assertGreater(sum(second.arrivals.values()), 0)

    def test_run_replications_rejects_nonpositive_n(self):
        sim = HospitalSimulation(
            BedAllocation(total_beds=75, beds_a=25, beds_b=10),
            SimulationConfig(seed=8),
        )

        with self.assertRaises(ValueError):
            sim.run_replications(0)


if __name__ == "__main__":
    unittest.main()
