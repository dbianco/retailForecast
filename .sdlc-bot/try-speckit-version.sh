#!/usr/bin/env bash
# Rehearses a Spec Kit version in throwaway clones, without touching this checkout or the installed `specify`.
#   .sdlc-bot/try-speckit-version.sh [candidate-version]     (no argument = the latest on the index)
# It clones the committed HEAD twice, runs `specify init` in one with the last verified version (the file
# .sdlc-bot/speckit-verified-version) and in the other with the candidate, then reports what changed.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
baseline=$(tr -d '[:space:]' < "$root/.sdlc-bot/speckit-verified-version")
spec() { uvx --from "specify-cli${1:+==$1}" specify "${@:2}"; }
candidate=${1:-$(spec "" --version | awk '{print $2}')}
work=$(mktemp -d)
init=(init --here --force --integration claude --script sh --ignore-agent-tools --non-interactive)
echo "baseline $baseline, candidate $candidate, work folder $work"
for kind in baseline candidate; do
  v=$baseline; [ "$kind" = candidate ] && v=$candidate
  git clone -q "$root" "$work/$kind"
  (cd "$work/$kind" && spec "$v" "${init[@]}" >/dev/null 2>&1) || { echo "FAIL: init with $v did not finish"; exit 1; }
done
status=0
echo "== files that differ between the two generated sets (templates, scripts, skills):"
# the install timestamps change on every run, so they are ignored; the manifests and init-options only repeat the version
if diff -rq -I '"installed_at"' -I '"updated_at"' -x feature.json -x '*.manifest.json' -x init-options.json \
     "$work/baseline/.specify" "$work/candidate/.specify" ; then :; else status=1; fi
diff -rq "$work/baseline/.claude/skills" "$work/candidate/.claude/skills" || status=1
[ $status -eq 0 ] && echo "(none)"
echo "== checks on the candidate clone:"
bash "$root/.sdlc-bot/check-speckit.sh" "$work/candidate" && echo "check-speckit.sh: ok" || status=1
[ -z "$(git -C "$work/candidate" status --short)" ] && echo "git status: clean (generated files ignored)" || { echo "git status: NOT clean"; git -C "$work/candidate" status --short; status=1; }
cmp -s "$root/.specify/memory/constitution.md" "$work/candidate/.specify/memory/constitution.md" \
  && echo "constitution: unchanged by init" || { echo "constitution: CHANGED by init"; status=1; }
echo
echo "Review the diff above with: diff -r $work/baseline/.claude/skills $work/candidate/.claude/skills"
echo "Then run one throwaway feature through the doc pipeline in $work/candidate (steps in .sdlc-bot/README.md, 'Upgrading Spec Kit')."
echo "If it all works, write $candidate in .sdlc-bot/speckit-verified-version and update the README line."
exit $status
