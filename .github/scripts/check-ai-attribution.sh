#!/usr/bin/env bash
# D-M3-17 (CLAUDE.md §10): fail if any commit in the PR, or the PR title/body, carries AI
# attribution. Used by the `no-ai-attribution` job in repo.yml; can also be run locally:
#   BASE_SHA=$(git merge-base origin/dev HEAD) HEAD_SHA=HEAD bash .github/scripts/check-ai-attribution.sh
set -euo pipefail

PATTERN='co-authored-by:.*(claude|anthropic|openai|chatgpt|copilot|cursor|gemini|antigravity|codex|devin|\[bot\])|noreply@anthropic\.com|generated (with|by) .*(claude|cursor|copilot|gemini|antigravity|ai\b)|🤖 generated|claude-session:|claude\.ai/code'

fail=0
while IFS= read -r sha; do
  [ -z "$sha" ] && continue
  hits="$(git log -1 --format=%B "$sha" | grep -inE "$PATTERN" || true)"
  if [ -n "$hits" ]; then
    echo "::error::Commit $(git log -1 --format='%h %s' "$sha") contains AI attribution:"
    echo "$hits"
    fail=1
  fi
done < <(git rev-list "${BASE_SHA}..${HEAD_SHA}")

pr_hits="$(printf '%s\n%s\n' "${PR_TITLE:-}" "${PR_BODY:-}" | grep -inE "$PATTERN" || true)"
if [ -n "$pr_hits" ]; then
  echo "::error::The PR title/body contains AI attribution:"
  echo "$pr_hits"
  fail=1
fi

if [ "$fail" -ne 0 ]; then
  echo "Remove the trailer/footer (CLAUDE.md §10, D-M3-17): reword the commit(s) on your branch and edit the PR text."
  exit 1
fi
echo "No AI attribution found in $(git rev-list --count "${BASE_SHA}..${HEAD_SHA}") commit(s) or the PR text."
