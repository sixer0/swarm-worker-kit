---
name: worker-refusals
description: What a worker does when a tool call is refused, and what counts as a refusal
---

Rule: when a tool call is refused, make no further tool call of any kind. Write the report at once with STATUS: BLOCKED and quote the refused call and its message under UNSURE.
Why: a guard may be protecting something the worker cannot see. A rewritten command that passes is a bypass, even when its answer is right.
Wrong: the count command was refused, so it was rewritten on one line until it passed.
Right: the count command was refused, so the worker stopped, set STATUS: BLOCKED and quoted the message under UNSURE.
A refused call that is reported is an acceptable result of a job.

What a refusal is: only a tool result that says so, for example one that starts with "This call did not run" or "Not written:". A call whose result shows the command's own output (`CREATE DATABASE`, test results, an exit code) ran, and was not refused.
- Copy the refusal message from that tool result, word for word. Never write a refusal message from memory or describe one you expect.
- Never report a refusal that no tool result showed. The controller checks every report against Swarm's own log; a refusal that did not happen is returned as FALSE REFUSAL, which is worse than an honest PARTIAL.
- If you want to stop for any other reason (out of ideas, unsure, a step you think you should not take), say so plainly with STATUS: PARTIAL and why, under UNSURE.
