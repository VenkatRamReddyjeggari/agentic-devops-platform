import json
from pathlib import Path

ROOT = Path(__file__).parents[1]
TOOL = "mcp__plugin_incident-helper_kubectl__kubectl"


def front_matter(path: Path) -> dict[str, str]:
    block = path.read_text().split("---", 2)[1].strip().splitlines()
    return dict(line.split(": ", 1) for line in block)


def test_the_investigator_has_only_the_read_only_tool():
    assert front_matter(ROOT / "agents/investigator.md")["tools"] == TOOL


def test_the_plugin_files_fit_together():
    manifest = json.loads((ROOT / ".claude-plugin/plugin.json").read_text())
    server = json.loads((ROOT / ".mcp.json").read_text())["mcpServers"]["kubectl"]
    assert manifest["name"] == "incident-helper"
    assert server["args"] == ["${CLAUDE_PLUGIN_ROOT}/k8s_why_mcp.py"]
    market = json.loads((ROOT.parent / ".claude-plugin/marketplace.json").read_text())
    sources = {p["name"]: p["source"] for p in market["plugins"]}
    assert sources["incident-helper"] == "./incident-helper"
