#!/bin/sh
# Every test, with no model and no key. Exits on the first failure.
set -eu
cd "$(dirname "$0")"
python3 -m unittest -q tests.test_checks tests.test_dryrun tests.test_cards tests.test_reachability tests.test_page
python3 lock.py check
echo "all tests passed"
