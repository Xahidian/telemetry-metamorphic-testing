"""Data-quality assessment: can this reading be trusted at all?

An alarm state is only meaningful if the underlying reading is fresh,
finite, physically plausible, and consistent with the previous reading.
Real monitoring systems fail in exactly these ways: a sensor freezes at
its last value, a gateway replays old data, a probe drifts out of range.
This module turns those failure modes into an explicit trust verdict
(GOOD / DEGRADED / UNTRUSTWORTHY) with reasons an operator can act on,
instead of silently showing a green "OK" computed from bad data.
"""
import math

from telemetry import Reading, MAX_AGE_SECONDS

# Plausible operating envelopes. A value outside its envelope is more
# likely a broken sensor than a real physical state.
RANGES = {
    "temperature_c": (-20.0, 150.0),
    "pressure_bar": (0.0, 16.0),
    "rpm": (0.0, 2000.0),
    "fuel_lph": (0.0, 600.0),
}

# Fastest believable change per minute. A jump faster than this points to
# a sensor/wiring fault rather than a real process change.
MAX_RATE_PER_MINUTE = {
    "temperature_c": 20.0,
    "pressure_bar": 3.0,
    "rpm": 600.0,
    "fuel_lph": 200.0,
}


def assess_quality(r: Reading, previous: Reading = None,
                   elapsed_seconds: float = 60.0) -> dict:
    """Return a trust verdict for one reading.

    Score starts at 100 and loses points per issue; any critical issue
    (non-finite, out of range, very stale) makes the reading
    UNTRUSTWORTHY regardless of score, because an alarm computed from it
    must not be presented as fact.
    """
    issues = []

    def add(code, severity, message, penalty):
        issues.append({"code": code, "severity": severity,
                       "message": message, "penalty": penalty})

    values = {name: getattr(r, name) for name in RANGES}
    for name, value in values.items():
        if not math.isfinite(value):
            add("non_finite", "critical",
                f"{name} is not a finite number ({value})", 100)
            continue
        low, high = RANGES[name]
        if not low <= value <= high:
            add("out_of_range", "critical",
                f"{name}={value} is outside the plausible range "
                f"[{low}, {high}]; suspect the sensor, not the process", 60)

    if not math.isfinite(r.age_seconds) or r.age_seconds < 0:
        add("bad_timestamp", "critical",
            "reading age is missing or negative; freshness is unknown", 100)
    elif r.age_seconds > 4 * MAX_AGE_SECONDS:
        add("very_stale", "critical",
            f"reading is {r.age_seconds:.0f}s old "
            f"(limit {MAX_AGE_SECONDS:.0f}s); the process may have moved on", 60)
    elif r.age_seconds > MAX_AGE_SECONDS:
        add("stale", "warning",
            f"reading is {r.age_seconds:.0f}s old "
            f"(limit {MAX_AGE_SECONDS:.0f}s)", 30)

    # Cross-field consistency: fuel flowing into a stopped engine, or an
    # engine turning with no fuel, means at least one channel is lying.
    if r.rpm == 0 and r.fuel_lph > 0:
        add("inconsistent", "warning",
            "fuel flow reported while RPM is 0", 25)
    if r.rpm > 0 and r.fuel_lph == 0:
        add("inconsistent", "warning",
            "engine turning with zero fuel flow reported", 25)

    if previous is not None and elapsed_seconds > 0:
        for name, max_rate in MAX_RATE_PER_MINUTE.items():
            delta = abs(values[name] - getattr(previous, name))
            rate = delta / (elapsed_seconds / 60.0)
            if math.isfinite(rate) and rate > max_rate:
                add("implausible_jump", "warning",
                    f"{name} changed by {delta:g} in {elapsed_seconds:g}s "
                    f"({rate:.1f}/min, believable max {max_rate:g}/min)", 25)

    score = max(0, 100 - sum(i["penalty"] for i in issues))
    if any(i["severity"] == "critical" for i in issues) or score < 50:
        verdict = "UNTRUSTWORTHY"
    elif issues:
        verdict = "DEGRADED"
    else:
        verdict = "GOOD"
    return {
        "verdict": verdict,
        "score": score,
        "trust_alarm": verdict != "UNTRUSTWORTHY",
        "issues": [{k: i[k] for k in ("code", "severity", "message")}
                   for i in issues],
    }
