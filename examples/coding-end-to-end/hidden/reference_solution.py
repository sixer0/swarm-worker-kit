"""A reference implementation, to test the hidden test (it must pass on this and fail on the original)."""
import re

UNITS = {"h": 3600, "m": 60, "s": 1}
_FORM = re.compile(r"(?:([0-9]+)h)?(?:([0-9]+)m)?(?:([0-9]+)s)?")


def parse_duration(text):
    """Return the number of seconds in a duration such as "90s", "2m" or "1h30m"."""
    body = text.strip()
    m = _FORM.fullmatch(body)
    if not body or not m:
        raise ValueError("not a duration: %r" % text)
    h, mi, s = (int(g) if g else 0 for g in m.groups())
    return h * 3600 + mi * 60 + s
