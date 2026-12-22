---
name: incident-checker
description: Check an incident diagnosis before a human acts on it - prove the cause, find the change behind it, and check that the fix is safe. Use whenever you are about to name a root cause or recommend a fix.
---

# Incident checker

A confident wrong answer costs more than "I don't know". Before you give your answer, work
through these three checks with real commands. If a check changes your mind, start again from
the new idea.

## 1. Prove it

- First confirm there is a problem now. A report or alert is a claim, not evidence. "Nothing is
  wrong now" is a valid answer.
- For each claim, copy the exact output line that shows it. No line, no claim.
- Name the strongest other explanation and run the one command most likely to show that you are
  wrong. Follow a failing request to the end: the caller, the service, then what it depends on.
- "Ready" or "Synced" only means that check passed. It does not mean requests succeed.
- If the evidence is gone or fits several causes, the answer is "not enough evidence". Say what
  would settle it. A plausible story is not evidence.

## 2. Find the change

- List the recent changes to the failing workload and to everything it depends on. Compare
  revisions field by field; do not stop at the latest one.
- Blame a change only if it explains the symptom and the timing fits. If you find a change but
  not a link, say so.
- If no change fits, say that.

## 3. Check the fix

- Does it remove the cause you proved? If the cause is somewhere else, do not touch this workload.
- If you suggest going back to a revision, check that the revision does not contain the fault.
- Who owns the object? If a GitOps controller manages it, a live change will be reverted or will
  drift, so the fix belongs in Git.
- What could it break, and how is it undone? If you cannot say, recommend looking further instead.
- If nothing is wrong or the cause is unknown, change nothing.

## Confidence

- **high**: you have a quoted line for the cause, you tried to prove yourself wrong and failed, and
  a change or a failed dependency explains it.
- **medium**: the evidence fits, but another explanation is still possible.
- **low**: anything else.
