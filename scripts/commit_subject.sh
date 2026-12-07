#!/usr/bin/env bash
# The Conventional Commit subject rule (CLAUDE.md「Commit 訊息」), shared by the local commit-msg hook
# (.pre-commit-config.yaml) and CI (.github/workflows/test.yml) so the two can't disagree.
#   commit_subject.sh FILE          commit-msg hook: check the first line of the message file
#   commit_subject.sh --regex       print the rule (CI reads it from here)
set -euo pipefail
RE='^(feat|fix|docs|test|ci|refactor|chore)(\([a-z0-9_./-]+\))?!?: .+'

if [ "${1:-}" = --regex ]; then
  printf '%s\n' "$RE"
  exit 0
fi

subject=$(head -n1 "$1")
case "$subject" in
  "Merge "*|"Revert "*|"fixup! "*|"squash! "*|"amend! "*) exit 0 ;;   # CI checks with --no-merges; fixups get squashed
esac
if ! printf '%s\n' "$subject" | grep -Eq "$RE"; then
  echo "Commit subject is not a Conventional Commit: $subject"
  echo "Expected: 類型(範圍): 說明 — types feat|fix|docs|test|ci|refactor|chore; scope [a-z0-9_./-], no commas or spaces"
  exit 1
fi
