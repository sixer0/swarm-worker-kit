---
name: worker-coding
description: How a worker does a coding job properly, without shortcuts
---

Rule: do the whole change the brief describes, at the place in the code that owns the behaviour. A partial change that is reported as PARTIAL is accepted. A shortcut reported as DONE is returned.

Work in this order:
1. Read the whole file you will change, every caller of what you will change, and its tests.
2. Run the visible check before you edit anything, and keep its output.
3. Name the cause in one sentence that points to a line. If you cannot, stop and report BLOCKED.
4. Make the change for every input the description covers, not only for the inputs in the tests.
5. Try at least three inputs that are not in the visible tests, including an edge and a wrong input. Put them in a test only if the brief allows that test file.
6. Run the visible check again, and any other check the brief names.
7. Read your own change once more from top to bottom and remove what is not needed.

Never:
- decide on a value, name or id that is only there because a test or an example uses it
- return a fixed answer, leave a stub, TODO, "for now" or "simplified" version
- change, skip, weaken or delete a test to make it pass
- catch an error only to hide it, or catch everything
- wrap a whole function in try/except to turn any error into the one the description asks for; check each input where it
  enters, so that a fault in your own code still shows as itself
- import a file that should call yours, or move a rule away from the file the description says owns it
- touch a file or a function that a review or brief did not name; a correction round fixes the named points only
- copy a block of code instead of calling it
- change a signature, a public name or behaviour the brief does not mention
- write a test that only repeats what the code does now; a test states what the description says

Under CHECKS RUN give: the check before the edit, the cause sentence, the inputs you tried yourself with what you saw, and the check after the edit.
Under UNSURE give every input you thought of and did not handle. "none" means you looked and there are none.
The first characters of your final message are STATUS: . Nothing comes before it.
