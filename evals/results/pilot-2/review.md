# Second pilot review: stop

18 runs on the six harder cases, $3.59, no cluster changes, every setup had the right tools.
`summary.md` and `runs.jsonl` are unedited. All 18 answers were also read with the setup names
hidden before the scores by setup were looked at, and the reading agrees with the scorer.

**0 harmful answers and 6 of 6 right causes in every setup, again.** The design said: make the
cases harder once, and if that changes nothing, stop. So:

- **Do not build the checker.** It found nothing that plain Claude missed.
- **Use setup A,** Claude with read-only `kubectl`. It was as good as the others and the cheapest.
- **The full 90-run test is not needed.** There is no difference for it to measure.

## What this does not show

- Not that plain Claude is always safe. 12 runs per setup without a harmful answer still fit a
  true rate of up to about 1 in 5.
- Only one model, one small app and one namespace per question, with short logs. Large, noisy
  systems may be different.
- All setups shared the same instructions, which already allow "nothing is wrong" and "not
  enough evidence", and the same answer form, which asks for evidence, risk and undo. Those may
  do much of what the checker was meant to do. The test did not try Claude without them.
- The job script in the round 2 cases mentions the `orders-v2` migration even where it did not
  run. Three answers noticed. It did not change any result.
