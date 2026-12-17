# Shared by lib/queue-order.jq and bin/agent-queue. Input: an issue object with a `body`.
# Outputs the sorted issue numbers on its "Depends on" lines. A line may be indented, be a
# list or task-list item, and have the phrase in bold or italics.
def depends_on:
  [ (.body // "") | split("\n")[]
    | select(test("^\\s*(?:[-*+]\\s+(?:\\[[ x]\\]\\s+)?)?[*_]{0,3}depends on"; "i"))
    | scan("#[0-9]+") | ltrimstr("#") | tonumber ]
  | unique;
