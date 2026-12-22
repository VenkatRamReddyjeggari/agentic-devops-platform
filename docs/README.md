# Documentation

Complete documentation for **agentic-devops-platform**: an AWS platform (VPC, EKS,
DynamoDB) running the `orders-api` service, plus a Claude Code setup that does the
engineering work behind code-enforced guardrails.

| Document | Read it when you want to… |
|---|---|
| [Architecture](architecture.md) | Understand the whole system, how a request flows, and why it is built this way |
| [How it works](how-it-works.md) | See the diagram, the guardrails and the design decisions |
| [orders-api reference](api.md) | Call the API, or change the service |
| [Infrastructure](infrastructure.md) | Understand or change the Terraform (VPC, EKS, DynamoDB, IAM) |
| [Deployment guide](deployment.md) | Stand the platform up in AWS and deploy the app, from an empty account |
| [CI/CD](ci-cd.md) | Know what runs on every PR and how to reproduce it locally |
| [Claude Code setup](claude-code.md) | Understand the agent: guardrails, skills, subagents, commands, plugin |
| [Live test on AWS](live-test.md) | Test against real DynamoDB and IAM for about $0, and record it |
| [Operations runbook](operations.md) | Check health, troubleshoot, roll back, estimate cost, tear down |
| [Development guide](development.md) | Set up a laptop, run tests, follow repo conventions, open a PR |
| [Repository security](repository-security.md) | Apply the GitHub settings that protect `main`, secrets and Actions |
| [Demo walkthrough](demo-walkthrough.md) | Record or present a 12-minute demo: guardrails, PR + CI, GitHub rules, GitOps |

## The project in one minute

- **orders-api** is a small Flask service: create, list and fetch orders.
- Orders are stored in **DynamoDB**. Pods reach it with **IRSA** (short-lived AWS
  credentials bound to one Kubernetes ServiceAccount): no keys, no passwords.
- It runs on **EKS** in private subnets of a dedicated **VPC**, one cluster per
  environment (`dev`, `prod`), all defined in **Terraform**.
- **Helm** packages it; `values.yaml` holds defaults, `values-prod.yaml` prod overrides,
  and dev's image tag lives on the `env/dev` branch.
- **GitOps delivery (dev):** merging app changes builds the image in GitHub Actions,
  pushes it to **ECR** and commits the new tag; **Argo CD** in the cluster pulls and
  deploys it. Nothing outside the cluster needs access to the Kubernetes API.
- **GitHub Actions** runs 6 checks on every PR: tests, Terraform (dev + prod), Helm
  and policy checks, hook tests, and a Trivy security scan.
- **Claude Code** is configured as a platform engineer. Hooks and permissions stop it
  from applying Terraform, deleting resources, reading secrets or editing prod without
  a human.

## Status and known gaps

The code is complete and CI is green, but some pieces a live deployment needs are
not in the repo yet. [deployment.md](deployment.md) shows how to fill each gap.

| Gap | Effect | Workaround |
|---|---|---|
| `backend.tf` holds placeholder bucket/table names | `terraform init` needs the real names | [Point dev at the state bucket](deployment.md#2-point-dev-at-the-state-bucket) |
| Prod has no GitOps wiring and a private API | Prod is code-only | [Production](deployment.md#production) |
| No Ingress / AWS Load Balancer Controller; the Service is `ClusterIP` | Not reachable from outside the cluster | `kubectl port-forward` ([operations](operations.md#reach-the-api)) |
| `GET /orders` scans the whole table | Slow and costly at large volume | Add pagination and a GSI before real traffic |
