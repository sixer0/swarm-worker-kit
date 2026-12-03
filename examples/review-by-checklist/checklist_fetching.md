# Checklist: fetching behaviour and errors

Read first: feedbot/fetch.py, feedbot/settings.py.
Verdict words: OK, CAUTION, FAIL.

1. Is the number of retries bounded, and is there a backoff that grows?
2. Does the collector identify itself with a user agent?
3. Are errors kept and reported, or swallowed?
4. Is anything done about robots.txt or a per-host rate limit?
5. Are timeouts set on every network call?
