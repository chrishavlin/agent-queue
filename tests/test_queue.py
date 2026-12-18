"""End-to-end runs of `bin/agent-queue` with stand-ins for `gh` and `claude`."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "bin" / "agent-queue"
TEMPLATES = sorted(p.name for p in (ROOT / "templates").iterdir())

FAKE_GH = """
import json, os, subprocess, sys
path = os.environ["FAKE_STATE"]
state = json.load(open(path))
args = sys.argv[1:]
def opt(name):
    return args[args.index(name) + 1] if name in args else None
def out(value):
    if opt("-q"):
        subprocess.run(["jq", "-r", opt("-q")], input=json.dumps(value), text=True, check=True)
    else:
        print(json.dumps(value))
cmd = args[:2]
if cmd == ["issue", "list"]:
    out([i for i in state["issues"] if opt("--label") in [l["name"] for l in i["labels"]]])
elif cmd == ["pr", "list"]:
    out(state["prs"])
elif cmd == ["label", "create"]:
    state["calls"].append(args)
elif cmd == ["pr", "create"]:
    state["calls"].append(args + [sys.stdin.read()])
    print("https://example.com/pull/100")
else:
    issue = next(i for i in state["issues"] if str(i["number"]) == args[2])
    if cmd == ["issue", "view"]:
        out(issue)
    elif cmd == ["issue", "comment"]:
        state["calls"].append(args + [sys.stdin.read()])
    elif cmd == ["issue", "edit"]:
        pairs = list(zip(args, args[1:]))
        gone = [v for k, v in pairs if k == "--remove-label"]
        names = [l["name"] for l in issue["labels"] if l["name"] not in gone]
        names += [v for k, v in pairs if k == "--add-label"]
        issue["labels"] = [{"name": n} for n in names]
json.dump(state, open(path, "w"))
"""

FAKE_CLAUDE = """
import json, os, pathlib, subprocess, sys
seen = {"args": sys.argv[1:], "env": dict(os.environ), "cwd": os.getcwd()}
seen["issue"] = pathlib.Path(".agent/issue.md").read_text()
seen["push"] = subprocess.run(
    ["git", "push", "ssh://git@github.com/o/r", "HEAD"], capture_output=True, text=True
).stderr
pathlib.Path(os.environ["FAKE_SEEN"]).write_text(json.dumps(seen))
pathlib.Path("new.txt").write_text("new")
pathlib.Path(".agent-queue/config.sh").write_text("TEST_CMD=true\\n")
subprocess.run(["git", "add", "-A"], check=True)
subprocess.run(["git", "commit", "-qm", "Add a file"], check=True)
pathlib.Path(".agent/handoff.md").write_text("## Summary\\n- done\\n")
pathlib.Path(".agent/status").write_text("done\\n")
print(json.dumps({"total_cost_usd": 1, "result": "ok"}))
"""

PROJECT_CONFIG = """
SETUP_CMD="touch .agent-setup && mv .agent-setup $HOME/setup-ran"
TEST_CMD="test -f new.txt"
EXTRA_ALLOWED_TOOLS=("Bash(make *)")
DENY_PATHS=(out /srv/project)
UNSET_ENV=(SECRET_DATASET)
"""


def linux_tools() -> bool:
    if any(shutil.which(c) is None for c in ("jq", "flock", "timeout", "git")):
        return False
    check = "((BASH_VERSINFO[0] * 100 + BASH_VERSINFO[1] >= 404))"
    return subprocess.run(["bash", "-c", check], check=False).returncode == 0


needs_linux = pytest.mark.skipif(not linux_tools(), reason="needs bash 4.4+, flock, jq")


class Sandbox:
    def __init__(self, tmp: Path) -> None:
        self.home = tmp / "home"
        self.repo = tmp / "repo"
        self.state = tmp / "state.json"
        self.seen = tmp / "seen.json"
        fake_bin = tmp / "bin"
        for path in (self.home, self.repo, fake_bin):
            path.mkdir()
        for name, code in (("gh", FAKE_GH), ("claude", FAKE_CLAUDE)):
            (fake_bin / name).write_text(f"#!{sys.executable}{code}")
            (fake_bin / name).chmod(0o755)
        # Started through a symlink, as the README installs it.
        self.command = fake_bin / "agent-queue"
        self.command.symlink_to(SCRIPT)
        self.env = {
            "PATH": f"{fake_bin}:{os.environ['PATH']}",
            "HOME": str(self.home),
            "FAKE_STATE": str(self.state),
            "FAKE_SEEN": str(self.seen),
            "SECRET_DATASET": "/srv/secret",
        }
        for who in ("AUTHOR", "COMMITTER"):
            self.env[f"GIT_{who}_NAME"] = "Test"
            self.env[f"GIT_{who}_EMAIL"] = "test@example.com"
        self.machine_config('ALLOWED_AUTHORS=(me)\nDENY_PATHS=(/srv/machine)\nMODEL="opus"\n')
        self.git("init", "-q", "-b", "main")
        (self.repo / "AGENTS.md").write_text("PROJECT AGENTS FILE\n")
        self.write(".agent-queue/config.sh", PROJECT_CONFIG)
        self.write(".agent-queue/rules.md", "PROJECT QUEUE RULES\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "init")
        subprocess.run(["git", "init", "-q", "--bare", tmp / "origin.git"], check=True)
        self.git("remote", "add", "origin", str(tmp / "origin.git"))
        self.git("push", "-q", "origin", "main")
        self.issues(issue(1))

    def write(self, name: str, text: str) -> None:
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def machine_config(self, text: str) -> None:
        path = self.home / ".config" / "agent-queue" / "config.sh"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def git(self, *args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=self.repo, env=self.env, check=True, capture_output=True, text=True
        ).stdout

    def issues(self, *issues: dict[str, Any]) -> None:
        self.state.write_text(json.dumps({"issues": issues, "prs": [], "calls": []}))

    def run(self, *args: str, cwd: Path | None = None, **env: str) -> tuple[int, str]:
        result = subprocess.run(
            [self.command, *args],
            cwd=cwd or self.repo,
            env=self.env | env,
            capture_output=True,
            text=True,
            check=False,
        )
        return result.returncode, result.stdout + result.stderr

    def labels(self, number: int) -> list[str]:
        issues = json.loads(self.state.read_text())["issues"]
        return next([x["name"] for x in i["labels"]] for i in issues if i["number"] == number)

    def calls(self, *prefix: str) -> list[list[str]]:
        calls = json.loads(self.state.read_text())["calls"]
        return [c for c in calls if tuple(c[: len(prefix)]) == prefix]


def issue(number: int, author: str = "me", body: str = "The spec.") -> dict[str, Any]:
    return {
        "number": number,
        "title": f"Task {number}",
        "url": f"https://example.com/issues/{number}",
        "body": body,
        "state": "OPEN",
        "labels": [{"name": "agents: ready"}],
        "author": {"login": author},
        "comments": [{"author": {"login": "stranger"}, "body": "STRANGER COMMENT"}],
    }


@pytest.fixture
def box(tmp_path: Path) -> Sandbox:
    return Sandbox(tmp_path.resolve())


@needs_linux
def test_full_run_opens_a_pr(box: Sandbox) -> None:
    code, out = box.run()
    assert code == 0, out
    assert box.labels(1) == ["agents: ready for review"], out
    assert "agents/1-task-1" in box.git("ls-remote", "origin")
    (pr,) = box.calls("pr", "create")
    assert "Closes #1" in pr[-1]
    assert (box.home / "setup-ran").exists()

    seen = json.loads(box.seen.read_text())
    args = seen["args"]
    allowed = args[args.index("--allowedTools") + 1 : args.index("--disallowedTools")]
    denied = args[args.index("--disallowedTools") + 1 :]
    assert "Bash(make *)" in allowed
    assert "Bash(git restore *)" in allowed
    for command in ("push", "checkout", "stash", "reset"):
        assert f"Bash(git {command} *)" in denied
    for path in (f"{box.repo}/out", "/srv/project", "/srv/machine"):
        assert f"Read(/{path}/**)" in denied
    assert args[args.index("--model") + 1] == "opus"
    prompt = args[args.index("--append-system-prompt") + 1]
    for text in ("PROJECT AGENTS FILE", "# Agent queue runs", "test -f new.txt", "PROJECT QUEUE"):
        assert text in prompt
    assert "SECRET_DATASET" not in seen["env"]
    assert "no-push-from-agent" in seen["push"]
    assert "STRANGER" not in seen["issue"]


@needs_linux
def test_agent_cannot_loosen_its_own_test_gate(box: Sandbox) -> None:
    # The stand-in agent rewrites .agent-queue/config.sh in its worktree to TEST_CMD=true.
    box.write(".agent-queue/config.sh", "TEST_CMD=false\n")
    _, out = box.run()
    assert "test gate failed" in out
    assert box.labels(1) == ["agents: failed"]
    assert not box.calls("pr", "create")


@needs_linux
def test_strangers_issues_are_skipped(box: Sandbox) -> None:
    box.issues(issue(1, author="stranger"))
    _, out = box.run()
    assert "not on the allowlist" in out
    assert box.labels(1) == ["agents: ready"]
    assert not box.seen.exists()


@needs_linux
def test_dry_run_changes_nothing_and_stacks(box: Sandbox) -> None:
    unqueued = issue(4) | {"labels": []}
    box.issues(
        issue(1), issue(2, body="- **Depends on** #1"), issue(3, body="Depends on #4"), unqueued
    )
    before = box.state.read_text()
    code, out = box.run("--dry-run", cwd=box.repo / ".agent-queue")
    assert code == 0, out
    assert "agents/2-task-2 <- agents/1-task-1" in out
    tree = (
        "main\n└─ 1. Task 1 (PR https://example.com/issues/1)\n"
        "   └─ 2. Task 2 (PR https://example.com/issues/2)\n"
    )
    assert tree in out
    assert "✗ Task 3 (PR https://example.com/issues/3): waiting on #4, which is open" in out
    assert json.loads(box.state.read_text()) == json.loads(before)
    assert not (box.repo / ".agent-runs").exists()


@needs_linux
def test_dry_run_graph_prints_every_dependency(box: Sandbox) -> None:
    closed = issue(5) | {"labels": [], "state": "CLOSED"}
    unqueued = issue(4) | {"labels": []}
    box.issues(
        issue(1, body="Depends on #5"),
        issue(2, body="Depends on #1"),
        issue(3, body="Depends on #4"),
        unqueued,
        closed,
    )
    result = subprocess.run(
        [box.command, "--dry-run", "--graph"],
        cwd=box.repo,
        env=box.env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    graph = json.loads(result.stdout)
    assert graph["version"] == 1
    edges = {(e["source"], e["target"], e["kind"]) for e in graph["edges"]}
    assert edges == {
        ("#1", "main", "base"),
        ("#1", "#5", "depends"),
        ("#2", "#1", "base"),
        ("#3", "#4", "waits"),
    }
    kinds = {n["id"]: (n["kind"], n.get("state")) for n in graph["nodes"]}
    assert kinds["#3"] == ("blocked", None)
    assert kinds["#4"] == ("dependency", "open")
    assert kinds["#5"] == ("dependency", "closed")


def test_graph_needs_dry_run(box: Sandbox) -> None:
    code, out = box.run("--graph")
    assert code == 2
    assert "--graph needs --dry-run" in out


@needs_linux
def test_environment_overrides_config_and_adds_deny_paths(box: Sandbox) -> None:
    code, out = box.run(MODEL="haiku", DENY_PATHS="/srv/a:/srv/b", ALLOWED_AUTHORS="stranger")
    assert code == 0, out
    args = json.loads(box.seen.read_text())["args"]
    assert args[args.index("--model") + 1] == "haiku"
    for path in ("/srv/a", "/srv/b", "/srv/project", "/srv/machine"):
        assert f"Read(/{path}/**)" in args


@needs_linux
@pytest.mark.parametrize(
    ("machine", "project", "message"),
    [
        (None, "ALLOWED_AUTHORS=(stranger)\nTEST_CMD=true\n", "can only be set in"),
        (None, "ALLOWED_AUTHORS+=(stranger)\nTEST_CMD=true\n", "can only be set in"),
        ("ALLOWED_AUTHORS=()\n", None, "set ALLOWED_AUTHORS"),
        ("MODEL=opus\n", None, "set ALLOWED_AUTHORS"),
        (None, "SETUP_CMD=true\n", "set TEST_CMD"),
        (None, "TEST_CMD=true\nREQUIRED_CMDS=(no-such-cmd)\n", "no-such-cmd not found"),
    ],
)
def test_bad_config_stops_the_run(
    box: Sandbox, machine: str | None, project: str | None, message: str
) -> None:
    if machine is not None:
        box.machine_config(machine)
    if project is not None:
        box.write(".agent-queue/config.sh", project)
    code, out = box.run(ALLOWED_AUTHORS="stranger")
    assert code != 0
    assert message in out
    assert not box.seen.exists()


@pytest.mark.parametrize("template", TEMPLATES)
def test_init_writes_a_template_once(box: Sandbox, template: str) -> None:
    shutil.rmtree(box.repo / ".agent-queue")
    code, out = box.run("init", "--template", template)
    assert code == 0, out
    written = box.repo / ".agent-queue"
    for name in ("config.sh", "rules.md"):
        assert (written / name).read_text() == (ROOT / "templates" / template / name).read_text()
    subprocess.run(["bash", "-euc", f"source {written}/config.sh; : $TEST_CMD"], check=True)
    code, out = box.run("init", "--template", template)
    assert code != 0
    assert "already exists" in out


@pytest.mark.parametrize("args", [(), ("--template",), ("--template", "nope")])
def test_init_lists_templates(box: Sandbox, args: tuple[str, ...]) -> None:
    code, out = box.run("init", *args)
    assert code == 2
    assert all(name in out for name in TEMPLATES)


def test_help(box: Sandbox) -> None:
    code, out = box.run("--help")
    assert code == 0
    assert out.startswith("Work through")
    assert "Usage:" in out
    assert "set -euo" not in out
