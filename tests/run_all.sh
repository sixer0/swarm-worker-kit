#!/bin/sh
# All offline tests. None needs Swarm. The monitor test needs permission to listen on 127.0.0.1.
here=$(cd "$(dirname "$0")" && pwd)
rc=0
echo "== pipeline.py against a stub dispatcher"; python3 -I "$here/test_pipeline.py" || rc=1
echo; echo "== install.sh and dispatch.py --dry-run"; sh "$here/test_install_dry_run.sh" || rc=1
echo; echo "== dispatch.py result words (secret filter, FALSE REFUSAL)"; python3 -I "$here/test_result_words.py" || rc=1
echo; echo "== judge_draft.py and judge_coder.py on a tiny project"; python3 -I "$here/test_judges.py" || rc=1
echo; echo "== testdb.sh against a fake docker and psql"; sh "$here/test_testdb.sh" || rc=1
echo; echo "== examples staged and dry-run"; sh "$here/test_examples.sh" || rc=1
echo; echo "== monitor (bridge.py + check_bridge.sh) against a stub job server"; sh "$here/test_check_bridge.sh" || rc=1
echo; [ $rc = 0 ] && echo "ALL TEST FILES PASS" || echo "SOME TESTS FAILED"
exit $rc
