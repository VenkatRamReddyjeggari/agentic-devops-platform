# Operations runbook

Commands assume namespace `orders-api` and release `orders-api`. With Claude Code, the
`incident-triage` skill runs the read-only parts of this runbook for you.

## Reach the API

The Service is `ClusterIP` (no Ingress yet), so use a port-forward:

```bash
kubectl port-forward -n orders-api svc/orders-api 8080:80
curl -s localhost:8080/readyz
```

## Argo CD

```bash
kubectl get applications -n argocd               # SYNC STATUS / HEALTH for orders-api
kubectl describe application orders-api -n argocd
kubectl port-forward -n argocd svc/argocd-server 8443:443   # UI on https://localhost:8443
kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath='{.data.password}' | base64 -d
```

Argo CD polls GitHub about every 3 minutes. Self-heal reverts manual `kubectl` edits to
orders-api: change git instead.

## Monitoring (dev)

Dev runs kube-prometheus-stack in namespace `monitoring` (`terraform/envs/dev/monitoring.tf`).
No volumes, 24 h retention: data is lost on restart, which is fine for a lab.

```bash
kubectl top pods -n orders-api                                     # metrics-server
terraform -chdir=terraform/envs/dev output -raw grafana_admin_password; echo
kubectl port-forward -n monitoring svc/monitoring-grafana 3000:80   # http://localhost:3000, user admin
kubectl port-forward -n monitoring svc/monitoring-kube-prometheus-prometheus 9090:9090
```

- Grafana: dashboard **orders-api** (requests, error ratio vs budget, latency, orders/min).
- Prometheus: **Status → Targets** should show `serviceMonitor/orders-api/orders-api/0` up;
  **Alerts** lists the rules below.
- Raw numbers from a pod: port-forward the API (above) and `curl -s localhost:8080/metrics`.
- Logs are one JSON object per line: `kubectl logs -n orders-api deploy/orders-api | jq 'select(.status >= 500)'`.
  Every response carries `X-Request-ID`; search the logs for it to find one request.

### SLO and alerts

**SLO:** 99.5 % of requests (probes excluded) do not return 5xx, over 30 days. That leaves
an error budget of 0.5 %, about 3.6 hours of full outage a month. Rules live in
`charts/orders-api/templates/prometheusrule.yaml`; targets in `metrics.prometheusRule.*`.
Dev Prometheus keeps only 24 h of data with no disk, so the dashboard shows availability
over the last 24 h, not the 30-day SLO; the burn-rate alerts use 6 h or less and work as designed.

| Alert | Fires when | Severity | First checks |
|---|---|---|---|
| `OrdersApiErrorBudgetBurnFast` | 5xx ratio > 7.2 % over both 1 h and 5 m (budget gone in ~2 days) | critical | Logs for `DynamoDB call failed`; the 503 rows in [Troubleshooting](#troubleshooting); a recent rollout → [roll back](#roll-back) |
| `OrdersApiErrorBudgetBurnSlow` | 5xx ratio > 3 % over both 6 h and 30 m | warning | Same as above; often throttling or one bad pod (`kubectl get pods`) |
| `OrdersApiHighLatency` | p95 latency > 0.5 s for 10 m | warning | `kubectl top pods`, CPU limits, DynamoDB latency in CloudWatch |
| `OrdersApiDown` | No pod scraped for 5 m | critical | `kubectl get pods,endpoints -n orders-api`; Argo CD app health |

Alertmanager has no receiver yet (no Slack or PagerDuty), so alerts show only in the
Prometheus and Alertmanager UIs. To test `OrdersApiDown`, pause Argo CD's auto-sync
first (self-heal would bring the pod back within seconds), scale the deployment to 0
replicas, and watch http://localhost:9090/alerts: Pending after about 1 m, Firing after
about 6 m. Turning sync back on restores the replica count from git:

```bash
kubectl patch application orders-api -n argocd --type merge -p '{"spec":{"syncPolicy":{"automated":null}}}'
# ...scale to 0 and wait for Firing...
kubectl patch application orders-api -n argocd --type merge -p '{"spec":{"syncPolicy":{"automated":{"prune":true,"selfHeal":true}}}}'
```

## Health

```bash
kubectl get pods -n orders-api -o wide
kubectl get events -n orders-api --sort-by=.lastTimestamp | tail -30
kubectl logs -n orders-api deploy/orders-api --tail=100
kubectl rollout history deploy/orders-api -n orders-api
helm history orders-api -n orders-api
kubectl get hpa,pdb -n orders-api           # prod
```

| Probe | Path | Means |
|---|---|---|
| Liveness | `/healthz` (every 10 s after 10 s) | Process is up; failing restarts the container |
| Readiness | `/readyz` (every 5 s) | `ORDERS_TABLE` is set; failing removes the pod from the Service |

Readiness does **not** call DynamoDB. A pod that cannot reach the table is still "ready"
but answers order requests with 503, so watch logs for `DynamoDB call failed`.

## Troubleshooting

| Symptom | Likely cause | Check | Fix |
|---|---|---|---|
| Pods `Running` but `0/1` ready; `/readyz` → 503 `ORDERS_TABLE is not set` | Deployed without `ordersTable.name` | `kubectl describe pod`, look at env | Redeploy with `--set ordersTable.name=…` (dev) or check `values-prod.yaml` |
| `503 storage unavailable`; logs show `AccessDenied` or `WebIdentityErr` | Missing or wrong IRSA annotation, or release/namespace doesn't match the role's trust | `kubectl get sa orders-api -n orders-api -o yaml`; compare with `terraform output orders_api_role_arn` | Fix the annotation; deploy as release `orders-api` in namespace `orders-api`, or change the Terraform variables |
| `503`; logs show `ResourceNotFoundException` | Table name wrong, or Terraform not applied | `aws dynamodb describe-table --table-name <name>` | Apply Terraform; fix `ordersTable.name` |
| `503`; logs show timeouts or `EndpointConnectionError` | No egress (NAT) or wrong region | `AWS_REGION` in the pod; NAT gateway status | Fix routing; set `ordersTable.region` |
| `503`; logs show `ThrottlingException` | Burst above on-demand limits | CloudWatch DynamoDB metrics | Usually transient; retries absorb short bursts |
| Argo CD: `unable to resolve 'env/dev'` | No release has run yet, so the branch doesn't exist | Branches on GitHub | Run the **release** workflow |
| Argo CD: `cannot reference a different revision of the same repository` | Chart and `$values` sources point at different branches of this repo | `kubectl get application orders-api -n argocd -o jsonpath='{.status.conditions}'` | Keep `gitops_revision` = `gitops_values_revision` (`env/dev`); run **release** so `env/dev` has the chart |
| `ImagePullBackOff` | Wrong tag, image built for arm64, or ECR permissions | `kubectl describe pod` events | Re-run **release**; check the tag exists in ECR |
| Argo CD app `OutOfSync` / `Unknown` | Repo unreachable, bad chart change | `kubectl describe application orders-api -n argocd` | Fix the chart in git; check `gitops_repo_url` / `gitops_revision` |
| release workflow skipped | `AWS_ROLE_ARN` variable not set | Actions run log | Set the repository variables |
| release fails at AWS credentials | Role trust doesn't match repo/branch, or OIDC provider missing | Step log (`Not authorized to perform sts:AssumeRoleWithWebIdentity`) | Check `github_repository` / `release_branch` in bootstrap. Compare the `userName` of the failed `AssumeRoleWithWebIdentity` event in CloudTrail with the role trust; if it has `@<id>` parts, set `github_owner_id` / `github_repository_id` |
| release fails at the bump push | A ruleset on `env/*` blocks pushes (it should only block deletion and force pushes) | Step log | Fix the `protect-env-branches` ruleset ([repository security](repository-security.md#2-ruleset-for-deploy-branches)) |
| `CrashLoopBackOff` | App error at start | `kubectl logs --previous` | Fix and redeploy, or roll back |
| `OOMKilled` | Memory limit too low (2 workers + boto3) | `kubectl describe pod`, `kubectl top pod` | Raise `resources.limits.memory` |
| Node group `CREATE_FAILED`: `not eligible for Free Tier` | The AWS account is on the Free plan, which only launches free-tier instance types | `aws autoscaling describe-scaling-activities` for the node group's ASG | Upgrade the account to the Paid plan (root user, Billing), then plan and apply again; the failed node group is replaced |
| Prometheus target for orders-api missing | ServiceMonitor not created, or the monitoring stack isn't installed | `kubectl get servicemonitor -n orders-api`; `kubectl get pods -n monitoring` | Check `metrics.serviceMonitor.enabled` in the Argo CD app; apply Terraform with `enable_monitoring=true` |
| Argo CD: `no matches for kind ServiceMonitor` | Monitoring CRDs not installed yet | `kubectl get crd servicemonitors.monitoring.coreos.com` | Apply Terraform (it installs the stack before the app) or set `enable_monitoring=false` |
| `kubectl top`: `Metrics API not available`; `kubectl get apiservice v1beta1.metrics.k8s.io` → `FailedDiscoveryCheck` | API server can't reach metrics-server (the EKS add-on listens on 10251) | `kubectl get deploy metrics-server -n kube-system -o jsonpath='{.spec.template.spec.containers[0].ports}'` | The eks module opens 10251 when `enable_metrics_server` is on; apply it |
| Grafana page won't load; port-forward says `connection reset by peer` | Grafana `OOMKilled` | `kubectl get pods -n monitoring -l app.kubernetes.io/name=grafana -o jsonpath='{..lastState.terminated.reason}'` | Raise `grafana.resources.limits.memory` in `monitoring.tf` (512Mi now) |
| Apply: `could not download chart ... docker-credential-osxkeychain` | Helm uses your Docker settings for the OCI registry | The error text | `export DOCKER_CONFIG=$(mktemp -d)` in that shell, then plan and apply again |
| Apply: `Kubernetes cluster unreachable: the server has asked for the client to provide credentials` | An expired 15-minute token (older code) or the aws CLI missing | `aws eks get-token --cluster-name platform-dev` | Install the aws CLI; plan and apply again |
| Destroy stops with `read: operation timed out` | Laptop lost its connection to the API for a moment | (none) | Run destroy again; it continues |
| Pods `Pending` | No node capacity | `kubectl describe pod`, node group size | Raise node group max, or lower requests |
| Rollout stuck | New pods never ready | `kubectl rollout status`, readiness | Fix config, or `helm rollback` |

## Roll back

Dev is managed by Argo CD, so roll back in git: on the `env/dev` branch, revert the
`chore(release): deploy orders-api <tag> to dev` commit and push
(`git switch env/dev && git revert <sha> && git push`). For an immediate
rollback use **History and rollback** in the Argo CD UI, then revert in git so the next
sync doesn't roll forward again. Don't use `helm rollback` on dev: Argo CD would undo it.

App rollbacks do not touch data. For data, DynamoDB point-in-time recovery restores the
table (up to 35 days back) into a **new** table; point the chart at it or copy items back.

## Scale

- **dev:** `replicaCount` in `values.yaml` (default 1).
- **prod:** HPA 3–12 pods at 65 % CPU; PDB keeps at least 2 available during node drains.
- **Nodes:** `node_min_size` / `node_max_size` in the env's Terraform. The node group
  has fixed bounds; no cluster autoscaler is installed.
- **Database:** on-demand mode scales automatically; nothing to size.

## Security notes

- No static AWS credentials: IRSA only, scoped to one table and one ServiceAccount.
- Containers run as UID 10001, non-root, with a read-only root filesystem, no privilege
  escalation, all capabilities dropped and seccomp `RuntimeDefault`.
- The ServiceAccount does not automount a Kubernetes API token.
- Kubernetes secrets are KMS-encrypted; the table is encrypted at rest.
- Nodes are in private subnets. The dev API is allow-listed; the prod API is private.

## Cost estimate

Rough monthly figures for `us-east-1`, always on, before data transfer. Check current
AWS pricing before relying on them.

| Item | dev | prod |
|---|---|---|
| EKS control plane (~$0.10/h) | ~$73 | ~$73 |
| NAT gateways (~$33 each + data) | 1 → ~$33 | 3 → ~$99 |
| Nodes `t3.large` | 2 Spot → ~$40–60 | 3 On-Demand → ~$180 |
| KMS keys (EKS secrets; state bucket, shared) | ~$2 | ~$1 |
| Monitoring stack (runs on the same nodes) | $0 extra | not installed |
| ECR storage (30 images kept) | <$1 | shared |
| DynamoDB on-demand + PITR | ~$0–5 at demo volume | usage-based |
| **Total** | **~$150–175** | **~$355+** |

## Tear down

Teardown is destructive and always run by a human.

1. Nothing to uninstall by hand: Argo CD and the Application are Terraform resources and
   are destroyed first.
2. The orders table has deletion protection on. To delete it deliberately, set
   `deletion_protection = false` on `module.orders_table` in that env's `main.tf`,
   then plan, review and apply that change. For a short-lived dev cluster you can
   instead turn it off directly:
   `aws dynamodb update-table --table-name platform-dev-orders --no-deletion-protection-enabled`.
3. `terraform -chdir=terraform/envs/<env> destroy`. Review the plan output first.
   Dev needs the same `-var 'api_allowed_cidrs=["<ip>/32"]'` as apply. A warning that
   Helm kept the Argo CD CRDs is harmless: they go with the cluster.
   Afterwards, confirm nothing billable is left: EKS clusters, NAT gateways, Elastic IPs,
   EC2 instances, EBS volumes, load balancers and the `/aws/eks/<cluster>` log group.
4. Last, if you're done with the account: `terraform -chdir=terraform/bootstrap destroy`
   (empty the ECR repository and the versioned state bucket first).
