#!/usr/bin/env bash
# Vibe sandbox launcher (docs/ARCHITECTURE.md).
# Usage: vibe-sandbox.sh [--upgrade] <repo> [vibe arguments...]
# Binaries and folders overridable by environment: DOCKER, UNAME, VIBE, CYGPATH, SCREEN,
# VIBE_SANDBOX_HOME, VIBE_SANDBOX_CMD (container command, default "vibe"), VIBE_SANDBOX_PROTECTED
# (colon-separated repositories the launcher refuses, on top of its own), VIBE_SANDBOX_NO_SCREEN
# (run without screen) and VIBE_SANDBOX_IN_SCREEN (set inside the screen session).
set -euo pipefail

DOCKER="${DOCKER:-docker}"
UNAME="${UNAME:-uname}"
VIBE="${VIBE:-vibe}"
SCREEN="${SCREEN:-screen}"
SANDBOX_HOME="${VIBE_SANDBOX_HOME:-$HOME/.vibe-sandbox}"
CONTAINER_CMD="${VIBE_SANDBOX_CMD:-vibe}"
CYGPATH="${CYGPATH:-cygpath}"
PROTECTED="${VIBE_SANDBOX_PROTECTED:-}"

die() { echo "vibe-sandbox: $*" >&2; exit 1; }
# Leading ~ is the home of the user; then resolve links.
expand() { local p="$1"; [[ "$p" == "~" || "$p" == "~/"* ]] && p="$HOME${p#\~}"; printf '%s' "$p"; }
trim() { local v="$1"; v="${v#"${v%%[![:space:]]*}"}"; printf '%s' "${v%"${v##*[![:space:]]}"}"; }
resolve() { (cd "$1" 2>/dev/null && pwd -P) || return 1; }

ARGS=("$@")
UPGRADE=false
if [[ "${1:-}" == "--upgrade" ]]; then UPGRADE=true; shift; fi
[[ $# -ge 1 ]] || die "usage: vibe-sandbox.sh [--upgrade] <repo> [vibe arguments...]"
REPO_ARG="$1"; shift
REPO="$(resolve "$REPO_ARG")" || die "$REPO_ARG is not a folder"
NAME_RAW="$(basename "$REPO")"
NAME="$(printf '%s' "$NAME_RAW" | tr 'A-Z' 'a-z' | tr -c 'a-z0-9_.\n-' '-')"

# --- Refusals
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
SELF_ROOT="$(git -C "$SCRIPT_DIR" rev-parse --show-toplevel 2>/dev/null)" || SELF_ROOT="$(dirname "$SCRIPT_DIR")"
SELF_ROOT="$(resolve "$SELF_ROOT")"
[[ -d "$HOME" ]] || die "HOME ($HOME) does not exist"
HOME_REAL="$(resolve "$HOME")"
# Refuses the sandbox's own repository (so the agent cannot loosen its own sandbox), the repositories
# listed in VIBE_SANDBOX_PROTECTED, their ancestors and subfolders, and the home folder.
guard() {
  local label="$1" p="$2" root real
  if [[ "$p" == "$SELF_ROOT" || "$p" == "$SELF_ROOT/"* || "$SELF_ROOT" == "$p/"* ]]; then
    die "refusing $label $p: it is the Vibe sandbox's own repository ($SELF_ROOT), one of its ancestors or subfolders"
  fi
  while IFS= read -r root; do
    [[ -n "$root" ]] || continue
    real="$(resolve "$(expand "$root")")" || die "protected repository $root does not exist"
    if [[ "$p" == "$real" || "$p" == "$real/"* || "$real" == "$p/"* ]]; then
      die "refusing $label $p: it is a protected repository ($real), one of its ancestors or subfolders"
    fi
  done < <(printf '%s\n' "$PROTECTED" | tr ':' '\n')
  [[ "$p" != "$HOME_REAL" ]] || die "refusing $label $p: it is the home folder"
  [[ "$p" != "/" ]] || die "refusing $label $p: it is the filesystem root"
}

# --- Screen session: one per repository, so an SSH disconnect does not kill the session.
# Every refusal runs before the session is created, so its message reaches the operator.
SELF="$SCRIPT_DIR/$(basename "${BASH_SOURCE[0]}")"
CONF="$(dirname "$REPO")/$NAME_RAW.vibe"
# Docker's RFC3339 StartedAt and a file's mtime, in epoch seconds; empty when unknown.
epoch() {
  [[ -n "$1" ]] || return 0
  local s="${1%%.*}"; s="${s%Z}"
  date -u -d "$s" +%s 2>/dev/null || date -u -j -f '%Y-%m-%dT%H:%M:%S' "$s" +%s 2>/dev/null || true
}
mtime() { stat -c %Y "$1" 2>/dev/null || stat -f %m "$1" 2>/dev/null || true; }
# The pid-qualified name of this repository's session (12345.vibe-<name>), empty when there is none.
# Compared literally: screen matches -r and -S by prefix, and NAME may hold a dot.
session_target() {
  "$SCREEN" -ls 2>/dev/null | awk -v name="vibe-$NAME" '{ n = $1; if (sub(/^[0-9]+\./, "", n) && n == name) { print $1; exit } }' || true
}
USE_SCREEN=false
if [[ -n "${VIBE_SANDBOX_IN_SCREEN:-}" ]]; then
  : # already inside the session: run directly
elif [[ -n "${VIBE_SANDBOX_NO_SCREEN:-}" ]]; then
  echo "vibe-sandbox: warning: VIBE_SANDBOX_NO_SCREEN is set; running without screen, a disconnect kills the session" >&2
elif ! command -v "$SCREEN" >/dev/null 2>&1; then
  echo "vibe-sandbox: warning: $SCREEN not found; running without screen, a disconnect kills the session" >&2
elif [[ ! -t 0 ]]; then
  echo "vibe-sandbox: warning: stdin is not a terminal; running without screen, a disconnect kills the session" >&2
else
  USE_SCREEN=true
fi
# A running session is reattached, even one still building its container.
if $USE_SCREEN; then
  SESSION="$(session_target)"
  if [[ -n "$SESSION" ]]; then
    guard "repository" "$REPO"
    started="$(epoch "$("$DOCKER" inspect --format '{{.State.StartedAt}}' "vibe-$NAME" 2>/dev/null || true)")"
    conf_mtime="$(mtime "$CONF")"
    if [[ -n "$started" && -n "$conf_mtime" && "$conf_mtime" -gt "$started" ]]; then
      echo "vibe-sandbox: warning: $CONF is newer than the running session; close it to apply the change" >&2
    fi
    if $UPGRADE; then
      echo "vibe-sandbox: warning: --upgrade ignored while the session is running; close it to rebuild the image" >&2
    fi
    exec "$SCREEN" -d -r "$SESSION"
  fi
fi
# Inside screen the window closes when the launcher exits: hold it open on a failure so the error stays
# readable. The final exec into docker run replaces this shell, so Vibe's own exit never waits.
on_exit() {
  local status=$?
  [[ -z "${TMP:-}" ]] || rm -rf "$TMP"
  if [[ $status -ne 0 && -n "${VIBE_SANDBOX_IN_SCREEN:-}" && -t 0 ]]; then
    echo "vibe-sandbox: launch failed (exit $status); press Enter to close the session" >&2
    read -r _ || true
  fi
}
trap on_exit EXIT

guard "repository" "$REPO"
# A worktree or a submodule has a .git file: accepted as it is, its gitdir is not checked (a deliberate
# escape is out of scope, docs/ARCHITECTURE.md).
[[ -e "$REPO/.git" ]] || die "refusing $REPO: not a git repository (no .git)"
[[ ! -d "$REPO/.git" || -f "$REPO/.git/config" ]] || die "refusing $REPO: .git/config is not a file (empty or damaged .git)"
if ! grep -Eq '^MISTRAL_API_KEY=.+' "$SANDBOX_HOME/.env" 2>/dev/null; then
  die "no MISTRAL_API_KEY in $SANDBOX_HOME/.env; create it with: mkdir -p $SANDBOX_HOME && (umask 077; echo MISTRAL_API_KEY=<key> > $SANDBOX_HOME/.env)"
fi

# --- Per-project configuration <repo>/../<name>.vibe
DEFAULT_VIBE_HOME="$HOME/.vibe"
DEFAULT_VIBE_HOME_REAL="$(resolve "$DEFAULT_VIBE_HOME" || true)"
RO_REPOS=() RW_REPOS=()
# The host's Vibe home is the default source of skills, AGENTS.md, prompts and config.toml; the
# harness is optional and only used when harness= names one.
HARNESS="" VIBE_HOME_SRC="$DEFAULT_VIBE_HOME" DEFAULT_AGENT="auto-approve"
# Split a space-separated list of absolute paths into LIST, expanding ~ and resolving each one.
LIST=()
split_repos() {
  local key="$1" value="$2" p raw items=()
  LIST=()
  read -ra items <<< "$value" # split on spaces, without pathname expansion
  [[ ${#items[@]} -gt 0 ]] || return 0
  for p in "${items[@]}"; do
    [[ "$p" == /* || "$p" == "~" || "$p" == "~/"* || "$p" =~ ^[A-Za-z]:[/\\] ]] \
      || die "$CONF: $key= takes absolute paths separated by spaces (a path with a space is refused): '$p'"
  done
  for p in "${items[@]}"; do
    raw="$p"
    p="$(resolve "$(expand "$raw")")" || die "$CONF: $key= path does not exist: $raw"
    LIST+=("$p")
  done
}
if [[ -f "$CONF" ]]; then
  while IFS= read -r line || [[ -n "$line" ]]; do
    line="${line%$'\r'}"
    [[ -z "${line//[[:space:]]/}" || "$line" =~ ^[[:space:]]*# ]] && continue
    key="${line%%=*}"; value="${line#*=}"
    [[ "$line" == *=* ]] || die "$CONF: line without '=': $line"
    key="$(trim "$key")"; value="$(trim "$value")"
    case "$key" in
      ro-repo) split_repos ro-repo "$value"; [[ ${#LIST[@]} -eq 0 ]] || RO_REPOS+=("${LIST[@]}") ;;
      rw-repo) split_repos rw-repo "$value"; [[ ${#LIST[@]} -eq 0 ]] || RW_REPOS+=("${LIST[@]}") ;;
      harness) HARNESS="$(expand "$value")" ;;
      vibe_home) VIBE_HOME_SRC="$(expand "$value")" ;;
      default_agent)
        [[ "$value" =~ ^[A-Za-z0-9._-]+$ ]] \
          || die "$CONF: default_agent= takes an agent name (letters, digits, '.', '_', '-'): '$value'"
        DEFAULT_AGENT="$value"
        ;;
      data) die "$CONF: data= is no longer supported; replace it with ro-repo= or rw-repo= (see project.vibe.example)" ;;
      *) die "$CONF: unknown key '$key' (allowed: ro-repo, rw-repo, harness, vibe_home, default_agent)" ;;
    esac
  done < "$CONF"
fi
# rw-repo= is explicit: a .vibe must list the main repository, so the mounts are never a surprise.
if [[ -f "$CONF" ]]; then
  [[ ${#RW_REPOS[@]} -gt 0 ]] || die "$CONF: rw-repo= is required; add this line: rw-repo=$REPO"
  main_listed=false
  for p in "${RW_REPOS[@]}"; do [[ "$p" != "$REPO" ]] || main_listed=true; done
  $main_listed || die "$CONF: rw-repo= must list the main repository; add $REPO to the rw-repo= line"
fi
if [[ ${#RO_REPOS[@]} -gt 0 ]]; then
  for p in "${RO_REPOS[@]}"; do
    [[ "$p" != "$REPO" ]] || die "$CONF: ro-repo= must not list the main repository $REPO (it is always mounted read-write)"
  done
fi
LISTED=()
[[ ${#RO_REPOS[@]} -eq 0 ]] || LISTED+=("${RO_REPOS[@]}")
[[ ${#RW_REPOS[@]} -eq 0 ]] || LISTED+=("${RW_REPOS[@]}")
EXTRAS=()
if [[ ${#LISTED[@]} -gt 0 ]]; then
  for p in "${LISTED[@]}"; do [[ "$p" == "$REPO" ]] || EXTRAS+=("$p"); done
fi
MOUNTED=("$REPO")
[[ ${#EXTRAS[@]} -eq 0 ]] || MOUNTED+=("${EXTRAS[@]}")
# The repositories the agent can write to: the main one and each rw-repo=.
WRITABLE=("$REPO")
if [[ ${#RW_REPOS[@]} -gt 0 ]]; then
  for p in "${RW_REPOS[@]}"; do [[ "$p" == "$REPO" ]] || WRITABLE+=("$p"); done
fi
# Every listed repository gets the refusals of the main one.
if [[ ${#EXTRAS[@]} -gt 0 ]]; then
  for p in "${EXTRAS[@]}"; do guard "repository" "$p"; done
fi
if [[ -n "$HARNESS" ]]; then
  HARNESS="$(resolve "$HARNESS")" || die "harness folder does not exist (set harness= in $CONF)"
fi
VIBE_HOME_SRC="$(resolve "$VIBE_HOME_SRC")" || die "Vibe home does not exist (set vibe_home= in $CONF)"
# No path twice, and no path inside another one: a nested mount would hide the outer repository's
# .git protection and make the refusals depend on the order of the list.
seen=$'\n'
if [[ ${#LISTED[@]} -gt 0 ]]; then
  for p in "${LISTED[@]}"; do
    [[ "$seen" != *$'\n'"$p"$'\n'* ]] || die "$CONF: $p is listed twice"
    seen+="$p"$'\n'
  done
fi
i=0
while [[ $i -lt ${#MOUNTED[@]} ]]; do
  j=$((i + 1))
  while [[ $j -lt ${#MOUNTED[@]} ]]; do
    a="${MOUNTED[$i]}"; b="${MOUNTED[$j]}"
    [[ "$a" != "$b/"* && "$b" != "$a/"* ]] \
      || die "$CONF: $a and $b overlap (one contains the other); mount only the outer repository"
    j=$((j + 1))
  done
  i=$((i + 1))
done
# A listed repository must not reach the harness, the Vibe home or the sandbox home, mounted on their own.
SANDBOX_HOME_REAL="$(resolve "$SANDBOX_HOME" || printf '%s' "$SANDBOX_HOME")"
SOURCES=("$VIBE_HOME_SRC" "$SANDBOX_HOME_REAL")
[[ -z "$HARNESS" ]] || SOURCES+=("$HARNESS")
if [[ ${#EXTRAS[@]} -gt 0 ]]; then
  for p in "${EXTRAS[@]}"; do
    for q in "${SOURCES[@]}"; do
      [[ "$p" != "$q" && "$p" != "$q/"* && "$q" != "$p/"* ]] \
        || die "$CONF: $p overlaps $q (the harness, the Vibe home or the sandbox home)"
    done
  done
fi
# Every listed repository must be a git repository. A worktree or a submodule (.git is a file) is accepted
# as it is: its gitdir is not checked (a deliberate escape is out of scope, docs/ARCHITECTURE.md).
if [[ ${#EXTRAS[@]} -gt 0 ]]; then
  for p in "${EXTRAS[@]}"; do
    [[ -e "$p/.git" ]] || die "refusing $p: not a git repository (no .git)"
    [[ ! -d "$p/.git" || -f "$p/.git/config" ]] || die "refusing $p: .git/config is not a file (empty or damaged .git)"
  done
fi
[[ -z "$HARNESS" ]] || guard "harness" "$HARNESS"
guard "Vibe home" "$VIBE_HOME_SRC"

# --- Startup: the mounted repositories, their mode, the warnings and the .env files they expose
# An untracked file of a writable repository is not recoverable by git: list it, without suggesting an
# action (the risk is accepted, docs/ARCHITECTURE.md).
warn_untracked() {
  local p="$1" f count=0
  while IFS= read -r f; do
    [[ -z "$f" ]] && continue
    if (( count < 10 )); then
      echo "vibe-sandbox: warning: $p/$f is untracked, writable in the sandbox and not recoverable by git" >&2
    fi
    count=$((count + 1))
  done < <(git -C "$p" ls-files --others --exclude-standard 2>/dev/null || true)
  (( count <= 10 )) || echo "vibe-sandbox: warning: $p has $((count - 10)) more untracked files" >&2
}
# A credential.helper or a secret in a remote URL hands the sandbox a git credential: warn, never refuse
# (the network stays open, docs/ARCHITECTURE.md).
warn_git_credentials() {
  local config="$1/.git/config"
  [[ -f "$config" ]] || return 0
  if git config --file "$config" --get-regexp '^credential\..*helper$' >/dev/null 2>&1; then
    echo "vibe-sandbox: warning: $config sets a credential.helper; the sandbox may then hold a git credential" >&2
  fi
  if grep -Eqi '^[[:space:]]*url[[:space:]]*=[[:space:]]*https?://[^/[:space:]]*@' "$config"; then
    echo "vibe-sandbox: warning: $config has a remote URL with a secret; the sandbox may then hold a git credential" >&2
  fi
}
echo "vibe-sandbox: mounting $REPO (rw)"
if [[ ${#RO_REPOS[@]} -gt 0 ]]; then
  for p in "${RO_REPOS[@]}"; do echo "vibe-sandbox: mounting $p (ro)"; done
fi
if [[ ${#RW_REPOS[@]} -gt 0 ]]; then
  for p in "${RW_REPOS[@]}"; do [[ "$p" == "$REPO" ]] || echo "vibe-sandbox: mounting $p (rw)"; done
fi
for p in "${WRITABLE[@]}"; do warn_untracked "$p"; done
for p in "${MOUNTED[@]}"; do
  [[ ! -e "$p/.env" ]] || echo "vibe-sandbox: warning: $p/.env exists and is readable by the agent" >&2
  warn_git_credentials "$p"
done
[[ -z "$HARNESS" ]] || echo "vibe-sandbox: warning: harness is $HARNESS" >&2
[[ "$VIBE_HOME_SRC" == "$DEFAULT_VIBE_HOME_REAL" ]] || echo "vibe-sandbox: warning: vibe_home is $VIBE_HOME_SRC" >&2

# --- OS and paths
# Under Git Bash, docker.exe reads host paths itself: they go in Windows mixed form (C:/...),
# while the container side keeps /c/... (lowercase drive).
GITBASH=false
case "$("$UNAME" -s)" in MINGW*|MSYS*) GITBASH=true ;; esac
host() { if $GITBASH; then "$CYGPATH" -m "$1"; else printf '%s' "$1"; fi; }
to_container() {
  local p="$1"
  if [[ "$p" =~ ^([A-Za-z]):/(.*)$ ]]; then p="/$(printf '%s' "${BASH_REMATCH[1]}" | tr 'A-Z' 'a-z')/${BASH_REMATCH[2]}"; fi
  printf '%s' "$p"
}
if $GITBASH; then export MSYS_NO_PATHCONV=1; fi
H_REPO="$(host "$REPO")"
C_REPO="$(to_container "$H_REPO")"
# The container uses the host's own paths: HOME and VIBE_HOME are the host's, so the skill_paths of
# the host's config.toml resolve unchanged in the sandbox home mounted at $HOME/.vibe.
C_HOME="$(to_container "$(host "$HOME_REAL")")"
C_VIBE_HOME="$C_HOME/.vibe"

# --- One session per repository: refuse before touching the shared copies
if "$DOCKER" container inspect "vibe-$NAME" >/dev/null 2>&1; then
  die "container vibe-$NAME is already in use (a session on $REPO is running); the shared copies in $SANDBOX_HOME are left untouched; remove a stale container with: docker rm -f vibe-$NAME"
fi
! $USE_SCREEN || exec env VIBE_SANDBOX_IN_SCREEN=1 "$SCREEN" -S "vibe-$NAME" "$SELF" "${ARGS[@]}"

# --- Regenerated copies in the sandbox home
# Built in a temporary folder inside $SANDBOX_HOME, then swapped by mv, so a session on another
# repository never sees a missing folder. The rm -rf only removes the old regenerated cache
# (copies of the skills, AGENTS.md and prompts, and a config.toml it had to write), never user data.
mkdir -p "$SANDBOX_HOME"
TMP="$(mktemp -d "$SANDBOX_HOME/.regen.XXXXXX")"
# Skills and AGENTS.md come from the harness when one is configured, from the host's Vibe home otherwise.
SOURCE="$VIBE_HOME_SRC"
[[ -z "$HARNESS" ]] || SOURCE="$HARNESS"
[[ ! -d "$SOURCE/skills" ]] || cp -RL "$SOURCE/skills" "$TMP/skills"
[[ ! -f "$SOURCE/AGENTS.md" ]] || cp -L "$SOURCE/AGENTS.md" "$TMP/AGENTS.md"
[[ ! -d "$VIBE_HOME_SRC/prompts" ]] || cp -RL "$VIBE_HOME_SRC/prompts" "$TMP/prompts"
# The sandbox's config.toml is created once, at the first launch, from the host's config.toml with
# default_agent taken from <name>.vibe (auto-approve by default: nobody can approve in the sandbox).
# Afterwards it belongs to the operator: the launcher never rewrites it, and Vibe can persist its
# settings there. Delete it to refresh from the host's config or to apply a changed default_agent=.
copy_config() {
  local src="$VIBE_HOME_SRC/config.toml" dst="$SANDBOX_HOME/config.toml"
  # A zero-byte or root-owned config.toml is a leftover from the old mount: treat it as absent.
  if [[ -e "$dst" ]]; then
    if [[ ! -s "$dst" ]]; then
      rm -f "$dst" 2>/dev/null || true
    elif [[ ! -O "$dst" ]]; then
      rm -f "$dst" 2>/dev/null \
        || echo "vibe-sandbox: warning: $dst is not owned by you and cannot be replaced; remove it by hand" >&2
    fi
  fi
  [[ ! -e "$dst" ]] || return 0
  { printf 'default_agent = "%s"\n' "$DEFAULT_AGENT"
    [[ ! -f "$src" ]] || grep -vE '^[[:space:]]*default_agent[[:space:]]*=' "$src" || true
  } > "$TMP/config.toml"
}
copy_config
chmod -R u+w "$TMP"
# The harness path and its token only mean something when a harness is mounted.
if [[ -n "$HARNESS" ]]; then
  esc() { printf '%s' "$1" | sed 's/[][\.*^$|&]/\\&/g'; }
  HOST_FORMS=("$HARNESS")
  if $GITBASH; then HOST_FORMS+=("$("$CYGPATH" -m "$HARNESS")" "$("$CYGPATH" -w "$HARNESS")"); fi
  sed_args=(-e 's|{{OPENCODE_HARNESS_ROOT}}|/opt/harness|g')
  for form in "${HOST_FORMS[@]}"; do sed_args+=(-e "s|$(esc "$form")|/opt/harness|g"); done
  for name in skills AGENTS.md prompts; do
    [[ -e "$TMP/$name" ]] || continue
    while IFS= read -r f; do sed -i "${sed_args[@]}" "$f"; done < <(grep -rlI . "$TMP/$name" || true)
  done
fi
for name in skills AGENTS.md prompts; do
  [[ ! -e "$SANDBOX_HOME/$name" ]] || mv "$SANDBOX_HOME/$name" "$TMP/old-$name"
  [[ ! -e "$TMP/$name" ]] || mv "$TMP/$name" "$SANDBOX_HOME/$name"
done
# config.toml is created once, at the first launch; an existing one is left untouched.
[[ ! -e "$TMP/config.toml" ]] || mv "$TMP/config.toml" "$SANDBOX_HOME/config.toml"
# The agents folder is a mount point: created here, with the user's UID/GID, so Docker never creates
# it as root (a root-owned mount point would leave the sandbox home partly owned by root).
if ! $GITBASH && [[ -e "$SANDBOX_HOME/agents" && ! -O "$SANDBOX_HOME/agents" ]]; then
  rmdir "$SANDBOX_HOME/agents" 2>/dev/null \
    || echo "vibe-sandbox: warning: $SANDBOX_HOME/agents is not owned by you and is not empty; the mount may fail" >&2
fi
mkdir -p "$SANDBOX_HOME/agents"
rm -rf "$TMP"
TMP=""

# --- .git protection
# A worktree or a submodule keeps its .git in the repository that owns it: there is no hooks folder to
# create here, and only the direct path is protected.
[[ ! -d "$REPO/.git" ]] || mkdir -p "$REPO/.git/hooks"
if [[ ${#RW_REPOS[@]} -gt 0 ]]; then
  for p in "${RW_REPOS[@]}"; do
    [[ "$p" == "$REPO" || ! -d "$p/.git" ]] || mkdir -p "$p/.git/hooks"
  done
fi

# --- docker build
VIBE_VERSION=""
if command -v "$VIBE" >/dev/null 2>&1; then
  version="$("$VIBE" --version 2>/dev/null | awk 'NR==1{print $NF}')" || version=""
  if [[ "$version" =~ ^[0-9][0-9A-Za-z.+-]*$ ]]; then VIBE_VERSION="$version"; fi
fi
build=("$DOCKER" build -t vibe-sandbox --build-arg "VIBE_VERSION=$VIBE_VERSION")
! $UPGRADE || build+=(--no-cache)
"${build[@]}" "$(host "$SCRIPT_DIR")"

# --- docker run
TTY=-i
[[ ! -t 0 ]] || TTY=-it
# Mount a repository at its own absolute path. A read-write repository also gets its .git files
# read-only, when .git is a folder (a worktree or a submodule keeps its .git in the repository that
# owns it); a read-only repository is already covered by its own mount.
mount_repo() {
  local p="$1" mode="$2" h c
  h="$(host "$p")"; c="$(to_container "$h")"
  run+=(-v "$h:$c$mode")
  [[ "$mode" != ":ro" && -d "$p/.git" ]] || return 0
  run+=(-v "$h/.git/hooks:$c/.git/hooks:ro" -v "$h/.git/config:$c/.git/config:ro")
  [[ ! -e "$p/.git/config.worktree" ]] || run+=(-v "$h/.git/config.worktree:$c/.git/config.worktree:ro")
}
run=("$DOCKER" run --rm "$TTY" --name "vibe-$NAME"
  --cap-drop ALL --security-opt no-new-privileges --read-only
  --pids-limit 1024 --memory 4g
  --tmpfs /tmp:exec,size=1g --tmpfs "$C_HOME:exec,size=256m,mode=1777" --tmpfs /var/tmp)
$GITBASH || run+=(--user "$(id -u):$(id -g)")
mount_repo "$REPO" ""
if [[ ${#RO_REPOS[@]} -gt 0 ]]; then
  for p in "${RO_REPOS[@]}"; do mount_repo "$p" ":ro"; done
fi
if [[ ${#RW_REPOS[@]} -gt 0 ]]; then
  for p in "${RW_REPOS[@]}"; do [[ "$p" == "$REPO" ]] || mount_repo "$p" ""; done
fi
run+=(-v "$(host "$SANDBOX_HOME"):$C_VIBE_HOME")
H_VIBE_HOME="$(host "$VIBE_HOME_SRC")"
[[ ! -d "$VIBE_HOME_SRC/agents" ]] || run+=(-v "$H_VIBE_HOME/agents:$C_VIBE_HOME/agents:ro")
[[ -z "$HARNESS" ]] || run+=(-v "$(host "$HARNESS"):/opt/harness:ro")
run+=(-v "vibe-venv-$NAME:/venv"
  -e "HOME=$C_HOME" -e "VIBE_HOME=$C_VIBE_HOME" -e UV_CACHE_DIR=/tmp/uv-cache
  -e UV_PROJECT_ENVIRONMENT=/venv/env -e UV_PYTHON_INSTALL_DIR=/venv/python
  -e GIT_CONFIG_COUNT=1 -e GIT_CONFIG_KEY_0=safe.directory -e "GIT_CONFIG_VALUE_0=*")
GIT_NAME="$(git -C "$REPO" config user.name 2>/dev/null || true)"
GIT_EMAIL="$(git -C "$REPO" config user.email 2>/dev/null || true)"
[[ -z "$GIT_NAME" ]] || run+=(-e "GIT_AUTHOR_NAME=$GIT_NAME" -e "GIT_COMMITTER_NAME=$GIT_NAME")
[[ -z "$GIT_EMAIL" ]] || run+=(-e "GIT_AUTHOR_EMAIL=$GIT_EMAIL" -e "GIT_COMMITTER_EMAIL=$GIT_EMAIL")
read -ra cmd <<< "$CONTAINER_CMD"
exec "${run[@]}" -w "$C_REPO" vibe-sandbox "${cmd[@]}" "$@"
