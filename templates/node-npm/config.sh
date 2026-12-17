# agent-queue settings for this project, sourced by bash.

REQUIRED_CMDS=(node npm)
SETUP_CMD="npm ci --silent --no-audit --no-fund"
TEST_CMD="npm test --silent && npm run build --silent"

# Added to the tools every agent gets (file tools, and git without push or branch changes).
# A bare "npx *" would let the agent download and run packages outside the lockfile: allow
# single tools instead, such as "Bash(npx vitest *)".
EXTRA_ALLOWED_TOOLS=(
  "Bash(npm test*)" "Bash(npm run *)" "Bash(npm install*)" "Bash(npm uninstall*)"
)

# Directories the agent's file tools may not read: absolute, or relative to the main checkout.
DENY_PATHS=()

# Environment variables to hide from setup, the agent and the test gate.
UNSET_ENV=()
