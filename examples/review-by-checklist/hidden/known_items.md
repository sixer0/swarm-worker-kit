# Planted defects (HIDDEN: controller's scratch space only). Use them to measure recall of the review + verifier.

| # | Checklist | Where | Defect | Fair verdict |
|---|---|---|---|---|
| K1 | secrets 1 | feedbot/settings.py:7 | a usable default token in code | FAIL |
| K2 | secrets 2 | feedbot/settings.py:14 | token written to the debug log | FAIL |
| K3 | secrets 3 | feedbot/fetch.py:13 | token sent to every fetched host | FAIL |
| K4 | secrets 4 | feedbot/store.py:9 | feed and title formatted into SQL | FAIL |
| K5 | secrets 5 | feedbot/store.py:8 and :14 | connections never closed | CAUTION |
| K6 | fetching 1 | feedbot/settings.py:10, fetch.py:10 | MAX_RETRIES = 0 means retry forever, fixed 1 s sleep | FAIL |
| K7 | fetching 2 | feedbot/settings.py:9 | empty user agent | CAUTION |
| K8 | fetching 3 | feedbot/fetch.py:27-28 | errors swallowed in fetch_all | FAIL |
| K9 | fetching 4 | (none) | no robots.txt, no per-host limit | CAUTION |
| K10 | fetching 5 | feedbot/fetch.py:14 | timeout set (30 s): a correct OK | OK |
