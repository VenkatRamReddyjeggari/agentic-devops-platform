# Incident helper: short design

**Status:** approach approved 2026-12-22 (normal login). Plan:
[`../plans/2026-12-22-incident-helper.md`](../plans/2026-12-22-incident-helper.md). Built; see `incident-helper/`.

## Why

Let anyone ask "why is my app broken?" on their own Kubernetes cluster without the AI changing
anything. The checker test showed plain Claude with read-only `kubectl` is as good as the
fancier setups on 12 small cases, so the work is packaging and safety, not cleverness.

## What the user gets

A small Claude Code plugin, `incident-helper`, in this repository's marketplace.
`/incident-helper:why orders are failing` returns: cause, the quoted proof, one suggested fix,
its risk, how to undo it, and how sure it is. "Nothing is wrong" and "I don't know" are valid
answers. The user runs any fix.

## Approaches

| Way | Trade-off | Choice |
|---|---|---|
| Normal login, limits enforced by the tool | Works in a minute; the login itself can do more | **Chosen** |
| Required read-only account | The cluster enforces it; needs an admin, so fewer try it | Optional extra |

## Safety, and what it does not cover

- The investigation runs in a subagent whose only tool is the read-only one: no shell, no files.
- The tool allows only listed commands and listed kinds of object. Secrets are not listed.
- It does not limit what Claude does elsewhere in the user's session, outside `/why`.
- Logs, ConfigMaps and pod settings are sent to Claude and may contain passwords. The plugin
  says so before the user installs it.

## Not in scope

Fixing things, alerts, Slack, Radar, the checker, Windows.
