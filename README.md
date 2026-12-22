# Agentic DevOps Platform

Two things in one repo.

## 1. Incident helper: ask why an app on Kubernetes is broken

It reads your cluster (read-only) and gives you the cause, the proof and one fix to run yourself.

```bash
claude plugin marketplace add VenkatRamReddyjeggari/agentic-devops-platform
```

```bash
claude plugin install incident-helper@agentic-devops
```

[Read more](incident-helper/README.md) · [Try it on practice apps](incident-helper/practice/README.md)

## 2. A platform with a guarded AI engineer

Terraform (VPC + EKS), a Python service deployed with Helm and Argo CD, GitHub Actions CI, and a
[Claude Code](https://claude.com/claude-code) setup whose hooks block destructive commands.

```bash
git clone https://github.com/VenkatRamReddyjeggari/agentic-devops-platform
```

```bash
cd agentic-devops-platform && make check
```

`make check` needs Python 3.12, `jq`, Terraform, Helm, kubeconform and Trivy.

To use the same Claude Code setup in another repo, run these inside Claude Code:

```text
/plugin marketplace add VenkatRamReddyjeggari/agentic-devops-platform
/plugin install platform-ops@agentic-devops
```

## Learn more

- [How it works](docs/how-it-works.md): architecture diagram, guardrails, layout, design decisions
- [Deploy to dev](docs/deployment.md) and [demo script](docs/demo-walkthrough.md)
- [All docs](docs/README.md) · [Security reports](SECURITY.md)

## Author

**Venkat Ram Reddy**, DevOps / Platform Engineer ·
[GitHub](https://github.com/VenkatRamReddyjeggari) · [LinkedIn](https://www.linkedin.com/in/venkatreddyj)
