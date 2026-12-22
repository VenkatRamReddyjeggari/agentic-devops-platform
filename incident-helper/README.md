# Incident helper (`k8s-why-mcp`)

<!-- mcp-name: io.github.VenkatRamReddyjeggari/k8s-why -->

Ask why your app on Kubernetes is broken. It looks around with read-only `kubectl`, then gives
you the cause, the proof and one fix for **you** to run.

> **Privacy:** whatever it reads to answer you (logs, events, ConfigMaps, pod settings) goes to
> the AI model your app uses. It cannot read Secrets, but passwords written into those places
> would be sent. Check you are allowed to do that with your cluster.

## Use in Claude Code

You need `kubectl` logged in to your cluster, and `python3`. Mac or Linux.

```bash
claude plugin marketplace add VenkatRamReddyjeggari/agentic-devops-platform
```

```bash
claude plugin install k8s@agentic-devops
```

Then, inside Claude Code (type the full name):

```text
/k8s:why orders are failing in the shop namespace
```

Installed it before as `incident-helper`? Run `claude plugin uninstall incident-helper@agentic-devops`,
then install it again with the line above.

It uses the cluster `kubectl` points at now. Check the **Cluster** line in the answer.

## Use in other AI apps

For apps that support local MCP servers. Install [`uv`](https://docs.astral.sh/uv/) and `git`,
then add this to the app's MCP settings:

```json
{
  "mcpServers": {
    "k8s-why": {
      "command": "uvx",
      "args": [
        "--from",
        "git+https://github.com/VenkatRamReddyjeggari/agentic-devops-platform#subdirectory=incident-helper",
        "k8s-why-mcp"
      ]
    }
  }
}
```

Pick the **why** prompt, or just ask. If the app cannot find `uvx` or `kubectl`, write their full
paths. Tested with Claude Code and the official MCP test clients, not yet with desktop chat apps
or editors.

## Limits

- It only runs `get`, `describe`, `logs`, `top` and `rollout history`/`status`. No Secrets, no
  `exec`, no changes.
- Custom resources are not readable, except Argo CD Applications (ask for
  `applications.argoproj.io`).
- This limit covers this tool only, not the rest of what your AI app can do.
- It can be wrong. Read the proof before you run the fix.

For a second lock, give `kubectl` a login with Kubernetes' built-in `view` role:

```bash
kubectl create rolebinding why-view --clusterrole=view --user=<user> -n <namespace>
```

With that login it cannot list nodes, namespaces or Argo CD Applications, so name the namespace.

## Try it and report

[Practice apps and test report](https://github.com/VenkatRamReddyjeggari/agentic-devops-platform/blob/main/incident-helper/practice/README.md). In a [small test](https://github.com/VenkatRamReddyjeggari/agentic-devops-platform/blob/main/evals/README.md) on
12 broken apps it found the right cause every time (one app, one model), so treat that as
encouraging, not proof.
