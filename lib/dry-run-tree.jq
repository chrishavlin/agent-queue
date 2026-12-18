# Draws the graph from lib/dry-run-graph.jq as a tree of branches, for bin/agent-queue --dry-run.
# Each run hangs below the branch it starts from. That is either a branch that exists already,
# drawn as a root, or the branch of an earlier run. Its other open dependencies are listed.

def link: if (.url // "") != "" then " (PR \(.url))" else "" end;

. as $g
| ($g.nodes | map({key: .id, value: .}) | from_entries) as $by_id
| ([$g.nodes[] | select(.kind == "run")] | sort_by(.step)) as $runs
| ([$g.nodes[] | select(.kind == "blocked")] | sort_by(.number)) as $blocked
| def also:
    .id as $id
    | [$g.edges[] | select(.source == $id and .kind == "depends"
                           and $by_id[.target].state != "closed") | .target];
  def line:
    "\(.step). \(.title)\(link)"
    + (if .prio | startswith("medium") then "" else "  [\(.prio)]" end)
    + (also | if length > 0 then "  (also needs \(join(", ")))" else "" end);
  def tree($branch; $prefix):
    [$runs[] | select(.base == $branch)] as $kids
    | range(0; $kids | length) as $i
    | ($i == ($kids | length) - 1) as $last
    | ($prefix + (if $last then "└─ " else "├─ " end) + ($kids[$i] | line)),
      tree($kids[$i].branch; $prefix + (if $last then "   " else "│  " end));
($runs | map(.branch)) as $made
| (reduce ($runs[].base | select(. as $b | $made | index($b) | not)) as $b
    ([]; if any(.[]; . == $b) then . else . + [$b] end)) as $roots
| "Plan: \($runs | length) to run, \($blocked | length) blocked",
  "",
  ($roots[] as $b
   | ($b + (first($g.nodes[] | select(.branch == $b and .kind == "dependency")) // {} | {url: .pr_url} | link)),
     tree($b; "")),
  (if ($blocked | length) > 0
   then "", "Blocked:", ($blocked[] | "✗ \(.title)\(link): \(.reason)")
   else empty end)
