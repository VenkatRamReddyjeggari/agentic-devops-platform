"""A tiny MCP server with one tool: read-only kubectl.

The AI gets this instead of a shell, so it cannot reach files, other clusters or AWS.
The Kubernetes account is the real boundary; the allow-list here is the second layer.
Run as: KUBECTL_MCP_CONFIG=<reader kubeconfig> python3 kubectl_mcp.py   (JSON-RPC on stdio)
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys

VERBS = {
    ("get",),
    ("describe",),
    ("logs",),
    ("top",),
    ("rollout", "history"),
    ("rollout", "status"),
}
TAKES_VALUE = {
    "-n", "--namespace", "-o", "--output", "-l", "--selector", "-c", "--container",
    "--field-selector", "--sort-by", "--tail", "--limit-bytes", "--since", "--since-time", "--revision", "--timeout",
}  # fmt: skip
ALONE = {
    "-A", "--all-namespaces", "-p", "--previous", "--all-containers", "--timestamps", "--prefix",
    "--show-labels", "--show-events", "--containers", "--no-headers", "--ignore-not-found",
}  # fmt: skip
OUTPUTS = re.compile(r"(json|yaml|wide|name|jsonpath=.*|custom-columns=.*)", re.DOTALL)
MAX_OUTPUT = 30_000

TOOL = {
    "name": "kubectl",
    "description": (
        "Run one read-only kubectl command. Pass the arguments after `kubectl` as a list, "
        'for example ["get", "pods", "-o", "wide"]. Allowed: get, describe, logs, top, '
        "rollout history, rollout status. No pipes; use --tail, -l or -o jsonpath to narrow output."
    ),
    "inputSchema": {
        "type": "object",
        "required": ["args"],
        "properties": {"args": {"type": "array", "items": {"type": "string"}}},
    },
}


def refusal(args: list[str]) -> str | None:
    """Why these arguments are not allowed, or None if they are."""
    if tuple(args[:1]) not in VERBS and tuple(args[:2]) not in VERBS:
        return "only get, describe, logs, top, rollout history and rollout status are allowed"
    rest = iter(args)
    for arg in rest:
        if not arg.startswith("-"):
            continue
        flag, has_value, value = arg.partition("=")
        if arg in ALONE or (flag in ALONE and value in ("true", "false")):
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
    return None


def run(args: list[str]) -> tuple[str, bool]:
    """(output, is_error)"""
    if why := refusal(args):
        return f"Refused: {why}.", True
    command = ["kubectl", "--kubeconfig", os.environ["KUBECTL_MCP_CONFIG"], *args]
    env = {"PATH": os.environ["PATH"], "HOME": "/nonexistent"}
    try:
        done = subprocess.run(
            command, capture_output=True, text=True, timeout=25, env=env, check=False
        )
    except subprocess.TimeoutExpired:
        return "Timed out after 25 seconds.", True
    text = (done.stdout + done.stderr).strip() or "(no output)"
    if len(text) > MAX_OUTPUT:
        text = text[:MAX_OUTPUT] + "\n[output cut; narrow the command]"
    return text, done.returncode != 0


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
