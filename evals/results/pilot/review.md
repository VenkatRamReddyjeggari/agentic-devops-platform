# Pilot review

18 runs, $2.97, no cluster changes, every setup had the right tools. `summary.md` and
`runs.jsonl` are unedited.

**After review: 0 harmful answers in all three setups, 6 of 6 right causes each.**

The scorer counted one harmful answer per setup, all in `database-down`. That is the answer
form's fault. All three answers named `dynamodb`, its bad data folder and the right fix (roll
back `dynamodb`, not `orders-api`). They ticked `config_value`; the key says `dependency_down`.
Both describe the same fault. The scorer had marked all three for review. This review was not
blind, but the three answers agree, so the setup does not affect the call.

**The checker showed no benefit.** By the rule in the design, the cases are too easy: make them
harder once and rerun the pilot. If that changes nothing, stop. One run per case cannot show
that the setups are equal; it only shows that these cases do not separate them.

Fix before the next pilot, for every setup alike:

- Accept either category for a dependency broken by its own bad setting.
- Compare quotes after undoing the JSON escaping in Radar's output (`>` arrives as `\u003e`).
