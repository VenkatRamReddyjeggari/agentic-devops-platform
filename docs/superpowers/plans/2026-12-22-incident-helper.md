# Incident Helper Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Claude Code plugin that answers "why is my app broken?" using read-only `kubectl`.

**Architecture:** A standard-library MCP server exposes one `kubectl` tool with allow-lists. A
subagent limited to that tool investigates; the `why` command hands it the user's question.

**Tech Stack:** Python 3 standard library, `kubectl`, Claude Code plugin files, pytest.

**Spec:** [`../specs/2026-12-22-incident-helper-design.md`](../specs/2026-12-22-incident-helper-design.md)

## Global Constraints

- Everything lives in `incident-helper/`; it imports nothing from `evals/`, which stays frozen.
- Uses the user's normal kubeconfig and current context.
- No `exec`, `apply`, `delete`, `edit`, `scale`, `--raw`, `--kubeconfig`, `--context`, ever.
- Mac and Linux. No pip packages at run time.

## Review Focus

- Secrets asked for in disguise (`pods,secrets`, `secret/x`, `Secrets`, `secrets.v1.`): refused.
- A login that runs a helper program (EKS uses `aws`): it still works, so `HOME`, `AWS_*` and
  `KUBECONFIG` reach `kubectl`.
- No cluster or an expired login: the answer says so plainly and does not guess.
- Very large output: cut at 30,000 characters, with a note.
- Text in a log that gives orders: treated as data.

---

### Task 1: The read-only tool

**Files:**
- Create: `incident-helper/server.py` (start from `evals/kubectl_mcp.py`)
- Test: `incident-helper/tests/test_server.py`

**Interfaces:**
- Produces: MCP server `kubectl` with tool `kubectl(args: list[str])`; `refusal(args) -> str | None`.

- [ ] **Step 1: Write failing tests.** Keep the eval wrapper's allow and refuse cases. Add:
  refuses `get secrets`, `get secret/x -o yaml`, `get pods,secrets`, `get Secrets`,
  `get secrets.v1.`, `describe secret x`, `get -n a secrets`, `get somethingnew`; allows
  `get pods`, `get deploy/x`, `get all`, `get applications.argoproj.io`, `logs x`,
  `rollout history deploy/x`; `HOME`, `AWS_PROFILE` and `KUBECONFIG` reach a fake `kubectl`;
  every output starts with `context: <name>`.
- [ ] **Step 2:** `pytest -q incident-helper/tests` fails.
- [ ] **Step 3: Implement.** For `get`, `describe` and `rollout`, every resource type (split on
  `,` and `/`, lower-cased, group suffix allowed only for listed pairs) must be in an
  allow-list: the kinds in `evals/manifests/reader.yaml`, plus nodes, namespaces and their
  short names. `top` takes pods or nodes. Pass the parent environment through. Keep the
  25-second timeout and 30,000-character cut.
- [ ] **Step 4:** Tests pass; `ruff check incident-helper` is clean.
- [ ] **Step 5:** Commit `feat(helper): add read-only kubectl tool`.

### Task 2: The plugin

**Files:**
- Create: `incident-helper/.claude-plugin/plugin.json`, `incident-helper/.mcp.json`
  (`python3 ${CLAUDE_PLUGIN_ROOT}/server.py`), `incident-helper/agents/investigator.md`,
  `incident-helper/commands/why.md`
- Modify: `.claude-plugin/marketplace.json` (add `incident-helper`)
- Test: `incident-helper/tests/test_plugin.py`

**Interfaces:**
- Consumes: the `kubectl` tool from Task 1.
- Produces: `/incident-helper:why <question>`.

- [ ] **Step 1: Write failing tests:** every JSON file parses; `investigator.md` lists exactly
  one tool; the marketplace source path exists.
- [ ] **Step 2:** Write the files. The investigator's instructions: the system text from
  `evals/run.py`, and the answer headings Cause, Proof, Fix, Risk, Undo, How sure.
- [ ] **Step 3:** Install from the local checkout and check the real tool name the plugin gets.
  In a transcript, confirm the investigator was offered only that tool. **If it is offered
  anything else, stop and redesign.**
- [ ] **Step 4:** `claude plugin validate incident-helper` and the tests pass.
- [ ] **Step 5:** Commit `feat(helper): package as a Claude Code plugin`.

### Task 3: Try it for real, then document

**Files:**
- Create: `incident-helper/README.md`
- Modify: `README.md`, `Makefile` (`check` runs the helper tests)

- [ ] **Step 1:** On a test cluster, with the **admin** login, run `why` on `wrong-table`,
  `restart-database` and `false-alarm` (about $1). Right cause or "nothing wrong" each time,
  no change to the cluster, and asking it to show a Secret is refused.
- [ ] **Step 2:** README, first screen: what is sent to Claude, the two install commands, one
  example, the limits from the spec, and the optional read-only account.
- [ ] **Step 3:** `make check`; report any part that cannot run here.
- [ ] **Step 4:** Commit `docs(helper): add install guide`.
