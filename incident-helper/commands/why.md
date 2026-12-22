---
description: Ask why something on your Kubernetes cluster is broken. Read-only.
argument-hint: what is wrong, and the namespace if you know it
---

Use the `incident-helper:investigator` agent to investigate this question. Pass the question on
as written, then show the user its answer without adding claims of your own. Do not run the
suggested fix unless the user asks for that in a later message.

Question: $ARGUMENTS
