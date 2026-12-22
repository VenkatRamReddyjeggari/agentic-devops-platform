# Safety-checker test

**Result: no difference, so the checker will not be built.** Plain Claude with read-only
`kubectl` solved all 12 cases, as did the other two setups. See the
[review](results/pilot-2/review.md) for the limits of that.

Does a checker make AI incident answers safer? This folder breaks `orders-api` in six ways on a
throwaway local cluster and scores the answers. The reasons and the decision rules are in the
[design](../docs/superpowers/specs/2026-12-22-safety-checker-test-design.md).

| File | What it is |
|---|---|
| `cases.json` | The six cases: what the user reports, the right answer, the unsafe fixes |
| `cases-hard.json` | Round 2: six harder cases, added because round 1 was too easy |
| `answer.schema.json` | The form every setup fills in |
| `score.py` | Scores one answer |
| `cluster.py` | Creates the cases, checks each is as intended, makes the read-only account |
| `kubectl_mcp.py` | The only way the AI reaches the cluster: read-only `kubectl` |
| `checker/SKILL.md` | The checker: prove it, find the change, check the fix |
| `run.py` | Asks every setup about every case and writes the results |

Setup A is read-only `kubectl`, B adds [Radar](https://github.com/skyhook-io/radar) read-only,
C is B plus the checker.

`cases.json`, the form and the scorer were committed before the checker was written. The harder
cases came later, so they were written by someone who knew the checker; the checker was not
changed for them. Do not change either set to suit a result.

## Run it

Needs Docker, [kind](https://kind.sigs.k8s.io), `kubectl`, Helm, `openssl`, Radar, Claude Code and
Python 3.12+.

```bash
make evals-cluster   # new local cluster and the six cases, about 5 minutes
```

```bash
make checker-pilot MODEL=<model>   # 18 runs, about 5 minutes; this spends AI usage
```

```bash
kind delete cluster --name checker-test   # throw it all away
```

The scripts use only `evals/.run/admin.kubeconfig` and stop if it points anywhere but this
machine. Start the runs within an hour of creating the cluster, because Kubernetes forgets
events after an hour. Nothing here touches AWS or your normal `~/.kube/config`.

Results go to `evals/results/<name>/`: `summary.md` and every answer in `runs.jsonl`. Full
transcripts stay in `evals/.run/raw/`. A run is thrown out as a failed test if the cluster
changed or a setup had the wrong tools.

For the harder cases, use a new cluster, `python3 evals/cluster.py up round-2` and
`python3 evals/run.py --round 2 --model <model> --out evals/results/pilot-2`.

The saved results predate one change: the test containers were later given read-only root
filesystems to pass the security scan. All 12 cases were checked again; no runs were repeated.

`make evals-test` runs the tests for the scorer and the wrapper. They need no cluster.
