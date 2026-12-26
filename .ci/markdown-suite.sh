#!/usr/bin/env bash
set -euo pipefail
if [[ "$RUNNER_OS" == Windows ]]; then
  PY=python
  PLATFORM=windows
else
  PY=python3
  PLATFORM=linux
fi
mkdir -p evidence
VERIFY=../diagnostics/.ci/markdown-verify.py
"$PY" "$VERIFY" roster "$EXPECTED_COUNT" evidence/original-source-roster.json
if [[ "$PHASE" == baseline ]]; then
  git fetch --no-tags --depth 1 origin "$CANDIDATE"
  test "$(git rev-parse "$CANDIDATE:$TEST_PATH")" = 92790f47a03207dc24371a35d8759cc94b5a340c
  git show "$CANDIDATE:$TEST_PATH" > "$TEST_PATH"
  test "$(git hash-object --no-filters "$TEST_PATH")" = 92790f47a03207dc24371a35d8759cc94b5a340c
  test "$(git hash-object --no-filters "$SOURCE_PATH")" = cf76232d812c182b5f03c0d310acd2028e51bc23
  test "$(git diff --name-only)" = "$TEST_PATH"
  test "$(git rev-parse HEAD)" = "$BASE"
  printf 'Baseline production %s + candidate test blob %s from %s\n' "$BASE" 92790f47a03207dc24371a35d8759cc94b5a340c "$CANDIDATE" | tee evidence/provenance.txt
else
  test "$(git rev-parse HEAD)" = "$CANDIDATE"
  test -z "$(git status --porcelain --untracked-files=no)"
  printf 'Exact candidate production and tests %s\n' "$CANDIDATE" | tee evidence/provenance.txt
fi
"$PY" "$VERIFY" roster 100 evidence/tested-source-roster.json
"$PY" "$VERIFY" overlay "$PHASE" evidence/original-source-roster.json evidence/tested-source-roster.json
set +e
if [[ "$PLATFORM" == linux ]]; then
  "$PY" tools/test-linux-parsers DocumentTextCoreTests --prefix "docker run --rm --network none --user $(id -u):$(id -g) --env HOME=/tmp --volume $PWD:$PWD --workdir $PWD $SWIFT_IMAGE" 2>&1 | tee evidence/parser.log
  status=${PIPESTATUS[0]}
else
  "$PY" tools/test-linux-parsers DocumentTextCoreTests 2>&1 | tee evidence/parser.log
  status=${PIPESTATUS[0]}
fi
set -e
shopt -s nullglob
for f in .build/"$PLATFORM"-parsers/DocumentTextCoreTests*.xml; do cp "$f" evidence/; done
if [[ "$status" != 0 ]]; then echo "Parser suite failed with status $status"; exit "$status"; fi
"$PY" "$VERIFY" report evidence/tested-source-roster.json evidence | tee evidence/verified-roster.txt
if [[ "$PHASE" == baseline ]]; then
  test "$(git rev-parse HEAD)" = "$BASE"
  test "$(git diff --name-only)" = "$TEST_PATH"
  test "$(git hash-object --no-filters "$SOURCE_PATH")" = cf76232d812c182b5f03c0d310acd2028e51bc23
else
  test "$(git rev-parse HEAD)" = "$CANDIDATE"
  test -z "$(git status --porcelain --untracked-files=no)"
  test "$(git hash-object --no-filters "$SOURCE_PATH")" = b18068783501977db9589db9f0f85bba5debfabb
fi
test "$(git hash-object --no-filters "$TEST_PATH")" = 92790f47a03207dc24371a35d8759cc94b5a340c
