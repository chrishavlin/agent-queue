# agent-queue

Works through a repository's open GitHub issues labelled `agents: ready`, one at a time. Each
issue gets its own git worktree and a headless Claude Code run. If the agent finishes and the
project's checks pass, the script pushes the branch and opens a PR for you to review.

Install it once per machine. Each project carries only a small `.agent-queue/` folder.

## Install

The queue runs on Linux and needs bash 4.4+, `git`, `gh` (logged in), `jq`, `claude`, `flock` and
`timeout`.

```shell
git clone <this repository> ~/agent-queue
mkdir -p ~/.local/bin ~/.config/agent-queue
ln -s ~/agent-queue/bin/agent-queue ~/.local/bin/agent-queue
cp ~/agent-queue/config.example.sh ~/.config/agent-queue/config.sh
```

Then set `ALLOWED_AUTHORS` in `~/.config/agent-queue/config.sh`. The queue does not run without it.
To update, `git pull` in the clone.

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

`agent-queue --help` describes priorities and the environment variables. Logs go to `.agent-runs/`
and worktrees to `.claude/worktrees/`, both in the project's main checkout and ignored by git.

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
