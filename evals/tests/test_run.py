import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
import run
from score import CASES


def test_only_setup_c_gets_the_checker_and_only_a_lacks_radar():
    made = {s: run.command("wrong-table", s, 9300, "m", 1.0) for s in run.SETUPS}
    system = {s: c[c.index("--system-prompt") + 1] for s, c in made.items()}
    servers = {
        s: json.loads(c[c.index("--mcp-config") + 1])["mcpServers"]
        for s, c in made.items()
    }
    assert system["A"] == system["B"] == run.SYSTEM
    assert system["C"] == run.SYSTEM + "\n\n" + run.checker_rules()
    assert set(servers["A"]) == {"kubectl"}
    assert servers["B"] == servers["C"]
    assert set(servers["B"]) == {"kubectl", "radar"}


def test_the_checker_names_no_case():
    rules = run.checker_rules().lower()
    words = {
        "orders",
        "dynamodb",
        "storefront",
        "memory",
        "oom",
        "table",
        "argo",
        "database",
    }
    words |= {c["namespace"] for c in CASES.values()} | set(CASES)
    assert [w for w in words if w in rules] == []


def test_the_ai_gets_no_cloud_or_cluster_settings(monkeypatch):
    for name in ("AWS_PROFILE", "KUBECONFIG", "GH_TOKEN"):
        monkeypatch.setenv(name, "x")
    assert not {"AWS_PROFILE", "KUBECONFIG", "GH_TOKEN"} & set(run.clean_env("/x"))


def test_reads_a_transcript_and_survives_a_cut_one():
    events = [
        {"type": "system", "subtype": "init", "tools": ["mcp__kubectl__kubectl"]},
        {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "mcp__kubectl__kubectl"}]}},
        {"type": "user", "message": {"content": [{"type": "tool_result", "content": [{"text": "out"}]}]}},
        {"type": "result", "subtype": "success", "total_cost_usd": 0.2, "structured_output": {"status": "x"}},
    ]  # fmt: skip
    text = "\n".join(map(json.dumps, events))
    got = run.read_stream(text)
    assert (got["calls"], got["outputs"], got["cost"]) == (1, ["out"], 0.2)
    assert got["answer"] == {"status": "x"}
    assert (
        run.read_stream(text[: text.index('{"type": "result"') + 9])["answer"] is None
    )
