---
name: worker-visual-design
description: How to code or check a screen from a binding design spec when you cannot see the result. Load for every job that touches a UI (component, page, chart, motion), next to worker-coding.
---

# Visual work without eyes

You cannot see the screen. The controller can, and looks at screenshots after the job. So a UI job is judged by the design spec's numbers, and a screen that passes every test can still be wrong to look at.

## When you code from a design spec

- The design spec (named in INPUTS) is as binding as the rule spec. A number in it is a requirement: size, position, colour, contrast, duration, easing.
- Use its tokens only. Build the main visual element from the data, as real SVG or CSS, never as a fixed image.
- Prove it with geometry: name in the report each key size, position and contrast ratio you calculated, for the empty, the normal and the full case.
- Component libraries supply behaviour (focus, keyboard, dialogs). They never supply the look the spec asks for.
- If something in the spec cannot be built, report PARTIAL and say what. Never replace it silently with the ordinary version: that is the most common failure of this kind of job.

## When you check a UI

After the rule table, add a table "Look and feel": each part of the design spec, the code that carries it (quote), and KEPT, WEAKENED or REPLACED BY DEFAULT. One REPLACED BY DEFAULT fails the check. You judge from the code and the numbers; say so, and never claim that something "looks right".
