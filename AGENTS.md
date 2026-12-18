# Vibe sandbox — Agent Instructions

## Rules

### Commands
- Run the offline suite (`uv run pytest`) before every commit — it is the only check the launcher gets.
- Run the live suite (`VIBE_SANDBOX_LIVE=1 uv run pytest tests/test_vibe_sandbox.py`) after changing a mount, the image or a refusal — a stubbed `DOCKER` never proves the sandbox holds.
- Lint with `uv run ruff check tests/`.
- CI (`.github/workflows/ci.yml`) runs the same checks on every push and pull request: `uv sync`, `uv run pytest`, `uv run ruff check tests/`, `bash -n vibe-sandbox.sh`.

### Style
- Bash scripts start with `set -euo pipefail` and stay idempotent.
- Python gets type annotations, keyword arguments (`foo(a=a, b=b)`) and Google-style docstrings.
- Commit messages are French and descriptive: a short imperative subject, then a body that says what changed and why.

### Boundaries
- Never mount the sandbox's own repository, `$HOME`, the host's `~/.vibe` writable, `~/.gitconfig` or the Docker socket — the sandbox protects the host, and each of these hands it back.
- Never put a key in a versioned file.
- Never publish: push, PR, issue, pushed tag. Merging onto the default branch is not publishing: allowed only as the pure fast-forward the user agreed to, never a merge commit.
- Ask before changing the mounts, the image, the network or the key handling, and before adding a `<name>.vibe` field or loosening a refusal — each widens what the agent can reach.
- The risk model is in `docs/ARCHITECTURE.md` › Vibe sandbox: a mishap in an untracked file and a mishap on a git server. Do not add a control that only stops a deliberate escape.
- In the mounted repository, `.git/hooks`, `.git/config` and `.git/config.worktree` stay read-only — an agent must not plant a hook the operator's next `git` would run. A worktree or a submodule is accepted, listed or as the main repository; only the direct path is protected.
- The launcher refuses its own repository and the repositories in `VIBE_SANDBOX_PROTECTED`; an ordinary repository is not refused by default — the operator works there, and the risk is no greater than with Claude or another agent on the host.
- The launcher warns, and never refuses, for the untracked files of the main repository and of each `rw-repo=`, and for a `credential.helper` or a secret in a remote URL in a mounted `.git/config` — turning either into a refusal needs the user's agreement.
- The sandbox works with the host's `~/.vibe` alone: `~/.vibe` is the default source of skills, agents, prompts, `config.toml` and `AGENTS.md`, and `harness=` is optional. Never make a personal repository or a harness a dependency, and keep the durable docs free of personal paths.
- The copied `config.toml` carries `default_agent` (`auto-approve` by default, `default_agent=` in `<name>.vibe`); the allowlist stays the host's, it only serves the smart approve.
- The network is the default Docker bridge, open; the container carries only the Mistral key, the main repository and the repositories listed in `ro-repo=`/`rw-repo=`, and no git credentials — that is what makes an open network acceptable.
- The image follows the host's Vibe version (`--build-arg`, rebuilt when it changes).

### Testing
- The offline suite needs no Docker and runs on Linux and macOS; on Windows use WSL (the test imports `pty` and calls `os.getuid`).
- Test the launcher through its environment stubs against a fake world, never by editing the script — stubs, fake world and scenarios: `docs/TESTING.md`.
- Never mock the sandbox in the live suite — a stubbed `DOCKER` only shows what the launcher passes, never that the sandbox holds; what the live suite proves: `docs/TESTING.md` › Never Mock.

## Pointers
- Before changing a mount, the image, the network or a refusal, read `docs/ARCHITECTURE.md` › Vibe sandbox.
