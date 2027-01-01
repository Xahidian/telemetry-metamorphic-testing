"""Deterministic sensor simulation with named incident scenarios.

Synthetic data is a deliberate choice: it makes every test reproducible
(same seed, same readings) and lets us rehearse failure modes that are
rare or dangerous on real equipment. The scenarios model situations an
operator actually faces, not just a happy-path signal:

- ``normal``         steady operation inside limits
- ``overheating``    slow temperature drift through WARNING into ALARM
- ``pressure_spike`` pressure climbs past the alarm limit
- ``stale_sensor``   sensor freezes; readings keep arriving but age grows
- ``sensor_drift``   temperature probe drifts, so values look plausible
                     while slowly departing from reality
"""
import math
import random

from telemetry import Reading, snapshot

SCENARIOS = {"normal", "overheating", "pressure_spike",
             "stale_sensor", "sensor_drift"}


def simulate(minutes=60, seed=42, drift_c_per_hour=6.0, fault="none",
             scenario="normal"):
    """One reading per minute, deterministic for a given seed/scenario."""
    if scenario not in SCENARIOS:
        raise ValueError(f"unknown scenario: {scenario}")
    rng = random.Random(seed)
    out = []
    for m in range(minutes + 1):
        progress = m / max(minutes, 1)
        temp = 68 + drift_c_per_hour * (m / 60) + rng.uniform(-0.6, 0.6)
        pressure = 5.0 + 0.4 * math.sin(m / 9) + rng.uniform(-0.08, 0.08)
        rpm = 750 + 18 * math.sin(m / 7) + rng.uniform(-4, 4)
        age = 2.0
        if scenario == "overheating":
            temp = 72 + 38 * progress + rng.uniform(-0.6, 0.6)
        elif scenario == "pressure_spike":
            pressure = 5.0 + 4.5 * progress + rng.uniform(-0.08, 0.08)
        elif scenario == "stale_sensor":
            # Sensor freezes after minute 10: values stop changing and
            # the age of the underlying reading keeps growing.
            if m > 10:
                temp, pressure, rpm = 71.4, 5.1, 748.0
                age = 2.0 + (m - 10) * 60.0
        elif scenario == "sensor_drift":
            # Reported temperature drifts +0.25C/min away from a steady
            # process: every value looks plausible in isolation.
            temp = 72 + 0.25 * m + rng.uniform(-0.3, 0.3)
        fuel = 175 + (rpm - 750) * 0.25 + rng.uniform(-2, 2)
        r = Reading(round(temp, 2), round(pressure, 3), round(rpm, 1),
                    round(fuel, 1), age_seconds=age)
        s = snapshot(r, fault)
        s["minute"] = m
        s["scenario"] = scenario
        out.append(s)
    return out
