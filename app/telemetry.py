"""Industrial telemetry calculations: conversions, alarms, derived values.

Pure functions so metamorphic relations can be tested without a browser.
Fault injection switches simulate realistic, *silent* defects: the kind
that still produce a plausible-looking dashboard while quietly misleading
an operator (wrong conversion factor, alarm that fires too late, stale
sensor data presented as fresh). The evaluation in ``evaluation.py``
measures which metamorphic relation catches which defect.
"""
from dataclasses import dataclass

FAULTS = {
    "none",
    "temp_conversion",       # missing +32 offset in degC -> degF
    "pressure_conversion",   # wrong bar -> psi factor (14.0 instead of 14.5038)
    "alarm_threshold",       # temperature alarm fires at 105C instead of 95C
    "warning_threshold",     # warning fires at 92C instead of 85C
    "pressure_alarm_ignored",  # pressure never raises an alarm
    "stale_check",           # stale data is never flagged
    "fuel_efficiency",       # wrong normalisation (per rpm, not per 1000 rpm)
    "temp_nonlinear",        # conversion gains a quadratic error term
    "alarm_nonmonotonic",    # alarm clears again above 105C (range bug)
    "fuel_nonlinear",        # efficiency uses sqrt(fuel) instead of fuel
    "pressure_nonlinear",    # pressure conversion gains a quadratic term
    "alarm_rpm_coupled",     # alarm wrongly suppressed at high RPM
}

# Alarm limits. Illustrative engine-room style values, not safety limits
# for any real equipment; see docs/DESIGN.md.
TEMP_WARNING_C = 85.0
TEMP_ALARM_C = 95.0
PRESSURE_WARNING_BAR = 7.0
PRESSURE_ALARM_BAR = 8.0
MAX_AGE_SECONDS = 30.0
PSI_PER_BAR = 14.5038


@dataclass
class Reading:
    temperature_c: float
    pressure_bar: float
    rpm: float
    fuel_lph: float
    age_seconds: float = 0.0


def c_to_f(c: float, fault: str = "none") -> float:
    if fault == "temp_conversion":
        return c * 9 / 5  # defect: missing +32 offset
    if fault == "temp_nonlinear":
        return c * 9 / 5 + 32 + (c / 50) ** 2  # defect: quadratic error
    return c * 9 / 5 + 32


def bar_to_psi(bar: float, fault: str = "none") -> float:
    if fault == "pressure_conversion":
        return bar * 14.0  # defect: wrong factor (correct 14.5038)
    if fault == "pressure_nonlinear":
        return bar * PSI_PER_BAR + bar ** 2 / 10  # defect: quadratic error
    return bar * PSI_PER_BAR


def alarm_state(r: Reading, fault: str = "none") -> str:
    temp_alarm = 105.0 if fault == "alarm_threshold" else TEMP_ALARM_C
    temp_warning = 92.0 if fault == "warning_threshold" else TEMP_WARNING_C
    pressure_alarm = (
        float("inf") if fault == "pressure_alarm_ignored" else PRESSURE_ALARM_BAR
    )
    if fault == "alarm_rpm_coupled" and r.rpm >= 1200.0:
        return "OK"  # defect: high RPM wrongly suppresses the alarm
    if fault == "alarm_nonmonotonic" and r.temperature_c >= 105.0:
        return "WARNING"  # defect: alarm clears at extreme temperature
    if r.temperature_c >= temp_alarm or r.pressure_bar >= pressure_alarm:
        return "ALARM"
    if r.temperature_c >= temp_warning or r.pressure_bar >= PRESSURE_WARNING_BAR:
        return "WARNING"
    return "OK"


def is_stale(r: Reading, fault: str = "none", max_age: float = MAX_AGE_SECONDS) -> bool:
    if fault == "stale_check":
        return False  # defect: stale data never flagged
    return r.age_seconds > max_age


def fuel_efficiency(r: Reading, fault: str = "none") -> float:
    """Fuel use normalised by engine speed (litres/h per 1000 rpm).

    Normalising matters: raw fuel flow rises with RPM even when the engine
    is healthy, so the raw number alone cannot tell an operator whether
    consumption is abnormal for the current load.
    """
    if r.rpm == 0:
        return 0.0
    if fault == "fuel_efficiency":
        return r.fuel_lph / r.rpm  # defect: 1000x too small, still linear
    if fault == "fuel_nonlinear":
        return (r.fuel_lph ** 0.5) / (r.rpm / 1000.0)  # defect: sqrt
    return r.fuel_lph / (r.rpm / 1000.0)


def snapshot(r: Reading, fault: str = "none") -> dict:
    return {
        "temperature_c": r.temperature_c,
        "temperature_f": round(c_to_f(r.temperature_c, fault), 2),
        "pressure_bar": r.pressure_bar,
        "pressure_psi": round(bar_to_psi(r.pressure_bar, fault), 2),
        "rpm": r.rpm,
        "fuel_lph": r.fuel_lph,
        "fuel_efficiency": round(fuel_efficiency(r, fault), 4),
        "alarm": alarm_state(r, fault),
        "stale": is_stale(r, fault),
        "age_seconds": r.age_seconds,
    }
