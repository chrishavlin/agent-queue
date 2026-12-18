# Draws the plan of a dry run as a tree of branches, for bin/agent-queue --dry-run.
# Input: {runs: [run], blocked: [{title, url, reason}]}, runs in run order, each
#   {title, url, prio, branch, base, base_url, also}
# `url` is the issue's link, `base` the branch the run starts from, `base_url` the link to the
# open PR that owns it ("" for none or for a branch made earlier in the run), and `also` the
# other open issues it depends on, whose work its base already contains.
# A base is either a branch that exists already or the branch of an earlier run, so the
# existing ones are the roots and every run hangs below its base.

def link: if (.url // "") != "" then " (PR \(.url))" else "" end;

def line($step):
  "\($step). \(.title)\(link)"
  + (if .prio | startswith("medium") then "" else "  [\(.prio)]" end)
  + (if (.also | length) > 0 then "  (also needs \(.also | map("#\(.)") | join(", ")))" else "" end);

def tree($runs; $branch; $prefix):
  [$runs | to_entries[] | select(.value.base == $branch)] as $kids
  | range(0; $kids | length) as $i
  | ($i == ($kids | length) - 1) as $last
  | ($prefix + (if $last then "└─ " else "├─ " end) + ($kids[$i].value | line($kids[$i].key + 1))),
    tree($runs; $kids[$i].value.branch; $prefix + (if $last then "   " else "│  " end));

.runs as $runs
| .blocked as $blocked
| ($runs | map(.branch)) as $made
| ([$runs[] | select(.base as $b | $made | index($b) | not) | {base, base_url}]
   | reduce .[] as $r ([]; if any(.[]; .base == $r.base) then . else . + [$r] end)) as $roots
| "Plan: \($runs | length) to run, \($blocked | length) blocked",
  "",
  ($roots[] | (.base + ({url: .base_url} | link)), tree($runs; .base; "")),
  (if ($blocked | length) > 0 then "", "Blocked:", ($blocked[] | "✗ \(.title)\(link): \(.reason)") else empty end)
