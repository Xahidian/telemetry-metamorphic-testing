# Design notes

Some notes on why the code is split the way it is. Mostly so I remember
my own reasoning later, but also because a few of these choices were not
obvious to me at the start.

The dashboard itself is small on purpose. Four sensor values, two unit
conversions, an alarm state, a stale flag, one derived value. I did not
want a big system. I wanted to see if I can test the monitoring part
properly, and that is easier to think about when the logic fits in one
file I can actually read.

## How the code is split

`app/telemetry.py` has the calculations and nothing else. No web stuff,
no reading files, no clock. That matters because the metamorphic
relations need to run over a lot of inputs, and I don't want a browser
or a server in the way of that. The fault switches also live here, so
I can turn a defect on and see which relation notices.

`app/quality.py` answers a different question: can I trust this reading
at all? I kept it separate from the alarm logic because they really are
two different things. "The temperature is fine" and "this temperature
value is three minutes old" should not be mixed into one answer.

`app/simulation.py` makes the readings. Fixed seed, same readings every
time. I added scenarios (overheating, pressure spike, frozen sensor,
drifting sensor) because those are the situations I actually want to
test, and I can't wait for a real machine to overheat for me.

`app/evaluation.py` runs every relation against every injected fault
and writes the table in `evaluation-results.md`. I generate that file
instead of writing it by hand, because a hand-written results table is
exactly the kind of thing that quietly becomes wrong.

`app/main.py` is just the Flask part. It also checks the input properly,
so a bad value in the URL gives a 400 with a reason instead of a stack
trace. Small thing, but I got tired of seeing tracebacks.

## Decisions I made

Relations instead of example tests. An example test like "72 degrees
should be 161.6 Fahrenheit" mostly checks that I can write the same
formula twice. If I misunderstand the formula, both copies agree and
the test passes. A relation like "a 10 degree step is always an 18
degree step in Fahrenheit" checks the behaviour everywhere, not at one
point I picked.

Mixing relation types. This one I learned the hard way, it is in the
README. Relational checks miss wrong factors and shifted thresholds.
Anchor checks miss errors that happen to be zero at the anchor point.
Boundary checks only say something near the limit. So I need all of
them together, and I wrote tests that check the blind spots themselves,
so the docs can't silently become false.

Trust verdict before the alarm. On the dashboard the data quality line
is above the alarm cards, and the API returns `trust_alarm: false` when
the reading is untrustworthy. I did this because I know how I read
dashboards myself: I see the green OK first and stop reading. If the
caveat comes after, it might as well not be there.

Everything seeded. The simulator and the random test inputs both use
fixed seeds. A test that fails once and then passes when I run it again
teaches me to ignore failures, and I don't want that habit.

## Things I decided not to do

No machine learning anomaly detector. I thought about it, it would look
impressive, but I have no real labelled incident data to train or test
it with. It would just be decoration, and it would hide the simple
checks (is it fresh, is it plausible, does it make sense together) that
probably catch most real problems anyway.

No more sensors or a fancier dashboard. Every extra channel would make
the project look bigger and the actual question smaller. The question
is whether the testing works.

No Hypothesis, for now. Seeded random inputs were enough for these
relations and it is one less dependency for someone trying to run the
project. If a random case starts failing and I can't shrink it by hand,
that is when I will add it.
