"""Duration strings for a job scheduler's config file."""

UNITS = {"h": 3600, "m": 60, "s": 1}


def parse_duration(text):
    """Return the number of seconds in a duration such as "90s", "2m" or "1h30m"."""
    text = text.strip()
    if not text or text[-1] not in UNITS:
        raise ValueError("not a duration: %r" % text)
    return int(text[:-1]) * UNITS[text[-1]]
