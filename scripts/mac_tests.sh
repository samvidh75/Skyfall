#!/bin/bash
# Run the app's Swift tests. When they are still running after LIMIT seconds,
# print what the test process is waiting for, then fail.
#   scripts/mac_tests.sh [package path] [limit in seconds] [more arguments for swift test]
set -u
package=${1:-app}
limit=${2:-240}
shift $(($# > 2 ? 2 : $#))
swift test --package-path "$package" "$@" &
tests=$!
for ((i = 0; i < limit; i++)); do
  kill -0 "$tests" 2>/dev/null || { wait "$tests"; exit $?; }
  sleep 1
done
echo "::error::The tests hang after ${limit} s. The main thread is at:"
for pid in $(pgrep -f 'swiftpm-testing-helper|xctest' || true); do
  sample "$pid" 2 -mayDie 2>/dev/null | sed -n '/^Call graph/,/^Total number/p' | head -150
  kill -9 "$pid"
done
kill "$tests" 2>/dev/null
exit 1
