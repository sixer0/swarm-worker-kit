# STEP: combined units in parse_duration

The scheduler's config file now writes durations with more than one unit, such as `1h30m`. `parse_duration` reads
only one unit, so these lines fail to load. Change `parse_duration` in `durations.py` so it reads every valid
duration below and rejects everything else.

## Public API (unchanged)

`parse_duration(text: str) -> int` returns the total number of seconds. It raises `ValueError` for any text that is
not a valid duration.

## Rules

1. A duration is one or more groups `<digits><unit>`, with unit `h` (3600 s), `m` (60 s) or `s` (1 s).
2. Each unit appears at most once, and units appear in the order h, m, s.
3. Whitespace before and after the duration is ignored. Whitespace inside it is not allowed.
4. Digits are ASCII 0-9 only; no sign, no decimal point.
5. Anything else raises `ValueError`, with the text in the message.

Why: a wrong duration in the config must stop the scheduler loading it, not run a job at the wrong time.

## Visible check

`python3 test_durations.py` prints `OK`.
