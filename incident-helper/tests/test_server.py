import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))
from k8s_why_mcp import GUIDE, refusal, reply


@pytest.mark.parametrize(
    "args",
    [
        "get pods -o wide",
        "get deploy orders-api -oyaml",
        "get pods -n shop -l app=x --sort-by=.metadata.name",
        "get deploy/x svc/x",
        "get pods,svc,cm",
        "rollout status deploy/x --watch=false",
        "get deployments.apps",
        "get deployments.v1.apps",
        "get applications.argoproj.io -A",
        "get rs -o jsonpath={.items[*].metadata.name}",
        "get pods secrets",  # a pod that happens to be called "secrets"
        "describe pod x",
        "describe nodes",
        "top pods",
        "top node x",
        "logs x",
        "logs deploy/x --previous --tail 50",
        "logs x -p -c app --since=1h",
        "rollout history deploy/x --revision=3",
        "rollout status deployment x",
        "get events -A",
    ],
)
def test_allows_reading(args):
    assert refusal(args.split()) is None


@pytest.mark.parametrize(
    "args",
    [
        "get secrets",
        "get secret x -o yaml",
        "get secret/x -o yaml",
        "get pods,secrets",
        "get pods/x secret/x",
        "get Secrets",
        "get secrets.v1.",
        "get secrets.v1",
        "get -n a secrets",
        "get -A secrets",
        "get -o yaml secrets",
        "get --show-labels secrets",
        "describe secret x",
        "describe secrets",
        "logs secret/x",
        "rollout history secret/x",
        "get somethingnew",
        "get all",  # the cluster decides what "all" means, custom resources included
        "get all -o yaml",
        "get pods.example.com",
        "get",
        "describe",
    ],
)
def test_refuses_secrets_and_unlisted_kinds(args):
    assert refusal(args.split())


@pytest.mark.parametrize(
    "args",
    [
        "",
        "apply -f x.yaml",
        "delete pod x",
        "edit deploy/x",
        "exec x -- sh",
        "scale deploy/x --replicas=2",
        "rollout undo deploy/x",
        "rollout restart deploy/x",
        "port-forward x 80",
        "config view",
        "get --raw /api/v1/pods",
        "get pods --context prod",
        "get pods --kubeconfig=/x",
        "get pods --as admin",
        "get pods -s https://example.com",
        "get -f /etc/passwd",
        "get -k .",
        "get pods -o go-template-file=/etc/passwd",
        "get pods -ojsonpath-file=/etc/passwd",
        "get pods -w",
        "logs x -f",
        "get pods --watch=false",
        "rollout status deploy/x --watch",
        "get -- secrets",
    ],
)
def test_refuses_everything_else(args):
    assert refusal(args.split())


def call(args):
    params = {"name": "kubectl", "arguments": {"args": args}}
    return reply({"id": 1, "method": "tools/call", "params": params})["result"]


def fake_kubectl(tmp_path, monkeypatch, body):
    fake = tmp_path / "kubectl"
    fake.write_text(f"#!/bin/sh\n{body}\n")
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:/usr/bin:/bin")


def test_uses_the_normal_login_and_names_the_context(tmp_path, monkeypatch):
    body = (
        'if [ "$1" = config ]; then echo my-cluster; exit; fi\n'
        'echo "$@"; echo "$HOME|$AWS_PROFILE|$KUBECONFIG"; cat'
    )
    fake_kubectl(tmp_path, monkeypatch, body)
    for name in ("HOME", "AWS_PROFILE", "KUBECONFIG"):
        monkeypatch.setenv(name, f"my-{name}")
    got = call(["get", "pods"])
    text = got["content"][0]["text"]
    assert not got["isError"]
    assert text == "context: my-cluster\nget pods\nmy-HOME|my-AWS_PROFILE|my-KUBECONFIG"


def test_no_cluster_is_said_plainly(tmp_path, monkeypatch):
    fake_kubectl(tmp_path, monkeypatch, 'echo "current-context is not set" >&2; exit 1')
    got = call(["get", "pods"])
    assert got["isError"]
    assert "current-context is not set" in got["content"][0]["text"]


def test_long_output_is_cut(tmp_path, monkeypatch):
    fake_kubectl(
        tmp_path,
        monkeypatch,
        'if [ "$1" = config ]; then echo c; exit; fi\nhead -c 40000 /dev/zero | tr "\\\\0" x',
    )
    text = call(["get", "pods"])["content"][0]["text"]
    assert len(text) < 31_000
    assert text.endswith("[output cut; narrow the command]")


def test_kubectl_missing_is_an_answer_not_a_crash(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path))
    got = call(["get", "pods"])
    assert got["isError"]
    assert "kubectl" in got["content"][0]["text"]


def test_bad_input_is_refused_not_fatal():
    assert call("get pods")["isError"]
    assert call([1])["isError"]
    assert "error" in reply({"id": 2, "method": "nope"})
    assert reply({"method": "notifications/initialized"}) is None


@pytest.mark.parametrize(
    "args", [["logs", "x"], ["get", "pods", "a\0b"], ["get", "pods", "a\ud800b"]]
)
def test_odd_bytes_never_crash_the_server(tmp_path, monkeypatch, args):
    fake_kubectl(tmp_path, monkeypatch, "printf 'bad \\377\\376 byte'")
    assert call(args)["content"][0]["text"]


def test_rollout_status_does_not_wait_for_a_stuck_rollout(tmp_path, monkeypatch):
    fake_kubectl(tmp_path, monkeypatch, 'echo "$@"')
    text = call(["rollout", "status", "deploy/x"])["content"][0]["text"]
    assert text.endswith("rollout status --watch=false deploy/x")


def test_long_logs_keep_the_newest_lines(tmp_path, monkeypatch):
    body = 'if [ "$1" = config ]; then echo c; exit; fi\nseq 1 20000; echo NEWEST'
    fake_kubectl(tmp_path, monkeypatch, body)
    text = call(["logs", "x"])["content"][0]["text"]
    assert text.endswith("NEWEST")
    assert "[older lines cut" in text
    assert len(text) < 31_000


def ask(method, params=None):
    return reply({"id": 9, "method": method, "params": params or {}})


def test_other_apps_get_the_same_instructions_as_the_plugin():
    agent = (Path(__file__).parents[1] / "agents/investigator.md").read_text()
    assert agent.split("---", 2)[2].strip() == GUIDE.strip()


def test_announces_a_prompt_and_a_read_only_tool():
    started = ask("initialize")["result"]
    assert set(started["capabilities"]) == {"tools", "prompts"}
    assert started["serverInfo"]["name"] == "k8s-why"
    tool = ask("tools/list")["result"]["tools"][0]
    assert tool["annotations"] == {"readOnlyHint": True, "destructiveHint": False}
    prompt = ask("prompts/list")["result"]["prompts"][0]
    assert prompt["name"] == "why"
    assert prompt["arguments"][0]["name"] == "question"


def test_the_prompt_carries_the_question():
    got = ask("prompts/get", {"name": "why", "arguments": {"question": "orders fail"}})
    text = got["result"]["messages"][0]["content"]["text"]
    assert GUIDE.strip() in text
    assert text.endswith("Question: orders fail")
    assert "error" in ask("prompts/get", {"name": "nope"})


@pytest.mark.parametrize("line", ["not json", "[1]", "null"])
def test_a_bad_line_gets_an_error_and_the_server_keeps_going(line):
    ping = '{"jsonrpc":"2.0","id":1,"method":"ping"}'
    server = Path(__file__).parents[1] / "k8s_why_mcp.py"
    done = subprocess.run(
        [sys.executable, str(server)], input=f"{line}\n{ping}\n",
        capture_output=True, text=True, timeout=10, check=True,
    )  # fmt: skip
    first, second = [json.loads(x) for x in done.stdout.splitlines()]
    assert first["error"]["code"] in (-32700, -32600)
    assert second == {"jsonrpc": "2.0", "id": 1, "result": {}}


@pytest.mark.parametrize("name", ["app", "apps", "application", "applications"])
def test_argo_objects_need_the_full_name(name):
    # another tool may own the short name, and its objects may hold private data
    assert refusal(["get", name, "-n", "x"])
    assert refusal(["get", f"{name}.argoproj.io", "-n", "x"]) is None
