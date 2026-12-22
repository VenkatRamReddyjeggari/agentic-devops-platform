# Roadmap and gap analysis (December 2026)

Based on a read-only audit of the whole repo plus research into how the industry builds
agentic DevOps in late 2026. Phase 1 (live AWS test, 8/8 passed) is done; see
[live-test.md](live-test.md). Phase 2 (first real cluster) is done; see
[Phase 2 results](#phase-2-results-2026-12-21). Phase 3 (observability in dev) is done; see
[Phase 3 results](#phase-3-results-2026-12-22).

## Strengths

- Guardrails in depth: permissions plus fail-closed hooks (`guard-destructive`,
  `protect-prod`), 60 hook tests in CI, plugin kept in sync with `.claude/`.
- Least-privilege IAM: IRSA scoped to one table and one ServiceAccount (proven on real
  AWS), GitHub OIDC for CI, no static keys.
- Hardened pods: non-root, read-only root FS, dropped capabilities, seccomp, no token.
- Secure state and registry: KMS-encrypted versioned state, immutable scanned ECR tags.
- GitOps without cluster access from CI; `main` protected, image tag on `env/dev`.
- Real tests: moto unit tests, container smoke test, live AWS deny tests.
- Agent design matches the industry pattern: acts through PRs, writes need a human.

## Gaps, by priority

### High
| Gap | Evidence |
|---|---|
| Cluster version 1.31 is out of all support; node group defaults to AL2, not published for 1.33+ | `terraform/envs/dev/variables.tf`, `terraform/modules/eks/main.tf` |
| No budget alert | none in `terraform/` |
| ~~No observability~~ Done in Phase 3 Step A for dev: `/metrics`, JSON logs, metrics-server, kube-prometheus-stack, SLO + burn-rate alerts. Prod still lacks metrics-server | `app/app.py`, `terraform/envs/dev/monitoring.tf` |
| Release pushes an image that was never scanned; `provenance: false`; no SBOM or signing | `.github/workflows/release.yml` |
| No `terraform plan` on PRs (CLAUDE.md requires it), no tflint/checkov in CI | `.github/workflows/ci.yml` |
| ~~Agent allow-rule `kubectl get:*` also allows reading Secrets~~ Done: the guard hook blocks it, including `--raw` API paths | `.claude/hooks/guard-destructive.sh` |
| Agent has no live read-only ops tools (only GitHub MCP), so triage cannot see the cluster | `.mcp.json` |
| No EKS access entries beyond the creator; no read-only role for team or agent | `terraform/modules/eks/main.tf` |
| No core add-ons: metrics-server, Load Balancer Controller, Karpenter/Auto Mode | `terraform/modules/eks/main.tf` |

### Medium
- Agent evals: 12 broken-app cases in `evals/` (run by hand, not in CI); industry benchmarks: SREGym, ITBench.
- No agent that runs on alerts or a schedule (nightly drift-check, alert-to-triage).
- Audit log records only session end, not commands; not shipped centrally.
- `incident-triage` is read-only by instruction only (no `allowed-tools`).
- Guard hook does not block `kubectl apply/patch/exec`, `helm upgrade/rollback`.
- `claude.yml`: broad permissions, no `max_turns`, unpinned action.
- No NetworkPolicy, topology spread, PDB in dev; no admission policy (Kyverno).
- No VPC endpoints or flow logs; no GuardDuty/CloudTrail.
- Unpinned base image digest and wildcard Python pins; actions pinned by tag only.
- No prod promotion path, no DR drill (PITR only), Argo CD uses admin and `default` project.
- No `terraform test`, Helm unit tests or end-to-end test on kind.

### Low
- README says the security scanner uses Checkov, but CI does not install it.
- Dependabot skips `terraform/envs/live-test`.
- No ADRs, SLO/on-call docs or agent threat model.

## Phases

| Phase | Goal | Main work | Cost |
|---|---|---|---|
| 2 | First real cluster | EKS 1.35, AL2023 nodes, $10 budget alert, bootstrap, dev EKS + Argo CD for one afternoon, destroy | ~$1-2 |
| 3 | See inside | `/metrics` + JSON logs, metrics-server, Prometheus/Grafana or CloudWatch, one SLO + alert | ~$1-2 per session |
| 4 | Safe supply chain | Release only scanned images, SBOM, build attestations, Kyverno verify; PR plan with a read-only role; tflint/checkov; pin actions | $0 |
| 5 | Agent gets eyes (read-only) | EKS MCP with `--read-only`, Argo CD MCP, Terraform MCP; block `get secret`; `allowed-tools` on triage; command audit log | $0 |
| 6 | Agent evals | Broken-deployment scenarios on kind (CrashLoop, missing IAM, bad probe), scored in CI | $0 |
| 7 | Agent on call | Alert webhook starts triage and opens a PR; nightly drift-check; risk-tiered approvals | ~$0 |
| 8 | Production grade | Karpenter or Auto Mode, Pod Identity, NetworkPolicies, Argo Rollouts canary, External Secrets, DR drill, prod promotion | session-based |

Phases 4-6 need no AWS and can run in parallel with 2-3. Phase 6 (agent evals) is the
strongest differentiator: few projects measure whether their agent finds the root cause.

## Phase 2 results (2026-12-21)

**Passed end to end** on real AWS (us-east-1): GitHub Actions built and pushed the image
with OIDC, `release.yml` wrote `env/dev`, Argo CD synced it to EKS, and the app used
DynamoDB through IRSA.

| Step | Outcome |
|---|---|
| Bootstrap | State bucket, lock table, ECR, CI role and $10 budget applied from a laptop |
| Release | Green after the OIDC fix below; `env/dev` created with the image tag and chart |
| Dev apply | `67 to add`; 2 AL2023 nodes on EKS 1.35, Argo CD 5 pods `Running` |
| Argo CD | `orders-api` `Synced` / `Healthy` after the same-branch fix below |
| App | `/readyz` ready; order created, deployment restarted, same order read back (data lives in DynamoDB) |
| Destroy | `67 destroyed`; no EKS, NAT, EIP, EC2, EBS, LB or log group left |

Lessons, each now fixed in code or documented:

- **GitHub OIDC `sub` uses immutable IDs** on this repo
  (`repo:<owner>@<id>/<repo>@<id>:ref:...`). The CI role trusts both forms
  (`github_owner_id`, `github_repository_id`). CloudTrail's failed
  `AssumeRoleWithWebIdentity` event shows the real `sub`.
- **The AWS Free plan blocks `t3.large`.** The node group failed with
  `not eligible for Free Tier` until the account moved to the Paid plan.
- **Argo CD refuses two revisions of one repo in one app.** The chart and `$values` must
  come from the same branch, so `release.yml` now copies the chart to `env/dev` with the
  tag, and `gitops_revision` defaults to `env/dev`.
- **Deletion protection blocks destroy.** Turn it off on the dev table first
  ([operations](operations.md#tear-down)).

## Phase 3 results (2026-12-22)

**Passed end to end** on a fresh dev cluster: the new image served `/metrics`, Prometheus
scraped it, Grafana showed the dashboard and `OrdersApiDown` fired and cleared. The burn-rate and
latency alerts were not triggered live.

| Step | Outcome |
|---|---|
| Release | PR merge built the image with `/metrics`; chart 0.3.0 copied to `env/dev` |
| Dev apply | `70 to add`; finished on a second plan/apply (token and Docker fixes below) |
| Monitoring | 7 pods `Running`; ServiceMonitor and PrometheusRule synced by Argo CD; target `up` |
| `/metrics` | 1 POST → `201`, 1 unknown id → `route="/orders/<order_id>",status="404"`, 5 lists → `200`; `orders_created_total 1.0` |
| Logs | JSON lines with `request_id`, `route`, `status`, `duration_ms` |
| `kubectl top` | Worked after opening port 10251 (below) |
| Grafana | Dashboard loaded after raising its memory (below) |
| Alert | `OrdersApiDown` went Pending → Firing with no pods; Argo CD restored the pod |
| Destroy | `71 destroyed` over two runs (a network timeout in between); nothing left |

Lessons, each now fixed in code or documented:

- **The EKS metrics-server add-on listens on 10251**, but the upstream module opens only
  4443. The eks module now adds the rule when `enable_metrics_server` is on.
- **Grafana needs more than 256Mi**; it was `OOMKilled` on first login. Now 512Mi.
- **A token read once lasts 15 minutes.** The first apply outlived it before the Helm
  releases ran. The Helm provider now runs `aws eks get-token` per call.
- **Helm OCI pulls read Docker's credential helper.** On a Mac without
  `docker-credential-osxkeychain`, use an empty `DOCKER_CONFIG`
  ([deployment](deployment.md#5-create-dev)).

## Facts checked on official pages (2026-12-20)

Opened with Playwright on docs.aws.amazon.com and aws.amazon.com.

| Fact | Source page |
|---|---|
| Standard support: EKS 1.37, 1.36, 1.35. Extended support: 1.34, 1.33, 1.32. 1.31 is gone | EKS user guide, Kubernetes versions |
| Cluster fee: $0.10/hour standard, $0.60/hour extended | EKS pricing |
| No EKS AL2 AMIs since Nov 26, 2025; AL2023 or Bottlerocket for 1.33+, even on extended support | EKS AL2 deprecation FAQ |
| NAT gateway (us-east-1): $0.045/hour + $0.045/GB processed | VPC pricing |
| Budget alerts are free; first two action-enabled budgets free, then $0.10/day each | AWS Budgets pricing |
| EKS MCP server: **all tools enabled by default**; pass `--read-only` to disable write tools; IAM splits `eks-mcp:CallReadOnlyTool` and `eks-mcp:CallPrivilegedTool` | EKS MCP tool configuration |
| EKS Pod Identity is simpler than IRSA (no OIDC provider, one principal reused across clusters) | EKS Pod Identity |

Correction to earlier research: the EKS MCP server is **not** read-only by default. Phase 5
must start it with `--read-only` and give its role only `eks-mcp:CallReadOnlyTool`.

## Quick wins ($0, no AWS)

1. Replace `kubectl get:*` with rules that exclude secrets.
2. Make `release.yml` scan the exact image it pushes, and wait for CI.
3. Pin kubeconform by version and checksum.
4. Fix the README Checkov claim (or add Checkov to CI).
