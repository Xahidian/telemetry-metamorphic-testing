# Industrial telemetry testing with metamorphic relations

My master's thesis was about metamorphic testing with Playwright, and I
wanted to try the same idea on something closer to industrial monitoring.
So I built a small telemetry dashboard (temperature, pressure, RPM, fuel)
and then spent most of the time on the testing side, because that is the
part I actually care about.

![Dashboard](docs/dashboard.png)

The thing that bothered me while building it: a dashboard like this can
look completely fine and still be wrong. If the pressure conversion uses
14.0 instead of 14.5038, nothing crashes. If the alarm threshold is 105
instead of 95, nothing crashes either. The operator just sees wrong
numbers and makes a decision based on them. Same with a frozen sensor.
The value stays nice and stable, so it looks healthy.

## What I built

- A small Flask dashboard and API. It shows the sensor values in metric
  and imperial units, alarm state (OK / WARNING / ALARM), fuel use
  normalised by RPM, and whether the reading is stale.
- A data quality check that runs before the alarm is shown. It looks at
  how old the reading is, whether the values are physically plausible,
  and whether they make sense together (for example fuel flow while RPM
  is 0). The result is GOOD, DEGRADED or UNTRUSTWORTHY, with the reason.
  I put this above the alarm cards on purpose. A green OK that comes
  from old data is worse than no OK at all.
- A simulator with a few scenarios: normal running, overheating,
  pressure spike, a sensor that freezes, and a sensor that slowly
  drifts. It uses a fixed seed, so I get the same readings every run
  and a failing test actually reproduces.

## Why metamorphic testing here

For a lot of this code I don't have a good expected value to test
against. Or rather, the expected value would just be me writing the
same formula again in the test, which proves very little.

So instead I wrote relations that should always hold, for example:

- a 10 °C step should always be an 18 °F step, wherever you start
- doubling pressure in bar should double it in psi
- as temperature goes up, the alarm should never get better
- doubling fuel at the same RPM should double the normalised consumption
- changing RPM or fuel should not change the alarm state

There are 11 of these (MR1 to MR11 in `app/evaluation.py`). Some are
relations like the ones above, some are anchor points (0 °C is 32 °F,
1 bar is 14.5038 psi), and some are boundary checks right at the alarm
limit. I also run them over 500 random inputs with a fixed seed, not
just a few examples I picked by hand.

## The part that surprised me

Writing the relations was the easy part. I wanted to know if they
actually catch anything, so I added fault injection: 12 small defects
I can switch on, like the wrong conversion factor, a shifted alarm
threshold, the stale check removed, alarm suppressed at high RPM, and
so on. Then I ran every relation against every fault. The full table
is in [docs/evaluation-results.md](docs/evaluation-results.md) and you
can regenerate it with `python app/evaluation.py`.

All 12 faults are caught by at least one relation, but honestly that
is not the interesting part. The interesting part is what is *not*
caught by what:

- The proportionality relation does not catch the wrong pressure
  factor. Of course it doesn't, 14.0 is still proportional. I needed
  the anchor check for that.
- The monotonicity relation does not catch the shifted alarm
  threshold. Alarming at 105 instead of 95 is still monotonic. That
  one needs a boundary check.
- My invariance check (RPM should not affect the alarm) proved nothing
  at first, because I checked it at a comfortable temperature where
  everything is OK anyway. It only started meaning something when I
  moved it to a WARNING temperature.

So no single type of relation is enough. That was probably the main
thing I learned from this project. The tests in
`tests/test_quality_evaluation.py` even assert these blind spots, so
if I change the code later and this README becomes wrong, a test fails.

## Running it

```
pip install -r requirements.txt
python app/main.py
```

Then open http://127.0.0.1:5000. There is also `/report` for the
fault injection results, and a small API:

- `/api/snapshot` values, alarm and data quality verdict
- `/api/timeseries?scenario=overheating` simulated readings
- `/api/evaluation` the detection matrix as JSON

Tests:

```
pytest tests/test_metamorphic.py tests/test_quality_evaluation.py -q
playwright install chromium
pytest tests/test_dashboard_e2e.py -q
```

The Playwright tests need the dashboard running. Right now it is 46
tests in total, 5 of them end to end.

## Things I know are not perfect

- The data is simulated. I have no real sensor data, so I can't say
  anything about real noise or calibration. The thresholds (95 °C
  alarm and so on) are just example values, not limits for any real
  machine. This is not a safety system.
- The 12 faults are ones I thought of myself. Catching all of them
  does not mean the relations catch faults nobody thought of. A better
  check would be mutation testing with generated mutants, which I
  want to try next.
- I used seeded random inputs instead of Hypothesis. It was enough
  here and one less dependency, but shrinking would help when a
  random case fails.

## Next things I want to try

- Run the same relations on telemetry coming in over MQTT instead of
  the simulator, and replay recorded data through them.
- Replace my hand-written faults with mutmut and look at the mutation
  score.
- See if some relations can be generated from the unit definitions
  instead of me writing them one by one.

## Notes

Some longer notes are in [docs/DESIGN.md](docs/DESIGN.md) and
[docs/LEARNINGS.md](docs/LEARNINGS.md).

Two references I kept coming back to while working on this:

- Chen, Cheung & Yiu (1998), Metamorphic Testing: A New Approach for
  Generating Next Test Cases, HKUST-CS98-01
- Segura et al. (2016), A Survey on Metamorphic Testing, IEEE TSE 42(9)
