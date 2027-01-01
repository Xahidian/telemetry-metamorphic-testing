"""Systematic evaluation: which metamorphic relation catches which defect?

Writing relations is easy; knowing whether they actually detect faults is
the engineering question. This module treats each metamorphic relation
(MR) as a check that sweeps a grid of inputs, then runs every check
against every injected fault. A fault is *detected* by an MR when the MR
passes on correct code but fails on the faulty code.

The result is a detection matrix. Its most useful output is the negative
space: relations that look convincing but are blind to a whole class of
defect (for example, a proportionality relation cannot detect a wrong
conversion factor, and a monotonicity relation cannot detect a shifted
alarm threshold). That is why the suite deliberately mixes relation
types: relational, anchor, boundary, and invariance checks.

Run ``python app/evaluation.py`` to regenerate
``docs/evaluation-results.md`` and ``docs/evaluation-results.json``.
"""
import json
import os

from telemetry import Reading, snapshot, c_to_f, bar_to_psi, PSI_PER_BAR

BASE = dict(temperature_c=72.0, pressure_bar=5.2, rpm=750.0,
            fuel_lph=180.0, age_seconds=2.0)
ORDER = {"OK": 0, "WARNING": 1, "ALARM": 2}


def _snap(fault, **over):
    return snapshot(Reading(**{**BASE, **over}), fault)


def _close(a, b, tol=1e-6):
    return abs(a - b) <= tol


# Each check returns True when the relation holds for the given fault.
# Sweeps, not single examples: a relation must hold across the input
# space, which is the whole point of metamorphic testing.
CHECKS = {
    "MR1 temp step scaling (relational)": lambda f: all(
        _close(c_to_f(c + 10, f) - c_to_f(c, f), 18.0)
        for c in range(-20, 141, 7)),
    "MR2 temp anchors (anchor)": lambda f: (
        _close(c_to_f(0, f), 32.0) and _close(c_to_f(100, f), 212.0)),
    "MR3 pressure proportionality (relational)": lambda f: all(
        _close(bar_to_psi(bar * 2, f), bar_to_psi(bar, f) * 2)
        for bar in [0.5, 1.0, 3.5, 5.2, 8.0]),
    "MR4 pressure anchor (anchor)": lambda f: _close(
        bar_to_psi(1.0, f), PSI_PER_BAR, tol=0.01),
    "MR5 alarm monotonic in temperature (relational)": lambda f: (
        lambda states: states == sorted(states))(
        [ORDER[_snap(f, temperature_c=t)["alarm"]]
         for t in range(40, 126, 3)]),
    "MR6 alarm boundary (boundary)": lambda f: (
        _snap(f, temperature_c=95.0)["alarm"] == "ALARM"
        and _snap(f, temperature_c=94.9)["alarm"] != "ALARM"
        and _snap(f, pressure_bar=8.0)["alarm"] == "ALARM"
        and _snap(f, pressure_bar=7.9)["alarm"] != "ALARM"),
    "MR7 warning boundary (boundary)": lambda f: (
        _snap(f, temperature_c=85.0)["alarm"] == "WARNING"
        and _snap(f, temperature_c=84.9)["alarm"] == "OK"),
    "MR8 stale boundary + monotonic (boundary)": lambda f: (
        _snap(f, age_seconds=30)["stale"] is False
        and _snap(f, age_seconds=31)["stale"] is True
        and (lambda flags: flags == sorted(flags))(
            [_snap(f, age_seconds=a)["stale"]
             for a in [0, 10, 29, 31, 60, 300]])),
    "MR9 fuel-efficiency scaling (relational)": lambda f: _close(
        _snap(f, fuel_lph=200)["fuel_efficiency"],
        _snap(f, fuel_lph=100)["fuel_efficiency"] * 2, tol=1e-3),
    "MR10 fuel-efficiency anchor (anchor)": lambda f: _close(
        _snap(f, fuel_lph=180, rpm=750)["fuel_efficiency"], 240.0, tol=0.01),
    # Invariance is checked at a WARNING temperature: at a comfortable
    # temperature every variant is OK and the check would prove nothing.
    "MR11 alarm invariance to rpm/fuel (invariance)": lambda f: (
        _snap(f, temperature_c=90, rpm=1500, fuel_lph=400)["alarm"]
        == _snap(f, temperature_c=90)["alarm"] == "WARNING"
        and _snap(f, temperature_c=90, rpm=100, fuel_lph=10)["alarm"]
        == "WARNING"),
}

FAULTS_UNDER_TEST = [
    "temp_conversion", "pressure_conversion", "alarm_threshold",
    "warning_threshold", "pressure_alarm_ignored", "stale_check",
    "fuel_efficiency", "temp_nonlinear", "alarm_nonmonotonic",
    "fuel_nonlinear", "pressure_nonlinear", "alarm_rpm_coupled",
]


def evaluate() -> dict:
    """Run every MR check against correct code and every injected fault."""
    baseline = {mr: check("none") for mr, check in CHECKS.items()}
    matrix = {}
    for fault in FAULTS_UNDER_TEST:
        matrix[fault] = {
            mr: bool(baseline[mr] and not check(fault))
            for mr, check in CHECKS.items()
        }
    detected = {fault: [mr for mr, hit in row.items() if hit]
                for fault, row in matrix.items()}
    return {
        "baseline_all_pass": all(baseline.values()),
        "baseline": baseline,
        "matrix": matrix,
        "detected_by": detected,
        "faults_detected": sum(1 for hits in detected.values() if hits),
        "faults_total": len(FAULTS_UNDER_TEST),
        "relations_total": len(CHECKS),
    }


def render_markdown(result: dict) -> str:
    mrs = list(CHECKS)
    short = [mr.split(" ")[0] for mr in mrs]
    lines = [
        "# Fault-injection evaluation results",
        "",
        "Generated by `python app/evaluation.py`. Do not edit by hand.",
        "",
        f"Baseline (correct code): all {len(mrs)} metamorphic relations "
        f"hold: **{result['baseline_all_pass']}**.",
        "",
        f"Injected faults detected by at least one relation: "
        f"**{result['faults_detected']}/{result['faults_total']}**.",
        "",
        "Cell = the relation detects the fault (passes on correct code, "
        "fails on faulty code).",
        "",
        "| Injected fault | " + " | ".join(short) + " | Detected by |",
        "|---|" + "---|" * len(short) + "---|",
    ]
    for fault, row in result["matrix"].items():
        cells = ["yes" if row[mr] else "-" for mr in mrs]
        by = ", ".join(mr.split(" ")[0]
                       for mr in result["detected_by"][fault]) or "nothing"
        lines.append(f"| `{fault}` | " + " | ".join(cells) + f" | {by} |")
    lines += ["", "## Relations", ""]
    lines += [f"- **{mr}**" for mr in mrs]
    lines += [
        "",
        "## Reading the matrix",
        "",
        "- Relational checks (MR1, MR3, MR5, MR9) are blind to defects "
        "that preserve the relation: a wrong pressure factor is still "
        "proportional, and a shifted alarm threshold is still monotonic.",
        "- Anchor checks (MR2, MR4, MR10) pin one known-correct value and "
        "catch exactly those factor/offset defects.",
        "- Boundary checks (MR6, MR7, MR8) catch threshold shifts that "
        "monotonicity cannot see.",
        "- No single relation detects every fault; the suite works "
        "because the relation *types* complement each other.",
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    result = evaluate()
    docs = os.path.join(os.path.dirname(__file__), "..", "docs")
    os.makedirs(docs, exist_ok=True)
    with open(os.path.join(docs, "evaluation-results.md"), "w") as fh:
        fh.write(render_markdown(result))
    with open(os.path.join(docs, "evaluation-results.json"), "w") as fh:
        json.dump(result, fh, indent=2)
    print(f"baseline all pass: {result['baseline_all_pass']}")
    print(f"faults detected: {result['faults_detected']}/"
          f"{result['faults_total']}")
    for fault, hits in result["detected_by"].items():
        print(f"  {fault}: {', '.join(h.split(' ')[0] for h in hits)}")
