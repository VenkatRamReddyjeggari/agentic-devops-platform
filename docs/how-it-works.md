# How the platform works

## Architecture

```mermaid
flowchart LR
    U([Engineer / @claude in PR]) --> CC

    subgraph KNOW[Know it]
      MD[CLAUDE.md<br/>conventions, commands,<br/>definition of done]
      SK[Skills<br/>k8s-manifest-review<br/>terraform-module<br/>incident-triage]
    end

    subgraph CC[Claude Code: agentic loop]
      direction LR
      G[Gather context] --> A[Take action] --> V[Verify results]
      V -. retry .-> G
    end

    subgraph DO[Do it]
      T[Built-in tools<br/>Read · Edit · Bash · Grep]
      SA[Subagents<br/>security-scanner<br/>iac-reviewer<br/>docs-writer]
      MCP[MCP<br/>GitHub server]
    end

    subgraph CONTROL[Control it]
      H[Hooks<br/>guard-destructive · protect-prod<br/>format-on-edit · session-context · audit-log]
      P[Permissions<br/>allow / ask / deny]
      CMD[Commands<br/>/deploy-check · /drift-check · /postmortem]
      PL[Plugin<br/>platform-ops]
    end

    MD --> CC
    SK --> CC
    CC <--> T
    CC --> SA
    CC <--> MCP
    MCP <--> GH[(GitHub<br/>PRs · Issues · Actions)]
    H -. gates every tool call .-> CC
    P -. gates every tool call .-> CC
    CMD --> CC
    PL -. packages all of the above .-> KNOW

    T --> INFRA
    subgraph INFRA[Platform]
      TF[Terraform<br/>VPC + EKS] --> EKS[(EKS cluster)]
      HELM[Helm chart<br/>orders-api] --> EKS
      EKS -- IRSA --> DDB[(DynamoDB<br/>orders table)]
      MON[Prometheus · Grafana<br/>SLO alerts] -- scrapes /metrics --> EKS
      CI[GitHub Actions<br/>tests · fmt · kubeconform · trivy]
    end
```

### How each building block is used here

| Building block | File(s) | What it does in this repo |
|---|---|---|
| **Context** | [`CLAUDE.md`](../CLAUDE.md) | Repo map, build/test commands, coding standards, hard rules, definition of done |
| **Skills** | [`.claude/skills/`](../.claude/skills) | `k8s-manifest-review` (with a runnable policy checker), `terraform-module`, `incident-triage` |
| **Subagents** | [`.claude/agents/`](../.claude/agents) | `security-scanner` (read-only; Trivy, plus Checkov when installed locally; CI runs Trivy only), `iac-reviewer` (blast radius + cost), `docs-writer` (cheap model) |
| **Tools + Permissions** | [`.claude/settings.json`](../.claude/settings.json) | Plan/lint/read freely; ask before push or prod edits; deny apply/destroy/delete and secret reads |
| **MCP** | [`.mcp.json`](../.mcp.json) | GitHub MCP server for PRs, issues and Actions (token from `$GITHUB_PAT`, never committed) |
| **Hooks** | [`.claude/hooks/`](../.claude/hooks) | Block destructive infra commands, require approval for prod edits, auto-format, inject live git context, audit every turn |
| **Commands** | [`.claude/commands/`](../.claude/commands) | `/deploy-check <chart> <env>`, `/drift-check <env>`, `/postmortem <incident>` |
| **Plugin** | [`plugin/`](../plugin) + [`.claude-plugin/marketplace.json`](../.claude-plugin/marketplace.json) | The whole setup packaged so any team can install it in one command |
| **CI agent** | [`.github/workflows/claude.yml`](../.github/workflows/claude.yml) | `@claude` in a PR runs the same agent, with the same guardrails, in GitHub Actions |

---

## Guardrails: defense in depth

An agent with shell access to infrastructure needs layered controls. This repo uses three, from soft to hard:

| Layer | Mechanism | Strength | Example |
|---|---|---|---|
| 1. Instructions | `CLAUDE.md`, skills | Advisory (model judgment) | "Never run terraform apply" |
| 2. Permissions | `settings.json` allow/ask/deny | Enforced by the harness | `deny: Bash(terraform apply:*)` |
| 3. Hooks | `PreToolUse` scripts | Enforced, even with `--dangerously-skip-permissions` | `guard-destructive.sh` exits 2 and tells the agent why |

Hooks are tested like any other code ([`tests/test_hooks.sh`](../tests/test_hooks.sh)):

```
guard-destructive.sh
  PASS  blocks terraform apply
  PASS  blocks kubectl -n x delete
  PASS  blocks chained apply
  PASS  allows terraform plan
  ...
protect-prod.sh
  PASS  asks for prod tf edit
  PASS  denies .env edit
86 passed, 0 failed
```

Both PreToolUse hooks **fail closed**: if `jq` is missing or the script errors, the tool call is blocked (exit 2) rather than allowed. `protect-prod.sh` also inspects Bash commands, so `sed -i`, `cp` or `>` into `terraform/envs/prod/` or `values-prod.yaml` needs the same human approval as an Edit, and commands that touch `.env`, `*.pem`, `*.key` or `*secret*.tfvars` are denied.

**Limits.** The hooks match patterns; they are not a shell parser. Indirection such as `v=apply; terraform $v` can still get past them, so the last line of defense is credentials: the identity the agent runs as should not have rights to apply Terraform or delete cluster resources.

The Kubernetes policy checker used by the skill also runs in CI, so the agent and the pipeline enforce **the same standard**:

```
CRITICAL | Deployment/bad:web | runAsNonRoot not set
HIGH     | Deployment/bad:web | image not pinned (nginx:latest)
CRITICAL | Deployment/bad:web | privileged container
1 documents checked, 6 HIGH/CRITICAL findings
```

## Repository layout

```
.
├── CLAUDE.md                     # agent's project memory
├── .claude/
│   ├── settings.json             # permissions + hook wiring
│   ├── hooks/                    # guardrail + automation scripts
│   ├── skills/                   # on-demand expertise (+ bundled scripts)
│   ├── agents/                   # specialist subagents
│   └── commands/                 # /deploy-check, /drift-check, /postmortem
├── .mcp.json                     # GitHub MCP server
├── plugin/                       # generated plugin package (scripts/build-plugin.sh)
├── .claude-plugin/marketplace.json
├── app/                          # orders-api (Flask) + Dockerfile + tests
├── charts/orders-api/            # Helm chart, dev + prod values
├── terraform/
│   ├── bootstrap/                # once per account: state, ECR, GitHub OIDC role
│   ├── modules/{vpc,eks}/        # wrappers over terraform-aws-modules
│   ├── modules/orders-table/     # DynamoDB table + IRSA role for orders-api
│   └── envs/{dev,prod}/          # env roots, S3 backend, default_tags
├── .github/workflows/            # ci.yml, release.yml, claude.yml
├── tests/test_hooks.sh
└── docs/
```

## Design decisions

- **Hooks over instructions for safety.** Anything that must never happen is enforced in code. Instructions explain *why*; hooks guarantee *that*.
- **Read-only subagents.** Reviewers get `Read, Grep, Glob, Bash` but no `Edit`, so a review can't silently change code. Their context stays isolated, and only the verdict returns to the main session.
- **One policy, two enforcers.** `check-manifests.sh` runs in the skill *and* in CI, so humans and the agent are held to the same bar.
- **Plugin generated, not hand-maintained.** `.claude/` is the source of truth; `scripts/build-plugin.sh` produces `plugin/` and CI fails if it drifts.
- **Secrets never in the repo.** MCP token via env var; hooks deny edits to `.env`, `*.pem`; permissions deny reading them.

- **orders-api stores orders in DynamoDB.** On-demand billing (~$0 idle), point-in-time recovery and deletion protection on. Pods reach it through IRSA (no keys, no passwords), and the role may only `GetItem`/`PutItem`/`Scan` that one table. Pods are stateless, so replicas and gunicorn workers scale freely. Order IDs are UUIDs. `GET /orders` scans the whole table, which is fine at demo scale; add pagination and a GSI on `created_at` before real volume. Locally, tests run against a mocked DynamoDB (moto); point `AWS_ENDPOINT_URL` at DynamoDB Local to run the app by hand.
- **orders-api is observable.** `/metrics` (request rate, errors, latency, orders created), JSON logs with a request id, and in dev a Prometheus + Grafana stack with a 99.5 % availability SLO and burn-rate alerts. See [operations](operations.md#monitoring-dev).
- **Prod has its own table** (`platform-prod-orders`), set in `values-prod.yaml`. Prod has no GitOps wiring yet and its API is private; deploy it from inside the VPC with `-f charts/orders-api/values-prod.yaml` and the role ARN from `terraform/envs/prod` output `orders_api_role_arn` (the table name is already in the values file). Apply the prod Terraform before deploying the app, or the pods stay not-ready.
