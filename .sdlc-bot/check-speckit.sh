#!/usr/bin/env bash
# Checks that Spec Kit is initialised in the current checkout or worktree (see "Setup" in .sdlc-bot/README.md).
# Prints one line per problem and exits 1; prints nothing and exits 0 when everything is in place.
set -u
cd "${1:-.}" || exit 2
problems=0
for f in .specify/scripts/bash/setup-plan.sh .specify/scripts/bash/check-prerequisites.sh \
         .specify/templates/plan-template.md .claude/skills/speckit-plan/SKILL.md; do
  [ -f "$f" ] || { echo "missing: $f"; problems=1; }
done
if [ ! -f .specify/memory/constitution.md ] || grep -q '\[PROJECT_NAME\]' .specify/memory/constitution.md; then
  echo "constitution missing or not filled in"; problems=1
fi
exit $problems
