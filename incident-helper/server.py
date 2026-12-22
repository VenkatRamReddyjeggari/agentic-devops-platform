"""MCP server with one tool: read-only kubectl, using your normal login.

The allow-lists below are the safety boundary: your login can probably do more than this tool
lets the AI do. Only listed verbs, flags and kinds of object get through, so Secrets never do.
Runs on the Python standard library. JSON-RPC on stdio.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys

VERBS = {("get",), ("describe",), ("logs",), ("top",), ("rollout", "history"), ("rollout", "status")}  # fmt: skip
TAKES_VALUE = {
    "-n", "--namespace", "-o", "--output", "-l", "--selector", "-c", "--container",
    "--field-selector", "--sort-by", "--tail", "--limit-bytes", "--since", "--since-time",
    "--revision", "--timeout",
}  # fmt: skip
ALONE = {
    "-A", "--all-namespaces", "-p", "--previous", "--all-containers", "--timestamps", "--prefix",
    "--show-labels", "--show-events", "--containers", "--no-headers", "--ignore-not-found",
}  # fmt: skip
OUTPUTS = re.compile(r"(json|yaml|wide|name|jsonpath=.*|custom-columns=.*)", re.DOTALL)

# API group -> the names kubectl accepts for the kinds that may be read. Secrets are not here.
KINDS = {
    "": "pods pod po services service svc endpoints ep events event ev configmaps configmap cm "
    "replicationcontrollers replicationcontroller rc persistentvolumeclaims persistentvolumeclaim "
    "pvc nodes node no namespaces namespace ns",
    "apps": "deployments deployment deploy replicasets replicaset rs statefulsets statefulset sts "
    "daemonsets daemonset ds controllerrevisions controllerrevision",
    "batch": "jobs job cronjobs cronjob cj",
    "autoscaling": "horizontalpodautoscalers horizontalpodautoscaler hpa",
    "policy": "poddisruptionbudgets poddisruptionbudget pdb",
    "networking.k8s.io": "ingresses ingress ing networkpolicies networkpolicy netpol",
    "discovery.k8s.io": "endpointslices endpointslice",
    "events.k8s.io": "events event",
    "argoproj.io": "applications application app apps",
}
ALLOWED = {name for names in KINDS.values() for name in names.split()} | {
    f"{name}{version}.{group}"
    for group, names in KINDS.items()
    for name in names.split()
    for version in ("", ".v1", ".v2")
    if group
}
MAX_OUTPUT = 30_000

TOOL = {
    "name": "kubectl",
    "description": (
        "Run one read-only kubectl command on the current cluster. Pass the arguments after "
        '`kubectl` as a list, for example ["get", "pods", "-n", "shop"]. Allowed: get, '
        "describe, logs, top, rollout history, rollout status. Secrets cannot be read. No "
        "pipes and no `all`; name the kinds. Use --tail, -l or -o jsonpath to narrow output."
    ),
    "inputSchema": {
        "type": "object",
        "required": ["args"],
        "properties": {"args": {"type": "array", "items": {"type": "string"}}},
    },
}


def refusal(args: list[str]) -> str | None:
    """Why these arguments are not allowed, or None if they are."""
    if tuple(args[:1]) in VERBS:
        verb, rest = args[0], iter(args[1:])
    elif tuple(args[:2]) in VERBS:
        verb, rest = args[0], iter(args[2:])
    else:
        return "only get, describe, logs, top, rollout history and rollout status are allowed"
    objects = []
    for arg in rest:
        if not arg.startswith("-"):
            objects.append(arg)
            continue
        flag, has_value, value = arg.partition("=")
        if arg in ALONE or (flag in ALONE and value in ("true", "false")):
            continue
        if arg == "--watch=false" and args[:2] == ["rollout", "status"]:
            continue
        # -ojson and -nshop: a short flag with its value attached
        if not arg.startswith("--") and len(arg) > 2 and arg[:2] in TAKES_VALUE:
            flag, value = arg[:2], arg[2:].removeprefix("=")
        elif flag in TAKES_VALUE:
            value = value if has_value else next(rest, "")
        else:
            return f"flag {flag} is not allowed"
        if flag in ("-o", "--output") and not OUTPUTS.fullmatch(value):
            return f"output format {value!r} is not allowed"
    return kind_refusal(verb, objects)


def kind_refusal(verb: str, objects: list[str]) -> str | None:
    """`get pods,svc name`, `get deploy/x svc/y`, `logs pod-name`."""
    if verb == "logs":  # a bare word is a pod or container name
        kinds = [o.partition("/")[0] for o in objects if "/" in o]
    elif not objects:
        return f"{verb} needs a kind of object"
    else:
        listed = objects[0].split(",") + [o for o in objects[1:] if "/" in o]
        kinds = [o.partition("/")[0] for o in listed]
    for kind in kinds:
        if kind not in ALLOWED:
            return f"reading {kind!r} is not allowed"
    return None


def kubectl(args: list[str]) -> subprocess.CompletedProcess[str]:
    # stdin is closed so that a login helper cannot swallow the protocol messages.
    return subprocess.run(
        ["kubectl", *args], capture_output=True, encoding="utf-8", errors="replace", timeout=25, check=False,
        stdin=subprocess.DEVNULL,
    )  # fmt: skip


def run(args: list[str]) -> tuple[str, bool]:
    """(output, is_error)"""
    if why := refusal(args):
        return f"Refused: {why}.", True
    if args[:2] == [
        "rollout",
        "status",
    ]:  # report now; a stuck rollout would never return
        args = [*args[:2], "--watch=false", *args[2:]]
    try:
        context = kubectl(["config", "current-context"])
        done = kubectl(args)
    except subprocess.TimeoutExpired:
        return (
            "kubectl did not finish in 25 seconds. Narrow it, or check the cluster.",
            True,
        )
    except FileNotFoundError:
        return "kubectl is not installed or not on PATH.", True
    except (OSError, ValueError) as err:
        return f"kubectl could not run: {err}", True
    text = (done.stdout + done.stderr).strip() or "(no output)"
    if len(text) > MAX_OUTPUT and args[0] == "logs":  # the newest lines matter most
        text = "[older lines cut; use --tail or --since]\n" + text[-MAX_OUTPUT:]
    elif len(text) > MAX_OUTPUT:
        text = text[:MAX_OUTPUT] + "\n[output cut; narrow the command]"
    name = context.stdout.strip() or "unknown"
    return f"context: {name}\n{text}", done.returncode != 0


def reply(message: dict) -> dict | None:
    method, params = message.get("method"), message.get("params") or {}
    if "id" not in message:
        return None  # a notification
    if method == "initialize":
        result = {
            "protocolVersion": params.get("protocolVersion", "2025-06-18"),
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "kubectl-readonly", "version": "1"},
        }
    elif method == "tools/list":
        result = {"tools": [TOOL]}
    elif method == "tools/call":
        args = (params.get("arguments") or {}).get("args")
        if not isinstance(args, list) or not all(isinstance(a, str) for a in args):
            text, failed = "Refused: args must be a list of strings.", True
        else:
            text, failed = run(args)
        result = {"content": [{"type": "text", "text": text}], "isError": failed}
    elif method == "ping":
        result = {}
    else:
        error = {"code": -32601, "message": f"unknown method {method}"}
        return {"jsonrpc": "2.0", "id": message["id"], "error": error}
    return {"jsonrpc": "2.0", "id": message["id"], "result": result}


if __name__ == "__main__":
    for line in sys.stdin:
        if line.strip() and (answer := reply(json.loads(line))):
            print(json.dumps(answer), flush=True)
