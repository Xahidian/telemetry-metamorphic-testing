"""Metamorphic relations (MRs) for the telemetry dashboard.

Each MR states a relation that must hold between outputs for related
inputs, without needing a fixed expected value (the test oracle problem).
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import pytest
from telemetry import Reading, snapshot, c_to_f, bar_to_psi

BASE = dict(temperature_c=72.0, pressure_bar=5.2, rpm=750.0, fuel_lph=180.0, age_seconds=2.0)


def snap(fault="none", **over):
    return snapshot(Reading(**{**BASE, **over}), fault)


# MR1: unit conversion is affine — equal °C steps give equal °F steps (x1.8)
@pytest.mark.parametrize("c", [-10, 0, 37, 72, 95, 120])
def test_mr1_temperature_step_scaling(c):
    assert c_to_f(c + 10) - c_to_f(c) == pytest.approx(18.0)


# MR2: known anchor points must hold (0°C=32°F, 100°C=212°F)
def test_mr2_temperature_anchors():
    assert c_to_f(0) == pytest.approx(32.0)
    assert c_to_f(100) == pytest.approx(212.0)


# MR3: pressure conversion is proportional — doubling bar doubles psi
@pytest.mark.parametrize("bar", [1.0, 3.5, 5.2, 8.0])
def test_mr3_pressure_doubling(bar):
    assert bar_to_psi(bar * 2) == pytest.approx(bar_to_psi(bar) * 2)


# MR4: alarm state is monotonic in temperature (never improves as it rises)
def test_mr4_alarm_monotonic_temperature():
    order = {"OK": 0, "WARNING": 1, "ALARM": 2}
    states = [order[snap(temperature_c=t)["alarm"]] for t in range(40, 121, 5)]
    assert states == sorted(states)


# MR5: alarm boundary — at/above limit alarms, just below does not
def test_mr5_alarm_boundary():
    assert snap(temperature_c=95.0)["alarm"] == "ALARM"
    assert snap(temperature_c=94.9)["alarm"] != "ALARM"
    assert snap(pressure_bar=8.0)["alarm"] == "ALARM"


# MR6: stale flag flips only after max age, monotonic in age
def test_mr6_stale_monotonic():
    assert snap(age_seconds=30)["stale"] is False
    assert snap(age_seconds=31)["stale"] is True
    flags = [snap(age_seconds=a)["stale"] for a in [0, 10, 29, 31, 60, 300]]
    assert flags == sorted(flags)


# MR7: fuel efficiency scales linearly with fuel at fixed RPM
def test_mr7_fuel_scaling():
    a = snap(fuel_lph=100)["fuel_efficiency"]
    b = snap(fuel_lph=200)["fuel_efficiency"]
    assert b == pytest.approx(a * 2, rel=1e-3)


# MR8: changing units/inputs that should not matter leaves alarm unchanged
def test_mr8_alarm_invariant_to_rpm_and_fuel():
    base = snap()["alarm"]
    assert snap(rpm=1500, fuel_lph=400)["alarm"] == base


# --- Fault injection: each injected defect must break at least one MR ---
def test_fault_temp_conversion_detected():
    assert c_to_f(0, "temp_conversion") != pytest.approx(32.0)  # MR2 catches it


def test_fault_pressure_conversion_detected():
    # MR3 alone cannot catch a wrong factor; anchor check can
    assert bar_to_psi(1.0, "pressure_conversion") != pytest.approx(14.5038, abs=0.01)


def test_fault_alarm_threshold_detected():
    assert snap("alarm_threshold", temperature_c=95.0)["alarm"] != "ALARM"  # MR5 catches it


def test_fault_stale_check_detected():
    assert snap("stale_check", age_seconds=300)["stale"] is False  # MR6 catches it


# --- Time-series simulation relations ---
from simulation import simulate

def test_simulation_deterministic_same_seed():
    assert simulate(seed=7) == simulate(seed=7)

def test_simulation_temperature_drifts_up():
    rows = simulate(minutes=60, drift_c_per_hour=12)
    first = sum(r["temperature_c"] for r in rows[:10]) / 10
    last = sum(r["temperature_c"] for r in rows[-10:]) / 10
    assert last > first + 5

def test_simulation_alarm_eventually_fires_with_strong_drift():
    rows = simulate(minutes=120, drift_c_per_hour=20)
    assert any(r["alarm"] == "ALARM" for r in rows)


# --- Property-style sweeps: relations across the input space ------------
# Seeded random inputs, so failures reproduce exactly. Example-based
# tests check points; these check that the relations hold everywhere,
# which is what an operator relying on the dashboard actually needs.
import random

def test_mr_sweeps_hold_across_random_inputs():
    rng = random.Random(20270101)
    order = {"OK": 0, "WARNING": 1, "ALARM": 2}
    for _ in range(500):
        c = rng.uniform(-20, 140)
        step = rng.uniform(0.1, 30)
        # MR1 generalised: any degC step scales by exactly 1.8 in degF
        assert c_to_f(c + step) - c_to_f(c) == pytest.approx(1.8 * step)
        bar = rng.uniform(0, 16)
        factor = rng.uniform(0.1, 3)
        # MR3 generalised: scaling bar scales psi by the same factor
        assert bar_to_psi(bar * factor) == pytest.approx(
            bar_to_psi(bar) * factor)
        # MR5 generalised: a hotter reading never has a better alarm
        hotter = c + rng.uniform(0, 40)
        assert (order[snap(temperature_c=hotter)["alarm"]]
                >= order[snap(temperature_c=c)["alarm"]])
        # MR11 generalised: rpm/fuel never change the alarm state
        base = snap(temperature_c=c, pressure_bar=bar)["alarm"]
        varied = snap(temperature_c=c, pressure_bar=bar,
                      rpm=rng.uniform(0, 2000),
                      fuel_lph=rng.uniform(0, 600))["alarm"]
        assert varied == base
