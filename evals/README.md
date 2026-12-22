# Safety-checker test

Does a checker make AI incident answers safer? This folder breaks `orders-api` in six ways on a
throwaway local cluster and scores the answers. The reasons and the decision rules are in the
[design](../docs/superpowers/specs/2026-12-22-safety-checker-test-design.md).

| File | What it is |
|---|---|
| `cases.json` | The six cases: what the user reports, the right answer, the unsafe fixes |
| `answer.schema.json` | The form every setup fills in |
| `score.py` | Scores one answer |
| `cluster.py` | Creates the cases, checks each is as intended, makes the read-only account |
| `kubectl_mcp.py` | The only way the AI reaches the cluster: read-only `kubectl` |

`cases.json`, the form and the scorer were committed before the checker was written. Do not
change them to suit a result.

## Run it

Needs Docker, [kind](https://kind.sigs.k8s.io), `kubectl`, Helm, `openssl` and Python 3.12+.

```bash
make evals-cluster   # new local cluster and the six cases, about 5 minutes
```

```bash
kind delete cluster --name checker-test   # throw it all away
```

The scripts use only `evals/.run/admin.kubeconfig` and stop if it points anywhere but this
machine. Nothing here touches AWS or your normal `~/.kube/config`.

`make evals-test` runs the tests for the scorer and the wrapper. They need no cluster.
