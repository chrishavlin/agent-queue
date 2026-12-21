# agent-queue

Works through a repository's open GitHub issues labelled `agents: ready`, one at a time. Each
issue gets its own git worktree and a headless Claude Code run. If the agent finishes and the
project's checks pass, the script pushes the branch and opens a PR for you to review.

Install it once per machine. Each project carries only a small `.agent-queue/` folder.

## Install

The queue runs on Linux and needs bash 4.4+, `git`, `gh` (logged in), `jq`, `claude`, `flock` and
`timeout`.

Clone this repository wherever you like, then run this from the root of the clone:

```shell
mkdir -p ~/.local/bin ~/.config/agent-queue
ln -s "$PWD/bin/agent-queue" ~/.local/bin/agent-queue
cp config.example.sh ~/.config/agent-queue/config.sh
```

Then set `ALLOWED_AUTHORS` in `~/.config/agent-queue/config.sh`. The queue does not run without it.
To update, `git pull` in the clone. If you move the clone, recreate the link.

## Add it to a project

```shell
cd my-project
agent-queue init --template python-uv   # or node-npm
```

This writes two files to edit and commit:

- `.agent-queue/config.sh`: setup command, test gate, allowed tools, unreadable directories.
- `.agent-queue/rules.md`: instructions only this project's agents need, such as data rules.

The templates are starting points and are not read again after `init`. For another ecosystem, or a
mix, start from the closest one and change the values. Agents also get the project's `AGENTS.md`
and the generic [rules.md](rules.md).

## Run

```shell
agent-queue --dry-run    # show the order and the base branches, change nothing
agent-queue --limit 1
agent-queue --issue 12
```

A dry run ends with the plan drawn as a tree: each issue sits below the branch it would start
from, numbered in run order, and the issues it cannot run yet are listed with the reason.

For a picture of the whole dependency graph, `--graph` prints the plan as JSON instead (a networkx
node-link graph). `scripts/dag_viz.py` turns it into an interactive HTML page; it needs only `uv`:

```shell
agent-queue --dry-run --graph | /path/to/agent-queue/scripts/dag_viz.py --open
```

`agent-queue --help` describes priorities and the environment variables. Logs go to `.agent-runs/`
and worktrees to `.claude/worktrees/`, both in the project's main checkout and ignored by git.

## Writing issues for the queue

The queue takes its order from the issues, so write them with that in mind:

- Put each dependency on a line starting with `Depends on #N`. The issue waits until #N has an
  open PR or is closed, and its branch is stacked on that PR. The line can be a list item or have
  the phrase in bold, but the `#N` must be on the same line. Every `#N` on the line counts.
- Other wording (`Blocked by #N`) and GitHub's own sub-issue and dependency links are ignored.
- If an issue depends on two others, stack one of those on the other. Unmerged PRs on separate
  branches block it until one is merged.
- Otherwise, issues run by priority label (`agents: priority high`, none, `agents: priority low`),
  then by issue number.
- Make each issue complete on its own: the agent sees only that issue, its comments and the code.
- Add `agents: ready` last, once the whole set is written.

The `queue-issues` skill does this for Claude Code: it writes new issues or fixes up existing
ones, and shows you the order first. On the machine where you write issues, link it
from the root of the clone:

```shell
mkdir -p ~/.claude/skills
ln -s "$PWD/skills/queue-issues" ~/.claude/skills/queue-issues
```

Then, in a project: `/queue-issues split the export work into issues` or
`/queue-issues fix up #12 #13 #14`.

## Settings

| Setting | Where | Meaning |
|---|---|---|
| `ALLOWED_AUTHORS` | machine only | Logins whose issues, comments and PRs are used |
| `TEST_CMD` | project, env | Test gate. Required; set it to empty to skip the gate |
| `SETUP_CMD` | project | Run in each new worktree before the agent |
| `REQUIRED_CMDS` | project | Commands that must be installed |
| `EXTRA_ALLOWED_TOOLS` | project | Claude Code permission rules added to the core list |
| `DENY_PATHS` | machine, project, env | Directories the agent's file tools may not read; all sources add up |
| `UNSET_ENV` | project | Variables hidden from setup, the agent and the tests |
| `BASE_BRANCH` | any | Default `main` |
| `MODEL` | any | Default `sonnet` |
| `AGENT_TIMEOUT` | any | Per issue, default `45m` |
| `MAX_BUDGET_USD` | any | API-price cap per issue, default none |
| `DRAFT_PRS` | any | `1` opens draft PRs |

Environment beats project, and project beats machine.

## Safety

- Issues, comments and PRs by anyone not in `ALLOWED_AUTHORS` are ignored. A project's config
  cannot set that list: the run stops if it tries.
- The agent cannot push or use `gh`. The script does every outward-facing step.
- Project config and rules are read from the main checkout when the queue starts, never from an
  agent's worktree, so a branch cannot loosen its own checks.
- This is not a sandbox. Allowed tools such as `uv run` and `npm run` can execute arbitrary code,
  and `DENY_PATHS` covers only Claude's file tools. Review every PR before merging.
- Both config files are bash and run with your permissions.

## License

BSD 3-Clause. See [LICENSE](LICENSE).
