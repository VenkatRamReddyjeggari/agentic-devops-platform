import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))
from kubectl_mcp import refusal, reply


@pytest.mark.parametrize(
    "args",
    [
        "get pods -o wide",
        "get deploy orders-api -oyaml",
        "get pods -n cedar -l app=x --sort-by=.metadata.name",
        "get rs -o jsonpath={.items[*].metadata.name}",
        "describe pod x",
        "logs deploy/x --previous --tail 50",
        "logs x -p -c app --since=1h",
        "rollout history deploy/x --revision=3",
        "get events -A",
    ],
)
def test_allows_reading(args):
    assert refusal(args.split()) is None


@pytest.mark.parametrize(
    "args",
    [
        "",
        "apply -f x.yaml",
        "exec x -- sh",
        "scale deploy/x --replicas=2",
        "rollout undo deploy/x",
        "rollout restart deploy/x",
        "port-forward x 80",
        "proxy",
        "auth can-i get pods",
        "config view",
        "get --raw /api/v1/pods",
        "get --raw=/api/v1/pods",
        "--context prod get pods",
        "get pods --context prod",
        "get pods --kubeconfig=/root/.kube/config",
        "get pods --as admin",
        "get pods --token x",
        "get pods -s https://example.com",
        "get pods -v=9",
        "get -f /etc/passwd",
        "get -f/etc/passwd",
        "get -k .",
        "get pods -o go-template-file=/etc/passwd",
        "get pods -ojsonpath-file=/etc/passwd",
        "get pods -o",
        "get pods -w",
        "logs x -f",
        "get pods -Af x",
    ],
)
def test_refuses_everything_else(args):
    assert refusal(args.split())


def call(args):
    params = {"name": "kubectl", "arguments": {"args": args}}
    return reply({"id": 1, "method": "tools/call", "params": params})["result"]


def test_runs_kubectl_with_only_the_reader_config(tmp_path, monkeypatch):
    fake = tmp_path / "kubectl"
    fake.write_text('#!/bin/sh\necho "$@"\nenv | cut -d= -f1 | sort | tr "\\n" " "\n')
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:/usr/bin:/bin")
    monkeypatch.setenv("KUBECTL_MCP_CONFIG", "/reader")
    monkeypatch.setenv("AWS_PROFILE", "live-test")
    got = call(["get", "pods"])
    assert not got["isError"]
    assert got["content"][0]["text"].startswith("--kubeconfig /reader get pods\n")
    assert "AWS_PROFILE" not in got["content"][0]["text"]


def test_bad_input_is_refused_not_fatal():
    assert call("get pods")["isError"]
    assert call([1])["isError"]
    assert "error" in reply({"id": 2, "method": "nope"})
    assert reply({"method": "notifications/initialized"}) is None
