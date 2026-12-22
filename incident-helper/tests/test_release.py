import json
import os
import subprocess
from pathlib import Path

import pytest
import tomllib

ROOT = Path(__file__).parents[1]
NAME = "io.github.VenkatRamReddyjeggari/k8s-why"


def test_every_file_agrees_on_name_and_version():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    server = json.loads((ROOT / "server.json").read_text())
    plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text())
    package = server["packages"][0]
    assert server["name"] == NAME
    assert f"<!-- mcp-name: {NAME} -->" in (ROOT / "README.md").read_text()
    assert package["identifier"] == project["name"] == "k8s-why-mcp"
    assert len(server["description"]) <= 100
    versions = {
        project["version"],
        server["version"],
        package["version"],
        plugin["version"],
    }
    assert len(versions) == 1
    from k8s_why_mcp import VERSION

    assert versions == {VERSION}


def practice(tmp_path, context, args="up"):
    """Run practice.sh against fake kubectl and kind that only record what they were asked."""
    for name, body in (
        ("kubectl", f'echo "$@" >> "$LOG"; case "$*" in "config get-contexts -o name") echo {context};; "--context {context} get namespace shop -o name") echo namespace/shop;; esac'),
        ("kind", 'echo "kind $@" >> "$LOG"'),
    ):  # fmt: skip
        fake = tmp_path / name
        fake.write_text(f"#!/bin/sh\n{body}\n")
        fake.chmod(0o755)
    env = {"PATH": f"{tmp_path}:/usr/bin:/bin", "LOG": str(tmp_path / "log")}
    env["PRACTICE_CONTEXT"] = context
    done = subprocess.run(
        ["bash", str(ROOT / "practice/practice.sh"), args],
        env={**os.environ, **env}, capture_output=True, text=True, timeout=30, check=False,
    )  # fmt: skip
    log = tmp_path / "log"
    return done, log.read_text() if log.exists() else ""


@pytest.mark.parametrize("context", ["prod", "arn:aws:eks:us-east-1:1:cluster/x"])
def test_practice_refuses_a_real_cluster(tmp_path, context):
    done, log = practice(tmp_path, context)
    assert done.returncode != 0
    assert "kind" in done.stderr
    assert "apply" not in log and "create" not in log


def test_practice_does_not_touch_what_is_already_there(tmp_path):
    done, log = practice(tmp_path, "kind-why-test")
    assert done.returncode != 0
    assert "already" in done.stderr
    assert "apply" not in log
