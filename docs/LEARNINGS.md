# What I learned from this project

Writing these down while they are still fresh, mostly for myself.

## Green tests can still mean almost nothing

At first I had some example tests and a few relations, and everything
passed, and I felt good about it. Then I started injecting faults and
asking a simpler question: if I break this on purpose, does any test
notice? A few very plausible defects, like the wrong pressure factor
or the alarm threshold moved from 95 to 105, passed everything I had
written.

That changed how I think about it. Passing tests only tell me the code
agrees with what I expected. Fault injection tells me whether the tests
would catch me being wrong. Those are not the same thing, and the
second one is the one I actually need.

## Every type of relation has a blind spot

This was the main lesson, honestly.

Proportionality can't see a wrong factor. Bar times 14.0 is perfectly
proportional, it is just wrong. Monotonicity can't see a shifted
threshold, because alarming at 105 instead of 95 is still monotonic.
An anchor point can't see a nonlinear error that happens to be zero
exactly at the anchor. And an invariance check can't see anything if I
check it somewhere the output never changes anyway. That last one
happened to me: I checked that RPM doesn't affect the alarm, at a
temperature where the alarm was OK no matter what. The test passed and
proved nothing. Moving it to a WARNING temperature fixed it.

So the answer is not just "write more tests". It is to write different
kinds of tests whose blind spots don't overlap. The table in
`evaluation-results.md` is basically a map of those blind spots.

## "No alarm" is not the same as "no trustworthy data"

A frozen sensor gives you a calm green dashboard. Nothing looks wrong.
That is the dangerous case, not a missing value or an error page.

So I started treating the trust question as its own thing: is this
reading fresh, is it plausible, does it agree with the other values?
And I show that answer before the alarm. It changed the design more
than any of the calculations did.

## Normalising a value is a modelling choice

Raw fuel flow goes up when RPM goes up, even on a healthy engine. So
the raw number can't tell me if consumption is abnormal. Fuel per 1000
RPM can. Small thing, but it reminded me that choosing what to display
is already a decision, not just arithmetic.

It also showed up in the tests. The scaling relation and the anchor
check for fuel efficiency catch different faults. The wrong
normalisation passes one and fails the other.

## Deterministic tests are worth the small effort

Fixed seeds everywhere means a failure today is the same failure
tomorrow, and I can actually debug it. The scenarios help too.
Overheating and a drifting sensor are things I want to rehearse in
simulation, where they are cheap, not discover later.

## Questions I still have

- Can some of these relations be generated from the unit definitions
  instead of me writing them one by one? And if I generate a lot of
  them, how do I rank which ones are worth keeping?
- How would my hand-written faults compare with generated mutants?
  I want to run mutmut on this and see the mutation score, and also
  see which mutants survive. The surviving ones probably teach me
  more than the killed ones.
- Which of these relations survive real sensor data? Real data is
  noisy and sensors are miscalibrated, so exact equality probably
  breaks. I don't know yet where I would need tolerance bands, and
  how wide they can be before the relation stops catching anything.
