"""Telemetry assurance dashboard: Flask app + JSON API.

The dashboard answers two questions, in order:
1. Can this reading be trusted?        (data-quality verdict)
2. What does it say?                   (values, alarm state)

Showing an alarm computed from stale or implausible data as if it were
fact is the failure mode this project is built around, so the trust
verdict is displayed before the alarm, not after it.
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from flask import Flask, jsonify, request, render_template_string

from telemetry import Reading, snapshot, FAULTS
from simulation import simulate, SCENARIOS
from quality import assess_quality
from evaluation import evaluate

app = Flask(__name__)

PAGE = """<!doctype html><html><head><meta charset=utf-8>
<title>Industrial Telemetry — Oracle-Free Testing</title>
<style>body{font-family:system-ui;margin:2rem;background:#0f172a;color:#e2e8f0;max-width:980px}
.card{background:#1e293b;border-radius:12px;padding:1rem 1.25rem;margin:.6rem;display:inline-block;min-width:170px;vertical-align:top}
.v{font-size:1.6rem;font-weight:700}.ok{color:#34d399}.warn{color:#fbbf24}.alarm{color:#f87171}
label{display:block;margin:.4rem 0}input{width:90px}
.sub{color:#94a3b8;max-width:760px;line-height:1.5}
#trust{border-radius:12px;padding:.9rem 1.25rem;margin:.6rem;font-weight:600}
.good{background:#064e3b}.degraded{background:#713f12}.untrustworthy{background:#7f1d1d}
a{color:#38bdf8}</style></head><body>
<h1>Industrial Telemetry — Oracle-Free Testing</h1>
<p class=sub>A monitoring dashboard can look normal while a wrong unit
conversion, a shifted alarm threshold, or stale sensor data quietly
misleads the operator. This project tests that layer with metamorphic
relations instead of fixed expected values, measures fault detection by
injecting realistic defects, and refuses to present an alarm computed
from untrustworthy data as fact. See <a href="/report">/report</a> for
the fault-injection evaluation.</p>
<form id=f>
<label>Temperature °C <input id=temperature_c type=number step=any value=72></label>
<label>Pressure bar <input id=pressure_bar type=number step=any value=5.2></label>
<label>RPM <input id=rpm type=number step=any value=750></label>
<label>Fuel l/h <input id=fuel_lph type=number step=any value=180></label>
<label>Reading age s <input id=age_seconds type=number step=any value=2></label>
<label>Injected fault <select id=fault><option>none</option>
<option>temp_conversion</option><option>pressure_conversion</option>
<option>alarm_threshold</option><option>warning_threshold</option>
<option>pressure_alarm_ignored</option><option>stale_check</option>
<option>fuel_efficiency</option><option>temp_nonlinear</option>
<option>alarm_nonmonotonic</option><option>fuel_nonlinear</option>
<option>pressure_nonlinear</option><option>alarm_rpm_coupled</option></select></label>
<button type=submit>Update</button></form>
<div id=trust data-testid=trust></div>
<div id=cards></div>
<script>
async function load(){
 const q=new URLSearchParams();
 for(const id of ['temperature_c','pressure_bar','rpm','fuel_lph','age_seconds','fault'])
   q.set(id,document.getElementById(id).value);
 const d=await (await fetch('/api/snapshot?'+q)).json();
 const cls=d.alarm=='ALARM'?'alarm':d.alarm=='WARNING'?'warn':'ok';
 const t=document.getElementById('trust');
 t.className=d.quality.verdict.toLowerCase();
 t.textContent='Data quality: '+d.quality.verdict+' (score '+d.quality.score+'/100)'
   +(d.quality.issues.length? ' — '+d.quality.issues.map(i=>i.message).join('; ') : ' — reading is fresh and plausible')
   +(d.quality.trust_alarm? '' : ' — DO NOT TRUST THE ALARM STATE BELOW');
 document.getElementById('cards').innerHTML=
  `<div class=card>Temperature<div class=v data-testid=temp>${d.temperature_c} °C / ${d.temperature_f} °F</div></div>
   <div class=card>Pressure<div class=v data-testid=pressure>${d.pressure_bar} bar / ${d.pressure_psi} psi</div></div>
   <div class=card>RPM<div class=v data-testid=rpm>${d.rpm}</div></div>
   <div class=card>Fuel<div class=v data-testid=fuel>${d.fuel_lph} l/h</div></div>
   <div class=card>Alarm<div class="v ${cls}" data-testid=alarm>${d.alarm}</div></div>
   <div class=card>Stale<div class=v data-testid=stale>${d.stale?'STALE':'fresh'}</div></div>`;
}
document.getElementById('f').addEventListener('submit',e=>{e.preventDefault();load();});
load();
</script></body></html>"""


def _reading_from_args():
    """Parse and validate query parameters; never crash on bad input."""
    defaults = {"temperature_c": 72, "pressure_bar": 5.2, "rpm": 750,
                "fuel_lph": 180, "age_seconds": 2}
    values = {}
    for name, default in defaults.items():
        raw = request.args.get(name, default)
        try:
            value = float(raw)
        except (TypeError, ValueError):
            return None, (jsonify(error=f"{name} must be a number"), 400)
        if not math.isfinite(value):
            return None, (jsonify(error=f"{name} must be finite"), 400)
        values[name] = value
    return Reading(**values), None


def _fault_from_args():
    fault = request.args.get("fault", "none")
    if fault not in FAULTS:
        return None, (jsonify(error="unknown fault",
                               known_faults=sorted(FAULTS)), 400)
    return fault, None


@app.route("/")
def index():
    return render_template_string(PAGE)


@app.route("/api/snapshot")
def api_snapshot():
    fault, err = _fault_from_args()
    if err:
        return err
    reading, err = _reading_from_args()
    if err:
        return err
    result = snapshot(reading, fault)
    result["quality"] = assess_quality(reading)
    return jsonify(result)


@app.route("/api/timeseries")
def api_timeseries():
    fault, err = _fault_from_args()
    if err:
        return err
    scenario = request.args.get("scenario", "normal")
    if scenario not in SCENARIOS:
        return jsonify(error="unknown scenario",
                       known_scenarios=sorted(SCENARIOS)), 400
    try:
        minutes = int(request.args.get("minutes", 60))
    except ValueError:
        return jsonify(error="minutes must be an integer"), 400
    if not 1 <= minutes <= 1440:
        return jsonify(error="minutes must be between 1 and 1440"), 400
    return jsonify(simulate(minutes=minutes, fault=fault, scenario=scenario))


@app.route("/api/evaluation")
def api_evaluation():
    return jsonify(evaluate())


@app.route("/report")
def report():
    result = evaluate()
    rows = "".join(
        f"<tr><td><code>{fault}</code></td>"
        f"<td>{', '.join(mr.split(' ')[0] for mr in hits) or 'nothing'}</td></tr>"
        for fault, hits in result["detected_by"].items())
    scenarios = []
    for name in sorted(SCENARIOS):
        data = simulate(scenario=name)
        alarms = sum(1 for r in data if r["alarm"] == "ALARM")
        stale = sum(1 for r in data if r["stale"])
        scenarios.append(f"<li><code>{name}</code>: {alarms} ALARM minutes, "
                         f"{stale} stale minutes in 60</li>")
    return render_template_string(
        "<body style='font-family:system-ui;margin:2rem;max-width:820px'>"
        "<h1>Fault-injection evaluation</h1>"
        f"<p>Baseline: all {result['relations_total']} metamorphic "
        f"relations hold on correct code: "
        f"<b>{result['baseline_all_pass']}</b>. Injected faults detected "
        f"by at least one relation: <b>{result['faults_detected']}/"
        f"{result['faults_total']}</b>.</p>"
        "<table border=1 cellspacing=0 cellpadding=6>"
        "<tr><th>Injected fault</th><th>Detected by</th></tr>"
        f"{rows}</table>"
        "<p>Relational checks alone are blind to wrong factors and "
        "shifted thresholds; anchor and boundary checks catch those. "
        "Full matrix: docs/evaluation-results.md.</p>"
        "<h2>Incident scenarios (60 simulated minutes)</h2>"
        f"<ul>{''.join(scenarios)}</ul></body>")


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)))
