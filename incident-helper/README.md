# Incident helper (`k8s-why-mcp`)

<!-- mcp-name: io.github.VenkatRamReddyjeggari/k8s-why -->

Ask Claude why your app on Kubernetes is broken. It looks around with read-only `kubectl`,
then gives you the cause, the proof and one fix for **you** to run.

> **What gets sent to Claude:** whatever it reads to answer you, such as logs, events,
> ConfigMaps and pod settings. It cannot read Secrets, but passwords written into logs,
> ConfigMaps or environment variables would be sent. Check you are allowed to do that with
> this cluster.

## Install

You need [Claude Code](https://claude.com/claude-code), `kubectl` already logged in to your
cluster, and `python3`. Mac or Linux.

```bash
claude plugin marketplace add VenkatRamReddyjeggari/agentic-devops-platform
```

```bash
claude plugin install incident-helper@agentic-devops
```

## Use

In Claude Code:

```text
/incident-helper:why orders are failing in the shop namespace
```

Type the full name; a bare `/why` is not recognised. Claude Code asks you to approve the tool the first
time. It uses the cluster `kubectl` currently points at and names it in the answer, so check
that line.

The answer has: **Cluster, Cause, Proof, Fix, Risk, Undo, How sure.** "Nothing is wrong" and
"not enough evidence" are normal answers.

## Use it in other AI apps

The helper is also a plain MCP server, so an app that supports local MCP servers can run it.
Install [`uv`](https://docs.astral.sh/uv/) and `git`, then add this to the app's MCP settings:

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

Then pick the server's **why** prompt, or just ask why something is broken. If the app cannot
find `uvx` or `kubectl`, write their full paths (`which uvx`, `which kubectl`).

Tried so far: Claude Code, the official MCP Python client and the MCP Inspector. Not yet tried: desktop
chat apps and editors. Whatever the app reads goes to the AI model that app uses, and the app's other
tools are not restricted by this server.

**Testing it?** Start with the [practice apps](practice/README.md).

## What it can and cannot do

- The investigation runs in a helper agent whose only tool is read-only `kubectl`: `get`,
  `describe`, `logs`, `top` and `rollout history`/`status`, on a fixed list of kinds.
  No Secrets, `exec`, changes, other clusters or files.
- The limit is in this tool, not in your login. It does **not** restrict what Claude does in
  the rest of your session, where Claude Code's usual permission prompts apply.
- Custom resources are not readable, except Argo CD Applications.
- It can be wrong. Read the proof before you run the fix.

### Optional: let the cluster enforce it too

Kubernetes has a built-in `view` role that cannot read Secrets or change anything. A cluster
admin can give it to a separate user, for one namespace:

```bash
kubectl create rolebinding why-view --clusterrole=view --user=<user> -n <namespace>
```

Point `kubectl` at that user's login before you ask. With it, the helper cannot list nodes,
namespaces or Argo CD Applications, so name the namespace in your question.

## How well does it work?

In a [small test](../evals/README.md) on 12 broken-app cases, Claude with read-only `kubectl`
found the right cause every time. That test used one small app and one model, so treat it as
encouraging, not proof.
