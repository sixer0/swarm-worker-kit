"""Visible test. Run: python3 test_durations.py  (prints OK or raises)."""
from durations import parse_duration


def raises(text):
    try:
        parse_duration(text)
    except ValueError:
        return True
    return False


assert parse_duration("90s") == 90
assert parse_duration("2m") == 120
assert parse_duration("1h30m") == 5400
assert raises("")
print("OK")
