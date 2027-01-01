"""Tests for data-quality verdicts, incident scenarios, and the
fault-injection evaluation matrix.

The evaluation tests assert the *negative* results too: a relation that
is blind to a defect class must stay blind in the matrix, because that
blindness is the documented reason the suite mixes relation types.
"""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import pytest
from telemetry import Reading
from quality import assess_quality
from simulation import simulate
from evaluation import evaluate, CHECKS

GOOD = Reading(temperature_c=72.0, pressure_bar=5.2, rpm=750.0,
               fuel_lph=180.0, age_seconds=2.0)


def variant(**over):
    values = dict(temperature_c=72.0, pressure_bar=5.2, rpm=750.0,
                  fuel_lph=180.0, age_seconds=2.0)
    return Reading(**{**values, **over})


# --- Data quality -------------------------------------------------------
def test_fresh_plausible_reading_is_good():
    result = assess_quality(GOOD)
    assert result["verdict"] == "GOOD"
    assert result["score"] == 100
    assert result["trust_alarm"] is True


def test_stale_reading_is_degraded_then_untrustworthy():
    assert assess_quality(variant(age_seconds=60))["verdict"] == "DEGRADED"
    very_stale = assess_quality(variant(age_seconds=600))
    assert very_stale["verdict"] == "UNTRUSTWORTHY"
    assert very_stale["trust_alarm"] is False


def test_out_of_range_sensor_is_untrustworthy_not_an_alarm():
    # 400C is a broken probe, not a process state; the verdict must say
    # so instead of letting the dashboard present a confident ALARM.
    result = assess_quality(variant(temperature_c=400.0))
    assert result["verdict"] == "UNTRUSTWORTHY"
    assert any(i["code"] == "out_of_range" for i in result["issues"])


def test_non_finite_value_is_untrustworthy():
    result = assess_quality(variant(pressure_bar=math.nan))
    assert result["verdict"] == "UNTRUSTWORTHY"


def test_fuel_flow_with_stopped_engine_is_inconsistent():
    result = assess_quality(variant(rpm=0.0, fuel_lph=50.0))
    assert result["verdict"] == "DEGRADED"
    assert any(i["code"] == "inconsistent" for i in result["issues"])


def test_implausible_jump_between_readings_is_flagged():
    result = assess_quality(variant(temperature_c=110.0), previous=GOOD,
                            elapsed_seconds=60)
    assert any(i["code"] == "implausible_jump" for i in result["issues"])


def test_gradual_change_is_not_flagged_as_jump():
    result = assess_quality(variant(temperature_c=74.0), previous=GOOD,
                            elapsed_seconds=60)
    assert result["verdict"] == "GOOD"


# --- Incident scenarios -------------------------------------------------
def test_overheating_scenario_reaches_alarm():
    rows = simulate(scenario="overheating")
    assert rows[0]["alarm"] == "OK"
    assert any(r["alarm"] == "WARNING" for r in rows)
    assert rows[-1]["alarm"] == "ALARM"


def test_pressure_spike_scenario_reaches_alarm():
    rows = simulate(scenario="pressure_spike")
    assert rows[-1]["alarm"] == "ALARM"


def test_stale_sensor_scenario_freezes_and_ages():
    rows = simulate(scenario="stale_sensor")
    assert rows[-1]["stale"] is True
    assert rows[-1]["temperature_c"] == rows[20]["temperature_c"]
    assert rows[-1]["age_seconds"] > rows[20]["age_seconds"]


def test_sensor_drift_looks_plausible_but_walks_away():
    rows = simulate(scenario="sensor_drift", minutes=60)
    assert rows[-1]["temperature_c"] > rows[0]["temperature_c"] + 10


def test_unknown_scenario_rejected():
    with pytest.raises(ValueError):
        simulate(scenario="meltdown")


# --- Fault-injection evaluation -----------------------------------------
def test_all_relations_hold_on_correct_code():
    result = evaluate()
    assert result["baseline_all_pass"] is True
    assert result["relations_total"] == len(CHECKS) == 11


def test_every_injected_fault_is_detected_by_some_relation():
    result = evaluate()
    assert result["faults_detected"] == result["faults_total"] == 12


def test_proportionality_is_blind_to_wrong_pressure_factor():
    # The documented blind spot: MR3 must NOT detect pressure_conversion,
    # the anchor MR4 must. If this ever flips, the README is wrong.
    matrix = evaluate()["matrix"]
    mr3 = "MR3 pressure proportionality (relational)"
    mr4 = "MR4 pressure anchor (anchor)"
    assert matrix["pressure_conversion"][mr3] is False
    assert matrix["pressure_conversion"][mr4] is True


def test_monotonicity_is_blind_to_shifted_alarm_threshold():
    matrix = evaluate()["matrix"]
    mr5 = "MR5 alarm monotonic in temperature (relational)"
    mr6 = "MR6 alarm boundary (boundary)"
    assert matrix["alarm_threshold"][mr5] is False
    assert matrix["alarm_threshold"][mr6] is True


def test_no_single_relation_detects_every_fault():
    matrix = evaluate()["matrix"]
    for mr in CHECKS:
        assert not all(row[mr] for row in matrix.values()), mr
