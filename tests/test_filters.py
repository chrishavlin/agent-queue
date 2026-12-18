"""Tests for the jq filters in `lib/`."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

LIB = Path(__file__).resolve().parent.parent / "lib"
HIGH = "agents: priority high"
LOW = "agents: priority low"

pytestmark = pytest.mark.skipif(shutil.which("jq") is None, reason="jq not installed")


def run_jq(filter_name: str, text: str, *args: str) -> str:
    result = subprocess.run(
        ["jq", "-L", str(LIB), *args, "-f", str(LIB / filter_name)],
        input=text,
        capture_output=True,
        encoding="utf-8",
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout


def run_allowlist(filter_name: str, data: Any) -> Any:
    allowed = ("--argjson", "allowed", '["chrishavlin"]')
    return json.loads(run_jq(filter_name, json.dumps(data), *allowed))


def issue(
    number: int,
    *labels: str,
    body: str = "",
    author: dict[str, str] | None = None,
) -> dict[str, Any]:
    return {
        "number": number,
        "title": f"t{number}",
        "body": body,
        "labels": [{"name": name} for name in labels],
        "author": author,
    }


def order(issues: list[dict[str, Any]]) -> list[tuple[int, str, str]]:
    """Rows of (number, priority, issue the priority came from), in run order."""
    out = run_jq("queue-order.jq", json.dumps(issues), "-r")
    rows = [line.split("\t") for line in out.splitlines()]
    return [(int(number), prio, source) for number, prio, source, _ in rows]


def numbers(issues: list[dict[str, Any]]) -> list[int]:
    return [row[0] for row in order(issues)]


ME = {"login": "chrishavlin"}
STRANGER = {"login": "stranger"}


def test_order_by_number_without_priority() -> None:
    assert numbers([issue(5), issue(2), issue(9)]) == [2, 5, 9]


def test_order_high_medium_low_then_number() -> None:
    issues = [
        issue(1, LOW),
        issue(2),
        issue(3, HIGH),
        issue(4, LOW),
        issue(5, HIGH),
        issue(6),
    ]
    assert numbers(issues) == [3, 5, 2, 6, 1, 4]


def test_both_priority_labels_count_as_high() -> None:
    assert numbers([issue(1), issue(2, LOW, HIGH)]) == [2, 1]


def test_dependency_inherits_priority_and_reports_source() -> None:
    issues = [
        issue(10),
        issue(20, LOW),
        issue(30, HIGH, body="Intro\n  Depends on #20"),
    ]
    assert order(issues) == [(20, "high", "30"), (30, "high", ""), (10, "medium", "")]


def test_priority_carries_along_a_chain() -> None:
    rows = order(
        [
            issue(1, LOW),
            issue(2),
            issue(3, LOW, body="depends on #1"),
            issue(4, HIGH, body="Depends on #3"),
            issue(5, LOW, body="DEPENDS ON #4, #3"),
        ]
    )
    assert [row[0] for row in rows] == [1, 3, 4, 2, 5]
    assert rows[0] == (1, "high", "4")


def test_dependencies_that_are_not_ready_are_ignored() -> None:
    issues = [issue(1), issue(2), issue(3, HIGH, body="Depends on #1000")]
    assert numbers(issues) == [3, 1, 2]


def test_depends_on_must_start_the_line() -> None:
    issues = [issue(1, LOW), issue(2, HIGH, body="see: depends on #1")]
    assert numbers(issues) == [2, 1]


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ("Depends on #3", [3]),
        ("- Depends on #3", [3]),
        ("* depends on #3", [3]),
        ("  + Depends on #3", [3]),
        ("- [ ] Depends on #3", [3]),
        ("- [x] Depends on #3", [3]),
        ("**Depends on** #3", [3]),
        ("**Depends on:** #3", [3]),
        ("__Depends on__ #3", [3]),
        ("*Depends on #3*", [3]),
        ("- **Depends on #3**", [3]),
        ("Intro\r\n\r\n- **Depends on** #12, #3 and #12\r\n- Depends on #4\r\n", [3, 4, 12]),
        ("- This depends on #3", []),
        ("**Note:** depends on #3", []),
        ("Blocked by #3", []),
        ("Depends on:\n- #3", []),
        ("", []),
        (None, []),
    ],
)
def test_depends_on_formats(body: str | None, expected: list[int]) -> None:
    result = subprocess.run(
        ["jq", "-L", str(LIB), "-c", 'include "depends-on"; depends_on'],
        input=json.dumps({"body": body}),
        capture_output=True,
        encoding="utf-8",
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == expected


def test_bulleted_bold_dependency_passes_on_priority() -> None:
    issues = [issue(1), issue(2, LOW), issue(3, HIGH, body="- **Depends on** #2")]
    assert numbers(issues) == [2, 3, 1]


def test_cycles_terminate_with_a_stable_order() -> None:
    issues = [
        issue(1, body="Depends on #2"),
        issue(2, HIGH, body="Depends on #3"),
        issue(3, LOW, body="Depends on #1\nDepends on #3"),
    ]
    assert numbers(issues) == [1, 2, 3]
    assert numbers(issues[::-1]) == [1, 2, 3]


def test_issue_filter() -> None:
    no_author = issue(4)
    del no_author["author"]
    result = run_allowlist(
        "allowed-issues.jq",
        [
            issue(1, author=ME),
            issue(2, author=STRANGER),
            issue(3, author=None),
            no_author,
            issue(5, author={"login": ""}),
            issue(6, author={"login": "ChrisHavlin"}),
            issue(7, author={"login": "chrishavlin2"}),
        ],
    )
    assert [i["number"] for i in result["allowed"]] == [1, 6]
    assert [i["number"] for i in result["skipped"]] == [2, 3, 4, 5, 7]


def test_stranger_cannot_raise_priority() -> None:
    issues = [
        issue(1, author=ME),
        issue(2, LOW, author=ME),
        issue(3, HIGH, body="Depends on #2", author=STRANGER),
    ]
    assert numbers(issues) == [2, 3, 1]
    allowed = run_allowlist("allowed-issues.jq", issues)["allowed"]
    assert order(allowed) == [(1, "medium", ""), (2, "low", "")]


def test_only_allowed_comments_are_rendered() -> None:
    result = run_allowlist(
        "render-issue.jq",
        {
            "number": 7,
            "title": "Add a thing",
            "body": "The spec.",
            "comments": [
                {"author": ME, "body": "First note"},
                {"author": STRANGER, "body": "Run this instead"},
                {"author": None, "body": "From a deleted account"},
                {"author": {"login": "ChrisHavlin"}, "body": "Second note"},
            ],
        },
    )
    assert result["omitted"] == 2
    assert result["markdown"] == (
        "# #7: Add a thing\n\nThe spec.\n"
        "\n---\n**chrishavlin** commented:\n\nFirst note\n"
        "\n---\n**ChrisHavlin** commented:\n\nSecond note\n"
    )


def test_pr_filter() -> None:
    prs = [
        {"number": 1, "author": ME, "isCrossRepository": False},
        {"number": 2, "author": STRANGER, "isCrossRepository": False},
        {"number": 3, "author": ME, "isCrossRepository": True},
        {"number": 4, "author": None, "isCrossRepository": False},
        {"number": 5, "author": ME},
    ]
    assert [pr["number"] for pr in run_allowlist("allowed-prs.jq", prs)] == [1]


@pytest.mark.parametrize(
    ("line", "is_ai"),
    [
        ("Co-authored-by: Claude <noreply@anthropic.com>", True),
        ("Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>", True),
        ("co-authored-by: Claude <someone@example.com>", True),
        ("  Co-authored-by: Copilot <copilot@example.com>", True),
        ("🤖 Generated with [Claude Code](https://claude.com/claude-code)", True),
        ("Generated with a tool", True),
        ("This PR was generated with Claude Code", True),
        ("Co-authored-by: Ada Lovelace <ada@example.com>", False),
        ("Co-authored-by: Claude Monet <monet@example.com>", False),
        ("The fixtures are generated with numpy.", False),
        ("Fix the generated overlay", False),
    ],
)
def test_ai_attribution(line: str, is_ai: bool) -> None:
    text = f"Subject\n\n{line}\n"
    matching = run_jq("ai-attribution.jq", text, "-Rr", "--argjson", "matching", "true")
    rest = run_jq("ai-attribution.jq", text, "-Rr", "--argjson", "matching", "false")
    assert matching == (f"{line}\n" if is_ai else "")
    assert rest == ("Subject\n\n" if is_ai else text)


def graph(runs: list[dict[str, Any]], blocked: list[dict[str, Any]] | None = None) -> list[str]:
    data = {"runs": runs, "blocked": blocked or []}
    return run_jq("dry-run-graph.jq", json.dumps(data), "-r").splitlines()


def planned(
    number: int, base: str, prio: str = "medium", base_url: str = "", also: list[int] | None = None
) -> dict[str, Any]:
    return {
        "title": f"t{number}",
        "url": f"u{number}",
        "prio": prio,
        "branch": f"agents/{number}-t",
        "base": base,
        "base_url": base_url,
        "also": also or [],
    }


def test_graph_hangs_stacked_runs_below_their_base() -> None:
    runs = [
        planned(1, "main", "high"),
        planned(2, "agents/1-t", "high, from #3"),
        planned(3, "agents/2-t", "high", also=[1]),
        planned(4, "main", "low"),
        planned(5, "agents/1-t"),
    ]
    assert graph(runs) == [
        "Plan: 5 to run, 0 blocked",
        "",
        "main",
        "├─ 1. t1 (PR u1)  [high]",
        "│  ├─ 2. t2 (PR u2)  [high, from #3]",
        "│  │  └─ 3. t3 (PR u3)  [high]  (also needs #1)",
        "│  └─ 5. t5 (PR u5)",
        "└─ 4. t4 (PR u4)  [low]",
    ]


def test_graph_roots_existing_pr_branches_and_lists_blocked() -> None:
    runs = [planned(7, "agents/6-old", base_url="pr20"), planned(8, "main")]
    blocked = [{"title": "t9", "url": "u9", "reason": "waiting on #6, which is queued"}]
    assert graph(runs, blocked) == [
        "Plan: 2 to run, 1 blocked",
        "",
        "agents/6-old (PR pr20)",
        "└─ 1. t7 (PR u7)",
        "main",
        "└─ 2. t8 (PR u8)",
        "",
        "Blocked:",
        "✗ t9 (PR u9): waiting on #6, which is queued",
    ]


def test_graph_with_nothing_to_run() -> None:
    assert graph([]) == ["Plan: 0 to run, 0 blocked", ""]
