# Builds the plan of a dry run as a networkx node-link graph, for bin/agent-queue --dry-run.
# Input:
#   base_branch  the branch unstacked runs start from
#   runs         in run order: {number, prio, branch, base, base_issue, also, closed}, where
#                base_issue is the dependency whose branch is `base` (null for base_branch),
#                also the other open dependencies and closed the closed ones
#   blocked      {number, reason, waits, closed}, waits being the dependencies behind reason
#   issues       number -> {number, title, url, state?}, for ready issues and dependencies
#   dep_prs      number -> open PR, for dependencies that had a PR before this run
#   prs          the open PRs: {number, url, headRefName}
# Output: {version: 1, directed, multigraph, graph, nodes, edges}. Node ids are "#N", and the
# base branch's id is its name. Edges point from an issue to what it depends on, with kind
# "base" (the branch it starts from), "depends" (its other dependencies) or "waits" (from a
# blocked issue to the dependencies holding it back).

def id: "#\(.)";

. as $in
| def info($n): ($in.issues[$n | tostring] // {}) | {title: (.title // "#\($n)"), url: (.url // "")};
  def pr($n): first($in.prs[] | select(.number == $n)) // {url: "", headRefName: ""};
  def dependency($n):
    $in.dep_prs[$n | tostring] as $pr
    | {id: ($n | id), kind: "dependency", number: $n} + info($n)
    + if $pr then {state: "open PR", pr: $pr, pr_url: pr($pr).url, branch: pr($pr).headRefName}
      else {state: (($in.issues[$n | tostring].state // "open") | ascii_downcase)} end;

($in.runs | to_entries | map(
  .value as $r
  | {id: ($r.number | id), kind: "run", number: $r.number, step: (.key + 1)} + info($r.number)
  + {prio: $r.prio, branch: $r.branch, base: $r.base})) as $runs
| ($in.blocked | sort_by(.number)
   | map({id: (.number | id), kind: "blocked", number} + info(.number) + {reason})) as $blocked
| ([$in.runs[]
    | (.number | id) as $s
    | {source: $s, target: (if .base_issue then .base_issue | id else $in.base_branch end),
       kind: "base"},
      ((.also + .closed)[] | {source: $s, target: id, kind: "depends"})]
   + [$in.blocked[]
      | (.number | id) as $s
      | (.waits[] | {source: $s, target: id, kind: "waits"}),
        (.closed[] | {source: $s, target: id, kind: "depends"})]) as $edges
| ($runs + $blocked | map(.id)) as $known
| ([$edges[].target | select(. as $t | $known | index($t) | not)] | unique) as $others
| {
    version: 1,
    directed: true,
    multigraph: false,
    graph: {base_branch: $in.base_branch},
    nodes: ($runs + $blocked + [$others[]
      | if . == $in.base_branch then {id: ., kind: "branch", title: ., url: "", branch: .}
        else ltrimstr("#") | tonumber | dependency(.) end]),
    edges: $edges
  }
