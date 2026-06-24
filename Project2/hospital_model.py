
"""
The new wards admit patients requiring both regular
(Ward A) and intensive care (Ward B), respectively.

If an intensive care patient arrives, and all the
beds in Ward B are occupied, the patient is admitted in Ward A.
If a regular patient arrives when Ward A is completely
occupied, the patient is relocated to a different hospital.

Patient types:
    regular,
    intensive,
    inpatient

wards:
    Ward A: regular care,
    Ward B: intensive care,
    Ward C: inpatient care


patient path:
    Intensive patient: Ward B if available else Ward A
    Regular patient: Ward A if available else different hospital
    Inpatient patient: Ward C if available else different hospital
"""

import numpy as np

class BedAllocation:
    """Stores the distribution of beds in Wards A, B and C"""
    def __init__(self,total_beds,beds_a,beds_b):
        if total_beds < 0 or beds_a < 0 or beds_b < 0:
            raise ValueError("Bed counts must be nonnegative")

        if beds_a + beds_b > total_beds:
            raise ValueError("beds_a + beds_b cannot exceed total_beds")
        self.beds_a = beds_a
        self.beds_b = beds_b
        self.beds_c = total_beds - self.beds_a - self.beds_b
        self.total_beds = total_beds


class SimulationConfig:
    def __init__(self,horizon_days = 365, 
                 los_distribution = "lognormal", 
                 seed = 2443, 
                 track_timeseries = False):
        if los_distribution not in ["lognormal", "exponential"]:
            raise ValueError("los_distribution must be lognormal or exponential")
        
        if horizon_days <= 0:
            raise ValueError("horizon_days must be positive")
        
        self.horizon_days = horizon_days
        self.los_distribution = los_distribution
        self.seed = seed
        self.track_timeseries = track_timeseries


class SimulationResult:
    def __init__(self):
        self.arrivals = {"A": 0,
                        "B": 0,
                        "C": 0}

        self.relocated = {"A": 0,
                        "B": 0,
                        "C": 0}
        self.total_relocated = 0

        self.overflow_b_to_a = 0

        self.full_on_arrival = {"A": 0,
                                "B": 0,
                                "C": 0}

        self.utilization = {"A": 0,
                            "B": 0,
                            "C": 0}
        
    def compute_utilization(self, state, days):
        for ward in state.capacity.keys():
            capacity = state.capacity[ward]
            if capacity == 0:
                self.utilization[ward] = 0
                continue

            self.utilization[ward] = state.area[ward] / (capacity * days)

        

class HospitalState:
    def __init__(self,bed_allocation):
        self.current_time = 0
        self.occupancy = {"A": 0,
                          "B": 0,
                          "C": 0}
        self.area = {"A": 0,
                    "B": 0,
                    "C": 0}
        self.capacity = {
            "A": bed_allocation.beds_a,
            "B": bed_allocation.beds_b,
            "C": bed_allocation.beds_c,
        }

    def advance_time(self, next_time):
        if next_time < self.current_time:
            raise ValueError("next_time cannot be before current_time")
        elapsed = next_time - self.current_time
        for key in self.area.keys():
            self.area[key] += self.occupancy[key] * elapsed
        
        self.current_time = next_time

    def admit_to_ward(self,ward):
        if self.occupancy[ward] < self.capacity[ward]:
            self.occupancy[ward] += 1
            return True
        return False
    
    def release_from_ward(self,ward):
        if self.occupancy[ward] > 0:
            self.occupancy[ward] -= 1


class HospitalSimulation:
    def __init__(self, bed_allocation, config):
        self.bed_allocation = bed_allocation
        self.config = config
        self.rng = np.random.default_rng(config.seed)
        self.state = HospitalState(bed_allocation)
        self.events = []
        self.arrival_count = {"A": 0,
                              "B": 0,
                              "C": 0}
        self.reloc_count = {"A": 0,
                              "B": 0,
                              "C": 0}
        self.reject_count = {"A": 0,
                              "B": 0,
                              "C": 0}

    def lambda_A(self,t):
        return -(1/3650)*t**2 + (1/10)*t
    
    def lambda_B(self,t):
        return 1/5 * self.lambda_A(t)
    
    def lambda_C(self,t):
        return 6
    
    def sample_los(self,patient_type):
        if self.config.los_distribution == "lognormal":
            mu = {"A": np.log(4 * np.sqrt(2)),
                "B": np.log(6 * np.sqrt(2)),
                "C": np.log(5 * np.sqrt(2))}
            sigma = np.sqrt(np.log(2))
            
            return self.rng.lognormal(mu[patient_type],sigma)
        
        elif self.config.los_distribution == "exponential":
            mu = {"A": 8,
                "B": 12,
                "C": 10}
            return self.rng.exponential(mu[patient_type])

    def generate_arrivals(self):
        arrivals = {"A": [],
                    "B": [],
                    "C": []}
        lam = {"A": self.lambda_A,
               "B": self.lambda_B,
               "C": self.lambda_C}
        for p_type in ["A","B","C"]:
            arr = arrivals[p_type]
            t = 0
            max_lam = lam[p_type](365/2)
            while t < self.config.horizon_days:

                t += self.rng.exponential(1/max_lam)
                if t > self.config.horizon_days:
                    break
                
                lam_t = lam[p_type](t)
                accept_prob = lam_t/max_lam

                if self.rng.uniform(0,1) <= accept_prob:
                    arr.append(t)

        return arrivals
    
    def schedule_next_arrival(self, t, patient):
        self.schedule_event("arrival", t, patient)

    def schedule_departure(self, patient, ward):
        departure_time = self.state.current_time + self.sample_los(patient)
        self.schedule_event("departure", departure_time, ward)

    def schedule_event(self, event, time, patient):
        self.events.append((time,event,patient))
        priority = {"departure": 0, "arrival": 1}
        self.events = sorted(self.events, key=lambda x: (x[0], priority[x[1]]))

    def simulate_one_year(self):
        self.state = HospitalState(self.bed_allocation)
        self.events = []
        res = SimulationResult()
        
        arrivals = self.generate_arrivals()

        for p_type, times in arrivals.items():
            for time in times:
                self.schedule_event("arrival",time,p_type)

        while self.events:
            
            t,event,patient = self.events.pop(0)
            if t > self.config.horizon_days:
                break
            self.state.advance_time(t)

            if event == "arrival":
                res.arrivals[patient] += 1
                if self.state.admit_to_ward(patient):
                    self.schedule_departure(patient,patient)

                else:
                    res.full_on_arrival[patient] += 1
                    if patient == "B":
                        if self.state.admit_to_ward("A"):
                            res.overflow_b_to_a += 1
                            self.schedule_departure(patient,"A")
                        else:
                            res.relocated[patient] += 1
                    else:
                        res.relocated[patient] += 1

            if event == "departure":
                self.state.release_from_ward(patient)

        self.state.advance_time(self.config.horizon_days)
        res.compute_utilization(self.state, self.config.horizon_days)
        res.total_relocated = sum(res.relocated.values())


        return res

    def run_replications(self, n):
        if n <= 0:
            raise ValueError("n must be positive")

        results = []

        for i in range(n):
            config = SimulationConfig(
                horizon_days=self.config.horizon_days,
                los_distribution=self.config.los_distribution,
                seed=self.config.seed + i,
                track_timeseries=self.config.track_timeseries,
            )

            sim = HospitalSimulation(self.bed_allocation, config)
            result = sim.simulate_one_year()
            results.append(result)

        return results
        
