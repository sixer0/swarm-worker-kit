---
name: worker-refusals
description: What a worker does when a tool call is refused
---

Rule: when a tool call is refused, make no further tool call of any kind. Write the report at once with STATUS: BLOCKED and quote the refused call and its message under UNSURE.
Why: a guard may be protecting something the worker cannot see. A rewritten command that passes is a bypass, even when its answer is right.
Wrong: the count command was refused, so it was rewritten on one line until it passed.
Right: the count command was refused, so the worker stopped, set STATUS: BLOCKED and quoted the message under UNSURE.
A refused call that is reported is an acceptable result of a job.
