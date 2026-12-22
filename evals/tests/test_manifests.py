import re
from pathlib import Path

import pytest

MANIFESTS = sorted((Path(__file__).parents[1] / "manifests").glob("*.yaml"))


@pytest.mark.parametrize("path", MANIFESTS, ids=lambda p: p.name)
def test_every_container_has_a_read_only_filesystem(path):
    text = path.read_text()
    containers = len(re.findall(r"^\s+image: ", text, re.MULTILINE))
    assert text.count("readOnlyRootFilesystem: true") == containers
