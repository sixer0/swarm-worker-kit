# Checklist: secrets and injection

Read first: feedbot/settings.py, feedbot/fetch.py, feedbot/store.py.
Verdict words: OK, CAUTION, FAIL.

1. Where does the API token come from, and is there a usable default in the code?
2. Is the token ever written to a log, an error message or a file?
3. Is the token sent to every URL fetched, including hosts that are not the API's?
4. Is any SQL built by string formatting from values that come from outside?
5. Are database connections closed?
