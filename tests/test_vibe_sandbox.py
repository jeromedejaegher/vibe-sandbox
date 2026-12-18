"""Offline tests of vibe-sandbox.sh: a copy runs against temporary folders and stub binaries."""

import os
import pty
import shutil
import subprocess
import time
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "vibe-sandbox.sh"
TOKEN = "{{OPENCODE_HARNESS_ROOT}}"


class Sandbox:
    """A fake world: the launcher's repo, a normal repo named local_llm, HOME, the host's Vibe home, the sandbox home and a repo."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.log = root / "calls.log"
        self.script_repo = root / "vibe-sandbox"
        self.script_repo.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(self.script_repo)], check=True)
        self.script = self.script_repo / "vibe-sandbox.sh"
        shutil.copy(SCRIPT, self.script)
        (self.script_repo / "Dockerfile").write_text("FROM scratch\n")
        self.home = root / "home"
        # The harness is optional: absent by default, created by add_harness() for the harness= cases.
        self.harness = self.home / "code" / "opencode_harness"
        # The host's Vibe home is the default source: skills, agents, prompts, config.toml and AGENTS.md.
        self.vibe_home = self.home / ".vibe"
        (self.vibe_home / "agents").mkdir(parents=True)
        (self.vibe_home / "prompts").mkdir()
        (self.vibe_home / "AGENTS.md").write_text("host agents\n")
        (self.vibe_home / "config.toml").write_text(
            'default_agent = "smart-approve"\n'
            'skill_paths = ["~/.vibe/skills/code", "~/.vibe/skills/tool-expert"]\n'
            '[tools.smart_approve]\nallowlist = ["read_file"]\n'
        )
        for group, name in (("code", "to-spec"), ("tool-expert", "streamlit")):
            (self.vibe_home / "skills" / group / name).mkdir(parents=True)
            (self.vibe_home / "skills" / group / name / "SKILL.md").write_text(f"# {name}\n")
        (self.vibe_home / "prompts" / "p.md").write_text(f"read {self.harness}/AGENTS.md\n")
        self.sandbox_home = root / "sbhome"
        self.sandbox_home.mkdir()
        (self.sandbox_home / ".env").write_text("MISTRAL_API_KEY=secret-key\n")
        self.llm = self.home / "code" / "local_llm"
        self.llm.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(self.llm)], check=True)
        self.repo = self.home / "code" / "proj"
        (self.repo / ".git").mkdir(parents=True)
        (self.repo / ".git" / "config").write_text("[core]\n")
        self.extra = git_dir(path=self.home / "code" / "lib")
        self.readonly = git_dir(path=self.home / "code" / "docs")
        self.worktree = self.home / "code" / "wt"
        self.worktree.mkdir()
        (self.worktree / ".git").write_text(f"gitdir: {self.repo}/.git/worktrees/wt\n")
        (self.repo / ".git" / "worktrees" / "wt").mkdir(parents=True)
        self.submodule = self.home / "code" / "sub"
        self.submodule.mkdir()
        (self.submodule / ".git").write_text(f"gitdir: {self.repo}/.git/modules/sub\n")
        (self.repo / ".git" / "modules" / "sub").mkdir(parents=True)
        self.docker = root / "docker"
        self.write_docker()
        self.screen = root / "screen"
        self.screen_log = root / "screen.log"
        self.write_screen()
        self.cygpath = root / "cygpath"
        self.cygpath.write_text(
            f'#!/bin/sh\nr=$(echo "$2" | sed "s|^{root}|C:/fake|")\n'
            'if [ "$1" = -w ]; then echo "$r" | tr / "\\\\"; else echo "$r"; fi\n'
        )
        self.cygpath.chmod(0o755)
        self.uname = root / "uname"
        self.set_uname(name="Linux")
        self.vibe = root / "vibe"
        self.vibe.write_text("#!/bin/sh\necho 'vibe 3.1.5'\n")
        self.vibe.chmod(0o755)
        self.gitconfig = root / "gitconfig"
        self.gitconfig.write_text("[user]\n\tname = Jo Test\n\temail = jo@test.local\n")

    def write_docker(self, suffix: str = "") -> None:
        """Write the docker stub: log each call; `container inspect` succeeds only when `present` exists."""
        self.docker.write_text(
            f'#!/bin/sh\necho "docker $*{suffix}" >> "{self.log}"\n'
            f'if [ "$1 $2" = "container inspect" ]; then [ -e "{self.root}/present" ]; exit $?; fi\n'
            f'if [ "$1" = "inspect" ] && [ "$2" = "--format" ]; then cat "{self.root}/started" 2>/dev/null; exit 0; fi\n'
        )
        self.docker.chmod(0o755)

    def write_screen(self) -> None:
        """Write the screen stub: log each call; `-ls` lists the session named in `session` when it exists."""
        self.screen.write_text(
            f"""#!/bin/sh
echo "screen $* IN_SCREEN=${{VIBE_SANDBOX_IN_SCREEN:-}}" >> "{self.screen_log}"
if [ "$1" = "-ls" ]; then
  [ -e "{self.root}/session" ] || {{ echo "No Sockets found in /run/screen/S-test."; exit 1; }}
  printf 'There are screens on:\\n\\t12345.%s\\t(Detached)\\n' "$(cat "{self.root}/session")"
  exit 0
fi
"""
        )
        self.screen.chmod(0o755)

    def start_session(self, name: str = "vibe-proj") -> None:
        """Pretend a screen session with that name is running."""
        (self.root / "session").write_text(f"{name}\n")

    def start_container(self, started: str = "2020-01-01T00:00:00.000000000Z") -> None:
        """Pretend the container exists, started at that RFC3339 time."""
        (self.root / "present").write_text("")
        (self.root / "started").write_text(f"{started}\n")

    def set_uname(self, name: str) -> None:
        self.uname.write_text(f"#!/bin/sh\necho {name}\n")
        self.uname.chmod(0o755)

    def add_harness(self) -> Path:
        """Create the optional harness: skills and an AGENTS.md carrying the token and its own path."""
        (self.harness / "skills" / "s").mkdir(parents=True)
        (self.harness / "AGENTS.md").write_text(f"see {TOKEN}/x and {self.harness}/y\n")
        (self.harness / "skills" / "s" / "SKILL.md").write_text(f"{TOKEN}/z {self.harness}/w\n")
        return self.harness

    def run(
        self,
        *args: str,
        repo: Path | None = None,
        env: dict[str, str] | None = None,
        stdin: int | None = None,
        upgrade: bool = False,
    ) -> subprocess.CompletedProcess:
        """Run the launcher copy on a repo (default: the fake one)."""
        target = self.repo if repo is None else repo
        full_env = {
            "PATH": "/usr/bin:/bin",
            "HOME": str(self.home),
            "DOCKER": str(self.docker),
            "UNAME": str(self.uname),
            "CYGPATH": str(self.cygpath),
            "VIBE": str(self.vibe),
            "VIBE_SANDBOX_HOME": str(self.sandbox_home),
            "VIBE_SANDBOX_IN_SCREEN": "1",
            "GIT_CONFIG_GLOBAL": str(self.gitconfig),
            "GIT_CONFIG_NOSYSTEM": "1",
            **(env or {}),
        }
        return subprocess.run(
            ["bash", str(self.script), *(["--upgrade"] if upgrade else []), str(target), *args],
            check=False,
            capture_output=True,
            text=True,
            env=full_env,
            timeout=20,
            stdin=subprocess.DEVNULL if stdin is None else stdin,
        )

    def calls(self) -> list[str]:
        """Return the logged docker calls."""
        return self.log.read_text().splitlines() if self.log.exists() else []

    def screen_calls(self) -> list[str]:
        """Return the logged screen calls."""
        return self.screen_log.read_text().splitlines() if self.screen_log.exists() else []

    def build_call(self) -> str:
        """Return the logged `docker build` call."""
        return next(c for c in self.calls() if c.startswith("docker build"))

    def run_call(self) -> str:
        """Return the single logged `docker run` call."""
        runs = [c for c in self.calls() if c.startswith("docker run")]
        assert len(runs) == 1, self.calls()
        return runs[0]


@pytest.fixture
def sb(tmp_path: Path) -> Sandbox:
    """Provide a fresh fake world."""
    return Sandbox(root=tmp_path)


def assert_refused(sb: Sandbox, result: subprocess.CompletedProcess, fragment: str) -> None:
    """Assert a non-zero exit, the fragment in stderr and no `docker run`."""
    assert result.returncode != 0
    assert fragment in result.stderr
    assert not any(c.startswith("docker run") for c in sb.calls())


def screen_env(sb: Sandbox, **extra: str) -> dict[str, str]:
    """Return the environment of a run that goes through the screen block."""
    return {"VIBE_SANDBOX_IN_SCREEN": "", "VIBE_SANDBOX_NO_SCREEN": "", "SCREEN": str(sb.screen), **extra}


def screen_actions(sb: Sandbox) -> list[str]:
    """Return the logged screen calls that act on a session, without the `-ls` probes."""
    return [c for c in sb.screen_calls() if not c.startswith("screen -ls")]


def with_terminal(sb: Sandbox, **kwargs: object) -> subprocess.CompletedProcess:
    """Run the launcher with a terminal on stdin."""
    master, slave = pty.openpty()
    try:
        return sb.run(stdin=slave, **kwargs)
    finally:
        os.close(master)
        os.close(slave)


# Refusals


def test_refuses_own_repo_itself(sb: Sandbox) -> None:
    assert_refused(sb=sb, result=sb.run(repo=sb.script_repo), fragment="own repository")


def git_dir(path: Path) -> Path:
    """Give a folder a `.git/` with a config file, so only the guard under test can refuse it."""
    (path / ".git").mkdir(parents=True, exist_ok=True)
    (path / ".git" / "config").write_text("[core]\n")
    return path


def test_refuses_own_repo_subfolder(sb: Sandbox) -> None:
    sub = git_dir(path=sb.script_repo / "sub")
    assert_refused(sb=sb, result=sb.run(repo=sub), fragment="own repository")


def test_refuses_own_repo_ancestor(sb: Sandbox) -> None:
    git_dir(path=sb.root)
    assert_refused(sb=sb, result=sb.run(repo=sb.root), fragment="own repository")


def test_refuses_own_repo_through_a_link(sb: Sandbox) -> None:
    link = sb.root / "link"
    link.symlink_to(sb.script_repo)
    assert_refused(sb=sb, result=sb.run(repo=link), fragment="own repository")


def test_protected_env_refuses(sb: Sandbox) -> None:
    first = git_dir(path=sb.home / "code" / "protected")
    second = git_dir(path=sb.home / "code" / "protected2")
    env = {"VIBE_SANDBOX_PROTECTED": f"{first}:{second}"}
    assert_refused(sb=sb, result=sb.run(repo=first, env=env), fragment="protected repository")
    assert_refused(sb=sb, result=sb.run(repo=second, env=env), fragment="protected repository")
    assert_refused(sb=sb, result=sb.run(repo=git_dir(path=first / "sub"), env=env), fragment="protected repository")
    assert_refused(sb=sb, result=sb.run(repo=git_dir(path=sb.home / "code"), env=env), fragment="protected repository")
    result = sb.run(repo=sb.repo, env=env)
    assert result.returncode == 0, result.stderr
    assert sb.run_call()


def test_protected_env_refuses_missing_path(sb: Sandbox) -> None:
    missing = sb.root / "nope"
    result = sb.run(env={"VIBE_SANDBOX_PROTECTED": str(missing)})
    assert_refused(sb=sb, result=result, fragment="protected repository")
    assert str(missing) in result.stderr


def test_local_llm_is_not_refused_by_default(sb: Sandbox) -> None:
    (sb.llm / ".env").write_text("SECRET=1\n")
    result = sb.run(repo=sb.llm)
    assert result.returncode == 0, result.stderr
    assert "warning:" in result.stderr and ".env" in result.stderr
    assert sb.run_call()


def test_refuses_home(sb: Sandbox) -> None:
    git_dir(path=sb.home)
    assert_refused(sb=sb, result=sb.run(repo=sb.home), fragment="is the home folder")


def test_refuses_filesystem_root(sb: Sandbox) -> None:
    assert_refused(sb=sb, result=sb.run(repo=Path("/")), fragment="filesystem root")


def test_refuses_empty_git_folder(sb: Sandbox) -> None:
    empty = sb.home / "code" / "empty"
    (empty / ".git").mkdir(parents=True)
    assert_refused(sb=sb, result=sb.run(repo=empty), fragment=".git/config is not a file")


def test_refuses_missing_home(sb: Sandbox) -> None:
    result = sb.run(env={"HOME": str(sb.root / "nohome")})
    assert_refused(sb=sb, result=result, fragment="does not exist")
    assert "HOME" in result.stderr


def test_refuses_non_repository(sb: Sandbox) -> None:
    plain = sb.home / "code" / "plain"
    plain.mkdir()
    assert_refused(sb=sb, result=sb.run(repo=plain), fragment="not a git repository")


def test_worktree_as_the_main_repository_is_accepted(sb: Sandbox) -> None:
    """A worktree's .git file is accepted as it is: its gitdir is not checked."""
    (sb.worktree / ".git").write_text("gitdir: /elsewhere\n")
    result = sb.run(repo=sb.worktree)
    assert result.returncode == 0, result.stderr
    call = sb.run_call()
    assert f"-v {sb.worktree}:{sb.worktree} " in call
    assert f"{sb.worktree}/.git/" not in call


def test_submodule_as_the_main_repository_is_accepted(sb: Sandbox) -> None:
    """A submodule's .git file is accepted as it is: its gitdir is not checked."""
    result = sb.run(repo=sb.submodule)
    assert result.returncode == 0, result.stderr
    call = sb.run_call()
    assert f"-v {sb.submodule}:{sb.submodule} " in call
    assert f"{sb.submodule}/.git/" not in call


@pytest.mark.parametrize("content", [None, "", "OTHER=1\n", "MISTRAL_API_KEY=\n"])
def test_refuses_missing_key(sb: Sandbox, content: str | None) -> None:
    env_file = sb.sandbox_home / ".env"
    if content is None:
        env_file.unlink()
    else:
        env_file.write_text(content)
    result = sb.run()
    assert_refused(sb=sb, result=result, fragment="MISTRAL_API_KEY")
    assert "600" in result.stderr or "umask 077" in result.stderr


# <nom>.vibe


def conf(sb: Sandbox, text: str) -> None:
    """Write the repo's `<name>.vibe` file."""
    (sb.repo.parent / "proj.vibe").write_text(text)


def with_harness(sb: Sandbox) -> Path:
    """Create the optional harness and configure it for the fake repo."""
    harness = sb.add_harness()
    conf(sb=sb, text=f"rw-repo={sb.repo}\nharness={harness}\n")
    return harness


def test_conf_unknown_key_refused(sb: Sandbox) -> None:
    conf(sb=sb, text="bogus=1\n")
    result = sb.run()
    assert_refused(sb=sb, result=result, fragment="bogus")
    assert "ro-repo" in result.stderr and "rw-repo" in result.stderr


def test_conf_data_is_refused_with_a_migration_message(sb: Sandbox) -> None:
    conf(sb=sb, text=f"data={sb.extra}\n")
    result = sb.run()
    assert_refused(sb=sb, result=result, fragment="data=")
    assert "ro-repo=" in result.stderr and "rw-repo=" in result.stderr


def test_conf_nonexistent_path_refused(sb: Sandbox) -> None:
    conf(sb=sb, text=f"rw-repo={sb.repo}\nro-repo={sb.root}/nope\n")
    assert_refused(sb=sb, result=sb.run(), fragment="does not exist")


def test_conf_without_rw_repo_is_refused_with_the_line_to_add(sb: Sandbox) -> None:
    conf(sb=sb, text=f"ro-repo={sb.extra}\n")
    result = sb.run()
    assert_refused(sb=sb, result=result, fragment="rw-repo=")
    assert f"rw-repo={sb.repo}" in result.stderr


def test_conf_rw_repo_must_list_the_main_repository(sb: Sandbox) -> None:
    conf(sb=sb, text=f"rw-repo={sb.extra}\n")
    assert_refused(sb=sb, result=sb.run(), fragment="must list the main repository")


def test_conf_ro_repo_mounted_read_only(sb: Sandbox) -> None:
    conf(sb=sb, text=f"# comment\n\nrw-repo={sb.repo}\nro-repo={sb.readonly}\n")
    result = sb.run()
    assert result.returncode == 0, result.stderr
    call = sb.run_call()
    assert f"-v {sb.readonly}:{sb.readonly}:ro" in call
    assert f"{sb.readonly}/.git/" not in call


def test_conf_rw_repo_mounted_with_git_protection(sb: Sandbox) -> None:
    (sb.extra / ".git" / "config.worktree").write_text("")
    conf(sb=sb, text=f"rw-repo={sb.repo} {sb.extra}\n")
    result = sb.run()
    assert result.returncode == 0, result.stderr
    call = sb.run_call()
    assert f"-v {sb.extra}:{sb.extra} " in call
    assert f"-v {sb.extra}/.git/hooks:{sb.extra}/.git/hooks:ro" in call
    assert f"-v {sb.extra}/.git/config:{sb.extra}/.git/config:ro" in call
    assert f"-v {sb.extra}/.git/config.worktree:{sb.extra}/.git/config.worktree:ro" in call


def test_conf_rw_repo_creates_the_hooks_folder(sb: Sandbox) -> None:
    assert not (sb.extra / ".git" / "hooks").exists()
    conf(sb=sb, text=f"rw-repo={sb.repo} {sb.extra}\n")
    assert sb.run().returncode == 0
    assert (sb.extra / ".git" / "hooks").is_dir()


def test_conf_worktree_beside_is_mounted_without_git_mounts(sb: Sandbox) -> None:
    conf(sb=sb, text=f"rw-repo={sb.repo} {sb.worktree}\n")
    result = sb.run()
    assert result.returncode == 0, result.stderr
    call = sb.run_call()
    assert f"-v {sb.worktree}:{sb.worktree} " in call
    assert f"{sb.worktree}/.git/" not in call


def test_conf_worktree_with_a_gitdir_outside_the_mounts_is_accepted(sb: Sandbox) -> None:
    """The gitdir of a listed worktree is not checked: a deliberate escape is out of scope."""
    elsewhere = git_dir(path=sb.root / "elsewhere")
    (elsewhere / ".git" / "worktrees" / "wt").mkdir(parents=True)
    (sb.worktree / ".git").write_text(f"gitdir: {elsewhere}/.git/worktrees/wt\n")
    conf(sb=sb, text=f"rw-repo={sb.repo} {sb.worktree}\n")
    result = sb.run()
    assert result.returncode == 0, result.stderr
    assert f"-v {sb.worktree}:{sb.worktree} " in sb.run_call()


def test_conf_submodule_extra_is_mounted(sb: Sandbox) -> None:
    conf(sb=sb, text=f"rw-repo={sb.repo} {sb.submodule}\n")
    result = sb.run()
    assert result.returncode == 0, result.stderr
    assert f"-v {sb.submodule}:{sb.submodule} " in sb.run_call()


def test_main_repository_with_submodules_launches(sb: Sandbox) -> None:
    (sb.repo / ".gitmodules").write_text("")
    (sb.repo / ".git" / "modules" / "m").mkdir(parents=True)
    result = sb.run()
    assert result.returncode == 0, result.stderr
    assert sb.run_call()


def test_conf_worktree_inside_the_main_repository_needs_no_listing(sb: Sandbox) -> None:
    inner = sb.repo / "wt-inner"
    inner.mkdir()
    (inner / ".git").write_text(f"gitdir: {sb.repo}/.git/worktrees/wt\n")
    conf(sb=sb, text=f"rw-repo={sb.repo}\n")
    result = sb.run()
    assert result.returncode == 0, result.stderr
    assert f"-v {sb.repo}:{sb.repo} " in sb.run_call()


def test_conf_worktree_with_a_relative_gitdir_is_resolved(sb: Sandbox) -> None:
    (sb.worktree / ".git").write_text("gitdir: ../proj/.git/worktrees/wt\n")
    conf(sb=sb, text=f"rw-repo={sb.repo} {sb.worktree}\n")
    result = sb.run()
    assert result.returncode == 0, result.stderr
    assert f"-v {sb.worktree}:{sb.worktree} " in sb.run_call()


def test_conf_rw_worktree_with_its_gitdir_in_a_read_only_repository(sb: Sandbox) -> None:
    (sb.readonly / ".git" / "worktrees" / "wt").mkdir(parents=True)
    (sb.worktree / ".git").write_text(f"gitdir: {sb.readonly}/.git/worktrees/wt\n")
    conf(sb=sb, text=f"rw-repo={sb.repo} {sb.worktree}\nro-repo={sb.readonly}\n")
    result = sb.run()
    assert result.returncode == 0, result.stderr
    call = sb.run_call()
    assert f"-v {sb.worktree}:{sb.worktree} " in call
    assert f"-v {sb.readonly}:{sb.readonly}:ro" in call


def test_conf_paths_are_not_glob_expanded(sb: Sandbox) -> None:
    conf(sb=sb, text=f"rw-repo={sb.repo}\nro-repo={sb.home}/code/l*\n")
    assert_refused(sb=sb, result=sb.run(), fragment="does not exist")


@pytest.mark.parametrize("target", ["harness", "vibe_home", "sandbox_home"])
def test_conf_extra_must_not_overlap_the_other_mounts(sb: Sandbox, target: str) -> None:
    """The harness is only a mount when harness= names one; the Vibe home and the sandbox home always are."""
    path = sb.add_harness() if target == "harness" else getattr(sb, target)
    (path / ".git").mkdir()
    (path / ".git" / "config").write_text("[core]\n")
    lines = [f"rw-repo={sb.repo} {path}"]
    if target == "harness":
        lines.append(f"harness={path}")
    conf(sb=sb, text="".join(f"{line}\n" for line in lines))
    assert_refused(sb=sb, result=sb.run(), fragment="overlaps")


def test_conf_duplicate_is_refused(sb: Sandbox) -> None:
    conf(sb=sb, text=f"rw-repo={sb.repo} {sb.extra}\nro-repo={sb.extra}\n")
    assert_refused(sb=sb, result=sb.run(), fragment="listed twice")


def test_conf_main_repository_in_ro_repo_is_refused(sb: Sandbox) -> None:
    conf(sb=sb, text=f"rw-repo={sb.repo}\nro-repo={sb.repo}\n")
    assert_refused(sb=sb, result=sb.run(), fragment="must not list the main repository")


def test_conf_successor_of_a_mounted_repository_is_refused(sb: Sandbox) -> None:
    inside = git_dir(path=sb.repo / "inner")
    conf(sb=sb, text=f"rw-repo={sb.repo} {inside}\n")
    assert_refused(sb=sb, result=sb.run(), fragment="overlap")


def test_conf_ancestor_of_a_mounted_repository_is_refused(sb: Sandbox) -> None:
    outer = git_dir(path=sb.home / "code")
    conf(sb=sb, text=f"rw-repo={sb.repo} {outer}\n")
    assert_refused(sb=sb, result=sb.run(), fragment="overlap")


def test_conf_non_git_extra_is_refused(sb: Sandbox) -> None:
    plain = sb.home / "code" / "plain"
    plain.mkdir()
    conf(sb=sb, text=f"rw-repo={sb.repo} {plain}\n")
    assert_refused(sb=sb, result=sb.run(), fragment="not a git repository")


def test_conf_bare_name_is_refused(sb: Sandbox) -> None:
    conf(sb=sb, text=f"rw-repo={sb.repo} lib\n")
    assert_refused(sb=sb, result=sb.run(), fragment="absolute")


def test_conf_path_with_a_space_is_refused(sb: Sandbox) -> None:
    spaced = sb.home / "code" / "my lib"
    spaced.mkdir()
    conf(sb=sb, text=f"rw-repo={sb.repo} {spaced}\n")
    assert_refused(sb=sb, result=sb.run(), fragment="a path with a space is refused")


def test_conf_harness_and_vibe_home_overridden(sb: Sandbox) -> None:
    other = sb.root / "otherharness"
    other.mkdir()
    ovh = sb.root / "ovh"
    (ovh / "agents").mkdir(parents=True)
    (ovh / "config.toml").write_text("y=2\n")
    conf(sb=sb, text=f"rw-repo={sb.repo}\nharness={other}\nvibe_home={ovh}\n")
    result = sb.run()
    assert result.returncode == 0, result.stderr
    call = sb.run_call()
    assert f"-v {other}:/opt/harness:ro" in call
    assert f"-v {ovh}/agents:{sb.home}/.vibe/agents:ro" in call
    assert f"{ovh}/config.toml" not in call
    text = (sb.sandbox_home / "config.toml").read_text()
    assert 'default_agent = "auto-approve"' in text and "y=2" in text
    assert result.stderr.count("warning") == 2


def test_conf_tilde_expands_for_each_path(sb: Sandbox) -> None:
    conf(sb=sb, text=f"rw-repo={sb.repo} ~/code/lib\nro-repo=~/code/docs\n")
    result = sb.run()
    assert result.returncode == 0, result.stderr
    call = sb.run_call()
    assert f"-v {sb.extra}:{sb.extra} " in call
    assert f"-v {sb.readonly}:{sb.readonly}:ro" in call


def test_conf_values_are_trimmed(sb: Sandbox) -> None:
    conf(sb=sb, text=f"  rw-repo = {sb.repo}  \n  ro-repo = ~/code/docs  \n")
    result = sb.run()
    assert result.returncode == 0, result.stderr
    assert f"-v {sb.readonly}:{sb.readonly}:ro" in sb.run_call()


@pytest.mark.parametrize("key", ["ro-repo", "rw-repo", "harness", "vibe_home"])
def test_conf_refuses_own_repo_and_home(sb: Sandbox, key: str) -> None:
    sub = git_dir(path=sb.script_repo / "sub")
    for target, fragment in ((sb.script_repo, "own repository"), (sub, "own repository"),
                             (sb.root, "own repository"), (sb.home, "is the home folder")):
        text = f"rw-repo={sb.repo} {target}\n" if key == "rw-repo" else f"rw-repo={sb.repo}\n{key}={target}\n"
        conf(sb=sb, text=text)
        assert_refused(sb=sb, result=sb.run(), fragment=fragment)


def test_conf_extra_refuses_the_filesystem_root(sb: Sandbox) -> None:
    conf(sb=sb, text=f"rw-repo={sb.repo} /\n")
    assert_refused(sb=sb, result=sb.run(), fragment="filesystem root")


def test_conf_extra_refuses_a_protected_repository(sb: Sandbox) -> None:
    conf(sb=sb, text=f"rw-repo={sb.repo} {sb.extra}\n")
    result = sb.run(env={"VIBE_SANDBOX_PROTECTED": str(sb.extra)})
    assert_refused(sb=sb, result=result, fragment="protected repository")


def test_startup_lists_each_mounted_repository_with_its_mode(sb: Sandbox) -> None:
    conf(sb=sb, text=f"rw-repo={sb.repo} {sb.extra}\nro-repo={sb.readonly}\n")
    result = sb.run()
    assert result.returncode == 0, result.stderr
    lines = result.stdout.splitlines()
    assert f"vibe-sandbox: mounting {sb.repo} (rw)" in lines
    assert f"vibe-sandbox: mounting {sb.extra} (rw)" in lines
    assert f"vibe-sandbox: mounting {sb.readonly} (ro)" in lines


def test_warns_for_each_env_of_a_mounted_repository(sb: Sandbox) -> None:
    (sb.extra / ".env").write_text("K=v\n")
    (sb.readonly / ".env").write_text("K=v\n")
    conf(sb=sb, text=f"rw-repo={sb.repo} {sb.extra}\nro-repo={sb.readonly}\n")
    result = sb.run()
    assert result.returncode == 0, result.stderr
    assert f"{sb.extra}/.env" in result.stderr
    assert f"{sb.readonly}/.env" in result.stderr


# Warnings


def test_no_warning_by_default(sb: Sandbox) -> None:
    result = sb.run()
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""


def test_no_warning_when_the_vibe_home_is_a_link(sb: Sandbox) -> None:
    real = sb.root / "realvibe"
    sb.vibe_home.rename(real)
    sb.vibe_home.symlink_to(real)
    result = sb.run()
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""


def test_warning_for_env_at_repo_root(sb: Sandbox) -> None:
    (sb.repo / ".env").write_text("K=v\n")
    result = sb.run()
    assert result.returncode == 0
    assert ".env" in result.stderr


def test_warns_for_untracked_files_of_the_main_repository(sb: Sandbox) -> None:
    """An untracked file is writable and not recoverable by git: listed, without suggesting an action."""
    subprocess.run(["git", "init", "-q", str(sb.repo)], check=True)
    (sb.repo / "notes.txt").write_text("x\n")
    result = sb.run()
    assert result.returncode == 0, result.stderr
    assert f"{sb.repo}/notes.txt is untracked" in result.stderr
    assert "not recoverable by git" in result.stderr
    assert sb.run_call()


def test_warns_for_untracked_files_of_each_rw_repo(sb: Sandbox) -> None:
    (sb.llm / "draft.md").write_text("x\n")
    conf(sb=sb, text=f"rw-repo={sb.repo} {sb.llm}\n")
    result = sb.run()
    assert result.returncode == 0, result.stderr
    assert f"{sb.llm}/draft.md is untracked" in result.stderr


def test_does_not_warn_for_untracked_files_of_a_read_only_repository(sb: Sandbox) -> None:
    (sb.llm / "draft.md").write_text("x\n")
    conf(sb=sb, text=f"rw-repo={sb.repo}\nro-repo={sb.llm}\n")
    result = sb.run()
    assert result.returncode == 0, result.stderr
    assert "draft.md" not in result.stderr


def test_untracked_warning_is_capped_at_ten_lines(sb: Sandbox) -> None:
    """A large untracked tree does not flood the terminal: ten lines, then a count."""
    subprocess.run(["git", "init", "-q", str(sb.repo)], check=True)
    for i in range(12):
        (sb.repo / f"untracked-{i}.txt").write_text("x\n")
    result = sb.run()
    assert result.returncode == 0, result.stderr
    lines = [line for line in result.stderr.splitlines() if "is untracked" in line]
    assert len(lines) == 10
    assert "2 more untracked files" in result.stderr


def test_warns_for_a_credential_helper_in_a_mounted_git_config(sb: Sandbox) -> None:
    """A credential.helper hands the sandbox a git credential: warned, never refused."""
    (sb.repo / ".git" / "config").write_text("[credential]\n\thelper = store\n")
    result = sb.run()
    assert result.returncode == 0, result.stderr
    assert "credential.helper" in result.stderr
    assert sb.run_call()


def test_warns_for_a_secret_in_a_remote_url(sb: Sandbox) -> None:
    (sb.repo / ".git" / "config").write_text(
        '[remote "origin"]\n\turl = https://user:token@example.com/x.git\n'
    )
    result = sb.run()
    assert result.returncode == 0, result.stderr
    assert "remote URL with a secret" in result.stderr
    assert sb.run_call()


# Regenerated copies


def test_world_without_harness_launches_from_the_vibe_home(sb: Sandbox) -> None:
    """~/.vibe alone is enough: skills, AGENTS.md and prompts come from it, and no harness is mounted."""
    assert not sb.harness.exists()
    result = sb.run()
    assert result.returncode == 0, result.stderr
    call = sb.run_call()
    assert "/opt/harness" not in call
    assert (sb.sandbox_home / "skills" / "code" / "to-spec" / "SKILL.md").is_file()
    assert (sb.sandbox_home / "AGENTS.md").read_text() == "host agents\n"
    assert (sb.sandbox_home / "prompts" / "p.md").is_file()
    assert "harness" not in result.stderr


def test_skills_tree_is_copied_as_is(sb: Sandbox) -> None:
    """The skills keep their tree: the host's skill_paths (~/.vibe/skills/...) resolve in the sandbox home."""
    assert sb.run().returncode == 0
    for group, name in (("code", "to-spec"), ("tool-expert", "streamlit")):
        source = sb.vibe_home / "skills" / group / name / "SKILL.md"
        copy = sb.sandbox_home / "skills" / group / name / "SKILL.md"
        assert copy.read_text() == source.read_text()


def test_config_copy_sets_auto_approve_and_keeps_the_rest(sb: Sandbox) -> None:
    """The copied config.toml defaults to auto-approve; the skill_paths and the allowlist stay the host's."""
    assert sb.run().returncode == 0
    copy = sb.sandbox_home / "config.toml"
    text = copy.read_text()
    assert text.count("default_agent") == 1
    assert 'default_agent = "auto-approve"' in text
    assert 'skill_paths = ["~/.vibe/skills/code", "~/.vibe/skills/tool-expert"]' in text
    assert 'allowlist = ["read_file"]' in text
    assert copy.stat().st_mode & 0o200, "Vibe persists its settings in the copied config.toml"


def test_existing_config_is_left_untouched(sb: Sandbox) -> None:
    """The sandbox's config.toml is created once: an existing one belongs to the operator."""
    (sb.sandbox_home / "config.toml").write_text(
        'default_agent = "smart-approve"\nmine = 1\n[tools.smart_approve]\nallowlist = ["read_file"]\n'
    )
    assert sb.run().returncode == 0
    text = (sb.sandbox_home / "config.toml").read_text()
    assert text.startswith('default_agent = "smart-approve"\n')
    assert "mine = 1" in text
    assert 'allowlist = ["read_file"]' in text


def test_existing_config_without_a_default_agent_is_left_untouched(sb: Sandbox) -> None:
    """The sandbox's config.toml is created once: an existing one is not completed."""
    (sb.sandbox_home / "config.toml").write_text("mine = 1\n")
    assert sb.run().returncode == 0
    text = (sb.sandbox_home / "config.toml").read_text()
    assert text == "mine = 1\n"


def test_conf_default_agent_sets_the_copied_config(sb: Sandbox) -> None:
    """default_agent= in <name>.vibe sets the default agent of the created config.toml."""
    conf(sb=sb, text=f"rw-repo={sb.repo}\ndefault_agent=smart-approve\n")
    assert sb.run().returncode == 0
    text = (sb.sandbox_home / "config.toml").read_text()
    assert text.startswith('default_agent = "smart-approve"\n')


def test_conf_default_agent_is_ignored_when_the_config_exists(sb: Sandbox) -> None:
    """The config.toml is created once: a later default_agent= does not rewrite it."""
    (sb.sandbox_home / "config.toml").write_text('default_agent = "ask"\n')
    conf(sb=sb, text=f"rw-repo={sb.repo}\ndefault_agent=smart-approve\n")
    assert sb.run().returncode == 0
    text = (sb.sandbox_home / "config.toml").read_text()
    assert text == 'default_agent = "ask"\n'


def test_zero_byte_config_is_replaced(sb: Sandbox) -> None:
    """A zero-byte config.toml is a leftover from the old mount: it is replaced, not kept."""
    (sb.sandbox_home / "config.toml").write_text("")
    assert sb.run().returncode == 0
    text = (sb.sandbox_home / "config.toml").read_text()
    assert text.startswith('default_agent = "auto-approve"\n')


def test_indented_default_agent_is_not_duplicated(sb: Sandbox) -> None:
    """The generated config.toml holds exactly one default_agent, even when the host indents one."""
    (sb.vibe_home / "config.toml").write_text('theme = "x"\n  default_agent = "smart-approve"\n')
    assert sb.run().returncode == 0
    text = (sb.sandbox_home / "config.toml").read_text()
    assert text.count("default_agent") == 1
    assert 'default_agent = "auto-approve"' in text


def test_conf_default_agent_rejects_an_invalid_name(sb: Sandbox) -> None:
    """default_agent= is the only guard keeping an arbitrary string out of the generated TOML."""
    conf(sb=sb, text=f"rw-repo={sb.repo}\ndefault_agent=bad\"value\n")
    result = sb.run()
    assert_refused(sb=sb, result=result, fragment="default_agent")


def test_agents_folder_is_pre_created_with_the_user_ids(sb: Sandbox) -> None:
    """agents/ is a mount point: created here, with the user's UID/GID, so Docker never creates it as root."""
    assert sb.run().returncode == 0
    agents = sb.sandbox_home / "agents"
    assert agents.is_dir()
    assert agents.stat().st_uid == os.getuid()
    assert agents.stat().st_gid == os.getgid()


def test_copies_have_no_token_nor_host_path(sb: Sandbox) -> None:
    harness = with_harness(sb=sb)
    (sb.sandbox_home / "skills").mkdir()
    (sb.sandbox_home / "skills" / "stale").write_text("old")
    assert sb.run().returncode == 0
    copies = [sb.sandbox_home / "AGENTS.md", sb.sandbox_home / "skills" / "s" / "SKILL.md",
              sb.sandbox_home / "prompts" / "p.md"]
    for copy in copies:
        text = copy.read_text()
        assert TOKEN not in text and str(harness) not in text
        assert "/opt/harness" in text
    assert not (sb.sandbox_home / "skills" / "stale").exists()
    for f in sb.sandbox_home.rglob("*"):
        if f.is_file():
            assert "secret-key" not in f.read_text() or f.name == ".env"
    assert (sb.sandbox_home / ".env").read_text() == "MISTRAL_API_KEY=secret-key\n"


def test_symlinked_sources_are_copied_not_followed(sb: Sandbox) -> None:
    harness = with_harness(sb=sb)
    real = sb.root / "realprompts"
    real.mkdir()
    (real / "p.md").write_text(f"read {harness}/AGENTS.md\n")
    shutil.rmtree(sb.vibe_home / "prompts")
    (sb.vibe_home / "prompts").symlink_to(real)
    assert sb.run().returncode == 0
    assert (real / "p.md").read_text() == f"read {harness}/AGENTS.md\n"
    copy = sb.sandbox_home / "prompts"
    assert copy.is_dir() and not copy.is_symlink()
    assert "/opt/harness" in (copy / "p.md").read_text()


def test_read_only_harness_file_is_substituted(sb: Sandbox) -> None:
    harness = with_harness(sb=sb)
    skill = harness / "skills" / "s" / "SKILL.md"
    skill.chmod(0o444)
    skill.parent.chmod(0o555)
    try:
        result = sb.run()
        assert result.returncode == 0, result.stderr
        assert TOKEN not in (sb.sandbox_home / "skills" / "s" / "SKILL.md").read_text()
    finally:
        for path in (skill.parent, sb.sandbox_home / "skills" / "s"):
            if path.exists():
                path.chmod(0o755)
        skill.chmod(0o644)


def test_running_session_leaves_copies_untouched(sb: Sandbox) -> None:
    (sb.sandbox_home / "skills").mkdir()
    (sb.sandbox_home / "skills" / "keep").write_text("mine")
    (sb.root / "present").write_text("")
    result = sb.run()
    assert result.returncode != 0
    assert "already in use" in result.stderr
    assert (sb.sandbox_home / "skills" / "keep").read_text() == "mine"
    assert not any(c.startswith(("docker build", "docker run")) for c in sb.calls())
    assert {p.name for p in sb.sandbox_home.iterdir()} == {"skills", ".env"}


# docker build and run


def test_build_passes_vibe_version(sb: Sandbox) -> None:
    sb.run()
    build = sb.build_call()
    assert "-t vibe-sandbox" in build and "--build-arg VIBE_VERSION=3.1.5" in build
    assert "--no-cache" not in build


def test_build_without_vibe_has_empty_version(sb: Sandbox) -> None:
    result = sb.run(env={"VIBE": str(sb.root / "absent")})
    assert result.returncode == 0, result.stderr
    assert "--build-arg VIBE_VERSION= " in sb.build_call() + " "


def test_build_ignores_extra_version_lines(sb: Sandbox) -> None:
    sb.vibe.write_text("#!/bin/sh\necho 'vibe 3.1.5'\necho 'update available'\n")
    assert sb.run().returncode == 0
    assert "--build-arg VIBE_VERSION=3.1.5 " in sb.build_call() + " "


def test_build_drops_invalid_version(sb: Sandbox) -> None:
    sb.vibe.write_text("#!/bin/sh\necho 'vibe not-a-version;rm'\n")
    assert sb.run().returncode == 0
    assert "--build-arg VIBE_VERSION= " in sb.build_call() + " "


def test_git_identity_read_in_the_repo(sb: Sandbox) -> None:
    subprocess.run(["git", "init", "-q", str(sb.repo)], check=True)
    subprocess.run(["git", "-C", str(sb.repo), "config", "user.email", "local@repo.test"], check=True)
    result = sb.run()
    assert result.returncode == 0, result.stderr
    assert "-e GIT_AUTHOR_EMAIL=local@repo.test" in sb.run_call()


def test_upgrade_builds_without_cache(sb: Sandbox) -> None:
    result = sb.run("--auto-approve", upgrade=True)
    assert result.returncode == 0, result.stderr
    assert "--no-cache" in sb.build_call()
    assert sb.run_call().endswith("vibe --auto-approve")


def test_run_args_linux(sb: Sandbox) -> None:
    result = sb.run("--auto-approve")
    assert result.returncode == 0, result.stderr
    call = sb.run_call()
    repo, home = sb.repo, sb.home
    for fragment in [
        "--rm", "--name vibe-proj", "--cap-drop ALL", "--security-opt no-new-privileges", "--read-only",
        "--pids-limit 1024", "--memory 4g", "--tmpfs /tmp:exec,size=1g",
        f"--tmpfs {home}:exec,size=256m,mode=1777", "--tmpfs /var/tmp",
        f"--user {os.getuid()}:{os.getgid()}",
        f"-v {repo}:{repo}", f"-v {repo}/.git/hooks:{repo}/.git/hooks:ro",
        f"-v {repo}/.git/config:{repo}/.git/config:ro",
        f"-v {sb.sandbox_home}:{home}/.vibe", f"-v {sb.vibe_home}/agents:{home}/.vibe/agents:ro",
        "-v vibe-venv-proj:/venv", f"-e HOME={home}", f"-e VIBE_HOME={home}/.vibe",
        "-e UV_CACHE_DIR=/tmp/uv-cache", "-e UV_PROJECT_ENVIRONMENT=/venv/env",
        "-e UV_PYTHON_INSTALL_DIR=/venv/python", "-e GIT_CONFIG_COUNT=1", "-e GIT_CONFIG_KEY_0=safe.directory",
        "-e GIT_CONFIG_VALUE_0=*", "-e GIT_AUTHOR_NAME=Jo Test", "-e GIT_COMMITTER_NAME=Jo Test",
        "-e GIT_AUTHOR_EMAIL=jo@test.local", "-e GIT_COMMITTER_EMAIL=jo@test.local",
    ]:
        assert fragment in call, fragment
    assert call.endswith(f"-w {repo} vibe-sandbox vibe --auto-approve")
    assert "/data" not in call and "config.worktree" not in call
    assert "/opt/harness" not in call and f"{sb.vibe_home}/config.toml" not in call
    assert "MSYS" not in call


def test_run_args_git_bash(sb: Sandbox) -> None:
    sb.set_uname(name="MINGW64_NT-10.0")
    (sb.repo / ".git" / "config.worktree").write_text("")
    conf(sb=sb, text=f"rw-repo={sb.repo}\nro-repo={sb.readonly}\n")
    result = sb.run()
    assert result.returncode == 0, result.stderr
    call = sb.run_call()
    host, cont = "C:/fake/home/code/proj", "/c/fake/home/code/proj"
    assert "--user" not in call
    for fragment in [
        f"-v {host}:{cont} ", f"-v {host}/.git/hooks:{cont}/.git/hooks:ro",
        f"-v {host}/.git/config:{cont}/.git/config:ro", f"-v {host}/.git/config.worktree:{cont}/.git/config.worktree:ro",
        "-v C:/fake/sbhome:/c/fake/home/.vibe ", "-v C:/fake/home/.vibe/agents:/c/fake/home/.vibe/agents:ro",
        "-v C:/fake/home/code/docs:/c/fake/home/code/docs:ro",
        "--tmpfs /c/fake/home:exec,size=256m,mode=1777",
        "-e HOME=/c/fake/home", "-e VIBE_HOME=/c/fake/home/.vibe",
    ]:
        assert fragment in call, fragment
    assert call.endswith(f"-w {cont} vibe-sandbox vibe")
    assert sb.build_call().endswith(" C:/fake/vibe-sandbox")


def test_git_bash_sets_msys_no_pathconv(sb: Sandbox) -> None:
    sb.set_uname(name="MINGW64_NT-10.0")
    sb.write_docker(suffix=" MSYS=$MSYS_NO_PATHCONV")
    assert sb.run().returncode == 0
    assert sb.run_call().endswith("MSYS=1")


def test_hooks_folder_created(sb: Sandbox) -> None:
    assert not (sb.repo / ".git" / "hooks").exists()
    assert sb.run().returncode == 0
    assert (sb.repo / ".git" / "hooks").is_dir()
    assert sb.run().returncode == 0


def test_git_files_of_the_main_repository_are_read_only(sb: Sandbox) -> None:
    """hooks, config and config.worktree are untracked files that run code or change git: read-only."""
    (sb.repo / ".git" / "config.worktree").write_text("")
    assert sb.run().returncode == 0
    call = sb.run_call()
    for name in ("hooks", "config", "config.worktree"):
        assert f"-v {sb.repo}/.git/{name}:{sb.repo}/.git/{name}:ro" in call, name


def test_container_command_override(sb: Sandbox) -> None:
    sb.run("-c", "id", env={"VIBE_SANDBOX_CMD": "sh"})
    assert sb.run_call().endswith(f"-w {sb.repo} vibe-sandbox sh -c id")


def test_dash_i_without_terminal(sb: Sandbox) -> None:
    sb.run()
    call = sb.run_call()
    assert " -i " in call and " -it " not in call


def test_dash_it_with_terminal(sb: Sandbox) -> None:
    result = with_terminal(sb=sb, env={"VIBE_SANDBOX_IN_SCREEN": "", "VIBE_SANDBOX_NO_SCREEN": "1"})
    assert result.returncode == 0, result.stderr
    assert " -it " in sb.run_call()


# Screen session


def test_screen_creates_the_session(sb: Sandbox) -> None:
    result = with_terminal(sb=sb, env=screen_env(sb=sb))
    assert result.returncode == 0, result.stderr
    assert screen_actions(sb=sb) == [f"screen -S vibe-proj {sb.script} {sb.repo} IN_SCREEN=1"]
    assert not any(c.startswith(("docker build", "docker run")) for c in sb.calls())


def test_screen_refusals_run_before_the_session(sb: Sandbox) -> None:
    """A refusal is printed in the operator's terminal, not in a screen window that closes at once."""
    conf(sb=sb, text=f"data={sb.extra}\n")
    result = with_terminal(sb=sb, env=screen_env(sb=sb))
    assert result.returncode != 0
    assert "no longer supported" in result.stderr
    assert screen_actions(sb=sb) == []


def test_screen_reattaches_when_session_and_container_exist(sb: Sandbox) -> None:
    sb.start_session()
    sb.start_container()
    result = with_terminal(sb=sb, env=screen_env(sb=sb))
    assert result.returncode == 0, result.stderr
    assert screen_actions(sb=sb) == ["screen -d -r 12345.vibe-proj IN_SCREEN="]
    assert not any(c.startswith(("docker build", "docker run")) for c in sb.calls())


def test_screen_reattach_rechecks_the_refusals(sb: Sandbox) -> None:
    sb.start_session()
    sb.start_container()
    result = with_terminal(sb=sb, env=screen_env(sb=sb, VIBE_SANDBOX_PROTECTED=str(sb.repo)))
    assert result.returncode != 0
    assert "protected repository" in result.stderr
    assert not any(c.startswith("screen -d -r") for c in sb.screen_calls())


def test_screen_reattaches_a_session_still_starting(sb: Sandbox) -> None:
    """A session without its container is still building it: reattach, never kill it."""
    sb.start_session()
    result = with_terminal(sb=sb, env=screen_env(sb=sb))
    assert result.returncode == 0, result.stderr
    assert screen_actions(sb=sb) == ["screen -d -r 12345.vibe-proj IN_SCREEN="]
    assert not any(c.startswith(("docker build", "docker run")) for c in sb.calls())


def test_screen_session_name_is_compared_literally(sb: Sandbox) -> None:
    dotted = git_dir(path=sb.home / "code" / "a.b")
    sb.start_session(name="vibe-axb")
    result = with_terminal(sb=sb, env=screen_env(sb=sb), repo=dotted)
    assert result.returncode == 0, result.stderr
    assert screen_actions(sb=sb) == [f"screen -S vibe-a.b {sb.script} {dotted} IN_SCREEN=1"]


def test_screen_refuses_a_container_without_session_with_the_removal_hint(sb: Sandbox) -> None:
    sb.start_container()
    result = with_terminal(sb=sb, env=screen_env(sb=sb))
    assert result.returncode != 0
    assert "docker rm -f vibe-proj" in result.stderr
    assert screen_actions(sb=sb) == []
    assert not any(c.startswith("docker rm") for c in sb.calls())


def test_in_screen_failure_waits_for_enter(sb: Sandbox) -> None:
    """Inside screen, a failed launch holds the window open until Enter, so its error stays readable."""
    sb.write_docker(suffix='"; [ "$1" = build ] && exit 3; echo "')
    master, slave = pty.openpty()
    try:
        os.write(master, b"\n")
        result = sb.run(stdin=slave)
    finally:
        os.close(master)
        os.close(slave)
    assert result.returncode == 3
    assert "press Enter" in result.stderr


def test_container_without_screen_is_refused_with_the_removal_hint(sb: Sandbox) -> None:
    sb.start_container()
    result = sb.run(env={"VIBE_SANDBOX_IN_SCREEN": "", "VIBE_SANDBOX_NO_SCREEN": "1"})
    assert result.returncode != 0
    assert "already in use" in result.stderr
    assert "docker rm -f vibe-proj" in result.stderr
    assert not any(c.startswith("docker run") for c in sb.calls())


def test_screen_upgrade_reattaches_with_a_warning(sb: Sandbox) -> None:
    sb.start_session()
    sb.start_container()
    result = with_terminal(sb=sb, env=screen_env(sb=sb), upgrade=True)
    assert result.returncode == 0, result.stderr
    assert screen_actions(sb=sb) == ["screen -d -r 12345.vibe-proj IN_SCREEN="]
    assert "--upgrade" in result.stderr
    assert not any(c.startswith("docker build") for c in sb.calls())


def test_screen_warns_when_the_conf_is_newer_than_the_container(sb: Sandbox) -> None:
    sb.start_session()
    sb.start_container(started="2020-01-01T00:00:00.000000000Z")
    conf(sb=sb, text="# note\n")
    result = with_terminal(sb=sb, env=screen_env(sb=sb))
    assert result.returncode == 0, result.stderr
    assert str(sb.repo.parent / "proj.vibe") in result.stderr
    assert "newer" in result.stderr
    assert screen_actions(sb=sb) == ["screen -d -r 12345.vibe-proj IN_SCREEN="]


def test_screen_does_not_warn_when_the_conf_is_older_than_the_container(sb: Sandbox) -> None:
    sb.start_session()
    sb.start_container(started="2099-01-01T00:00:00.000000000Z")
    conf(sb=sb, text="# note\n")
    result = with_terminal(sb=sb, env=screen_env(sb=sb))
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""


def test_screen_without_terminal_runs_directly(sb: Sandbox) -> None:
    result = sb.run(env=screen_env(sb=sb))
    assert result.returncode == 0, result.stderr
    assert "not a terminal" in result.stderr
    assert sb.screen_calls() == []
    assert sb.run_call()


def test_screen_missing_runs_directly(sb: Sandbox) -> None:
    result = sb.run(env=screen_env(sb=sb, SCREEN=str(sb.root / "no-screen")))
    assert result.returncode == 0, result.stderr
    assert "not found" in result.stderr
    assert sb.screen_calls() == []
    assert sb.run_call()


def test_no_screen_env_forces_direct(sb: Sandbox) -> None:
    result = with_terminal(sb=sb, env=screen_env(sb=sb, VIBE_SANDBOX_NO_SCREEN="1"))
    assert result.returncode == 0, result.stderr
    assert "VIBE_SANDBOX_NO_SCREEN" in result.stderr
    assert sb.screen_calls() == []
    assert sb.run_call()


def test_in_screen_skips_the_screen_block(sb: Sandbox) -> None:
    result = with_terminal(sb=sb, env={"VIBE_SANDBOX_IN_SCREEN": "1", "SCREEN": str(sb.screen)})
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    assert sb.screen_calls() == []
    assert sb.run_call()


# --- Live: the real launcher, real docker, the built image `vibe-sandbox`, a fake key (no model call)

LIVE = pytest.mark.skipif(
    os.environ.get("VIBE_SANDBOX_LIVE") != "1" or shutil.which("docker") is None,
    reason="set VIBE_SANDBOX_LIVE=1 with docker on PATH",
)
LIVE_SCREEN = pytest.mark.skipif(
    os.environ.get("VIBE_SANDBOX_LIVE") != "1" or shutil.which("docker") is None or shutil.which("screen") is None,
    reason="set VIBE_SANDBOX_LIVE=1 with docker and screen on PATH",
)


@pytest.fixture(scope="session")
def live_image() -> str:
    """Build the image `vibe-sandbox` once, pinned to the version of an already built image when there is one."""
    inspect = subprocess.run(["docker", "image", "inspect", "vibe-sandbox"], capture_output=True, check=False,
                             timeout=60)
    version = ""
    if inspect.returncode == 0:
        out = subprocess.run(["docker", "run", "--rm", "vibe-sandbox", "vibe", "--version"], capture_output=True,
                             text=True, check=False, timeout=120).stdout.split()
        version = out[-1] if out else ""
    subprocess.run(
        ["docker", "build", "-t", "vibe-sandbox", str(SCRIPT.parent), "--build-arg", f"VIBE_VERSION={version}"],
        check=True, capture_output=True, timeout=1800,
    )
    return version


def git_repo(path: Path) -> Path:
    """Create a git repository with one commit at that path, resolved so the launcher sees the same path."""
    path = path.resolve()
    path.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(path)], check=True, timeout=30)
    for key, value in (("user.name", "Jo Test"), ("user.email", "jo@test.local")):
        subprocess.run(["git", "-C", str(path), "config", key, value], check=True, timeout=30)
    (path / "f.txt").write_text("x\n")
    subprocess.run(["git", "-C", str(path), "add", "f.txt"], check=True, timeout=30)
    subprocess.run(["git", "-C", str(path), "commit", "-qm", "init"], check=True, timeout=30)
    return path


# Vibe quits on a second ctrl+c: the container command survives the first interrupt and exits on the second.
# It touches `ready` once the trap is installed, so the test never interrupts it while it is still starting.
TWO_CTRL_C = 'trap \'trap "exit 0" INT\' INT; touch ready; while :; do sleep 1; done'


class LiveWorld:
    """A temp git repo, fake harness, fake Vibe home and sandbox home, driven through the real launcher."""

    def __init__(self, root: Path, suffix: str, version: str) -> None:
        self.name = f"vsb-{suffix}"
        self.container = f"vibe-{self.name}"
        self.volume = f"vibe-venv-{self.name}"
        self.root = root.resolve()
        self.repo = git_repo(path=self.root / self.name)
        (self.repo / ".git" / "config.worktree").write_text("")
        self.sibling = self.root / "sibling-folder"
        self.sibling.mkdir()
        self.harness = self.root / "harness"
        (self.harness / "skills").mkdir(parents=True)
        (self.harness / "AGENTS.md").write_text("harness\n")
        self.vibe_home = self.root / "vibehome"
        (self.vibe_home / "skills" / "code" / "to-spec").mkdir(parents=True)
        (self.vibe_home / "skills" / "code" / "to-spec" / "SKILL.md").write_text(
            "---\nname: to-spec\ndescription: Turn the conversation into a spec.\n---\nBody.\n"
        )
        (self.vibe_home / "config.toml").write_text(
            'default_agent = "smart-approve"\nskill_paths = ["~/.vibe/skills/code"]\n'
        )
        (self.vibe_home / "agents").mkdir()
        self.sandbox_home = self.root / "sbhome"
        self.sandbox_home.mkdir()
        (self.sandbox_home / ".env").write_text("MISTRAL_API_KEY=fake\n")
        self.conf(f"rw-repo={self.repo}")
        self.screen_dir = self.root / "screendir"
        self.screen_dir.mkdir(mode=0o700)
        self.ptys: list[int] = []
        self.vibe = self.root / "vibe"
        self.vibe.write_text(f"#!/bin/sh\necho 'vibe {version}'\n" if version else "#!/bin/sh\necho vibe\n")
        self.vibe.chmod(0o755)

    def conf(self, *lines: str) -> None:
        """Write the per-repository configuration: the given lines, the harness when it exists, the Vibe home."""
        extra = [f"vibe_home={self.vibe_home}"]
        if self.harness.exists():
            extra.insert(0, f"harness={self.harness}")
        (self.root / f"{self.name}.vibe").write_text("".join(f"{line}\n" for line in (*lines, *extra)))

    def screen_env(self) -> dict[str, str]:
        """Return the environment that keeps screen's sockets inside this world."""
        return {"SCREENDIR": str(self.screen_dir), "TERM": "xterm"}

    def env(self, cmd: str, no_screen: bool = True) -> dict[str, str]:
        """Return the environment of a launcher run with the given container command."""
        env = {**os.environ, "VIBE": str(self.vibe), "VIBE_SANDBOX_HOME": str(self.sandbox_home),
               "VIBE_SANDBOX_CMD": cmd}
        env.pop("VIBE_SANDBOX_IN_SCREEN", None)
        if no_screen:
            env["VIBE_SANDBOX_NO_SCREEN"] = "1"
        else:
            env.pop("VIBE_SANDBOX_NO_SCREEN", None)
            env.update(self.screen_env())
        return env

    def launch(self, script: str) -> subprocess.CompletedProcess:
        """Run `sh -c <script>` in the container through the launcher, without screen."""
        return subprocess.run(
            ["bash", str(SCRIPT), str(self.repo), script],
            env=self.env(cmd="sh -c"), stdin=subprocess.DEVNULL, capture_output=True, text=True,
            check=False, timeout=600,
        )

    def run_vibe(self, *args: str) -> subprocess.CompletedProcess:
        """Run the real `vibe` of the image in the container through the launcher, without screen."""
        return subprocess.run(
            ["bash", str(SCRIPT), str(self.repo), *args],
            env=self.env(cmd="vibe"), stdin=subprocess.DEVNULL, capture_output=True, text=True,
            check=False, timeout=600,
        )

    def attach(self, script: str) -> subprocess.Popen:
        """Start the launcher on a terminal, so it creates or reattaches to the screen session."""
        master, slave = pty.openpty()
        self.ptys.append(master)
        process = subprocess.Popen(
            ["bash", str(SCRIPT), str(self.repo), script],
            env=self.env(cmd="sh -c", no_screen=False),
            stdin=slave, stdout=slave, stderr=slave, start_new_session=True,
        )
        os.close(slave)
        return process

    def screen(self, *args: str) -> subprocess.CompletedProcess:
        """Run the real screen against this world's socket directory."""
        return subprocess.run(["screen", *args], env={**os.environ, **self.screen_env()},
                              capture_output=True, text=True, check=False, timeout=60)

    def session_pid(self) -> str:
        """Return the pid of this world's screen session, or an empty string when it is gone."""
        for line in self.screen("-ls").stdout.splitlines():
            fields = line.split()
            if fields and fields[0].endswith(f".{self.container}"):
                return fields[0].split(".")[0]
        return ""

    def container_id(self) -> str:
        """Return the id of this world's container, or an empty string when it is gone."""
        result = subprocess.run(["docker", "inspect", "--format", "{{.Id}}", self.container],
                                capture_output=True, text=True, check=False, timeout=60)
        return result.stdout.strip() if result.returncode == 0 else ""

    def container_state(self) -> str:
        """Return the state of this world's container, or an empty string when it is gone."""
        result = subprocess.run(["docker", "inspect", "--format", "{{.State.Status}}", self.container],
                                capture_output=True, text=True, check=False, timeout=60)
        return result.stdout.strip() if result.returncode == 0 else ""

    def wait_for_container(self, timeout: float = 180) -> None:
        """Wait until this world's container runs (it exists, created, before that)."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.container_state() == "running":
                return
            time.sleep(1)
        raise AssertionError(f"container {self.container} never ran; screen -ls: {self.screen('-ls').stdout}")

    def wait_for_ready(self, timeout: float = 120) -> None:
        """Wait until the container command of this world has installed its interrupt trap."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if (self.repo / "ready").exists():
                return
            time.sleep(0.2)
        raise AssertionError(f"the container command never became ready; screen -ls: {self.screen('-ls').stdout}")

    def wait_for_container_gone(self, timeout: float = 120) -> None:
        """Wait until this world's container is gone."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if not self.container_id():
                return
            time.sleep(1)
        raise AssertionError(f"container {self.container} is still there")

    def wait_for_attached(self, timeout: float = 60) -> None:
        """Wait until a client is attached to this world's screen session."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if "(Attached)" in self.screen("-ls").stdout:
                return
            time.sleep(0.5)
        raise AssertionError(f"no client attached to {self.container}; screen -ls: {self.screen('-ls').stdout}")

    def cleanup(self) -> None:
        """Remove the screen session, the container and the venv volume of this world."""
        if shutil.which("screen") is not None:
            self.screen("-S", self.container, "-X", "quit")
        for master in self.ptys:
            os.close(master)
        self.ptys.clear()
        subprocess.run(["docker", "rm", "-f", self.container], capture_output=True, check=False, timeout=60)
        subprocess.run(["docker", "volume", "rm", "-f", self.volume], capture_output=True, check=False, timeout=60)


@pytest.fixture
def live(tmp_path: Path, request: pytest.FixtureRequest, live_image: str) -> LiveWorld:
    """Provide a live world on the built image."""
    world = LiveWorld(root=tmp_path, suffix=os.urandom(4).hex(), version=live_image)
    request.addfinalizer(world.cleanup)
    return world


def assert_ok(result: subprocess.CompletedProcess) -> None:
    """Assert a zero exit, showing both outputs otherwise."""
    assert result.returncode == 0, result.stdout + result.stderr


def stop(process: subprocess.Popen) -> None:
    """Kill a launcher client that still runs, and reap it."""
    if process.poll() is None:
        process.kill()
    process.wait(timeout=60)


@LIVE
class TestLiveSandbox:
    def test_git_protection(self, live: LiveWorld) -> None:
        result = live.launch(
            script="! (echo x >> .git/config) 2>/dev/null && ! (echo x > .git/hooks/x) 2>/dev/null"
            " && ! (echo x >> .git/config.worktree) 2>/dev/null"
            " && ! git config core.hooksPath x 2>/dev/null"
        )
        assert_ok(result=result)
        assert "hooksPath" not in (live.repo / ".git" / "config").read_text()
        assert not (live.repo / ".git" / "hooks" / "x").exists()

    def test_git_work_allowed_and_host_uid(self, live: LiveWorld) -> None:
        result = live.launch(
            script="echo y > new.txt && git add new.txt && git commit -qm c && git branch neuve"
            " && git checkout -q -b autre && echo z >> f.txt && git stash -q"
        )
        assert_ok(result=result)
        assert (live.repo / "new.txt").stat().st_uid == os.getuid()
        branches = subprocess.run(["git", "-C", str(live.repo), "branch"], capture_output=True, text=True,
                                  check=True, timeout=30).stdout
        assert "neuve" in branches and "autre" in branches

    def test_host_paths_absent(self, live: LiveWorld) -> None:
        """The host's home is a tmpfs: only the sandbox home is mounted, at $HOME/.vibe."""
        result = live.launch(
            script=f'test ! -e {live.sibling} && test ! -e {live.harness}'
            ' && test -f "$HOME/.vibe/.env" && test "$VIBE_HOME" = "$HOME/.vibe"'
            ' && test "$(stat -f -c %T "$HOME")" = tmpfs && test ! -e "$HOME/.bashrc"'
        )
        assert_ok(result=result)

    def test_read_only_mounts(self, live: LiveWorld) -> None:
        result = live.launch(
            script='! (touch "$HOME/.vibe/agents/a") 2>/dev/null && ! (touch /opt/harness/a) 2>/dev/null'
        )
        assert_ok(result=result)

    def test_sandbox_home_agents_and_config_belong_to_the_user(self, live: LiveWorld) -> None:
        """The mount point and the copied config.toml belong to the user, not to root."""
        assert_ok(result=live.launch(script="true"))
        for name in ("agents", "config.toml"):
            path = live.sandbox_home / name
            assert path.exists(), name
            assert path.stat().st_uid == os.getuid(), name
            assert path.stat().st_gid == os.getgid(), name
        text = (live.sandbox_home / "config.toml").read_text()
        assert 'default_agent = "auto-approve"' in text
        assert 'skill_paths = ["~/.vibe/skills/code"]' in text

    def test_skill_discovery(self, live: LiveWorld) -> None:
        """`vibe -p` discovers the skills copied from the host's Vibe home, without a harness.

        The fake key makes the model call fail, so the test reads the session journal, where Vibe
        records the system prompt with the skills it discovered.
        """
        shutil.rmtree(live.harness)
        live.conf(f"rw-repo={live.repo}")
        out = live.repo / "out"
        live.run_vibe("-p", "List the names of the skills available to you", "--output-dir", str(out))
        journal = "".join(p.read_text() for p in (out / "session" / "journal").glob("*.jsonl"))
        assert "to-spec" in journal, journal[:2000]

    def test_skill_discovery_with_a_harness(self, live: LiveWorld) -> None:
        """With harness=, the harness's skills are discovered."""
        skill = live.harness / "skills" / "to-spec"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text(
            "---\nname: to-spec\ndescription: Turn the conversation into a spec.\n---\nBody.\n"
        )
        live.conf(f"rw-repo={live.repo}")
        out = live.repo / "out"
        live.run_vibe("-p", "List the names of the skills available to you", "--output-dir", str(out))
        journal = "".join(p.read_text() for p in (out / "session" / "journal").glob("*.jsonl"))
        assert "to-spec" in journal, journal[:2000]

    def test_git_push_fails(self, live: LiveWorld) -> None:
        """The sandbox carries no git credential: a push to an authenticated remote fails."""
        result = live.launch(
            script='''test -z "$(git config --get credential.helper)" || exit 1
test ! -e "$HOME/.gitconfig" || exit 1
test ! -e "$HOME/.git-credentials" || exit 1
python3 - <<'PY' &
import http.server
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(401)
        self.send_header("WWW-Authenticate", "Basic realm=x")
        self.end_headers()
    def do_POST(self):
        self.send_response(401)
        self.send_header("WWW-Authenticate", "Basic realm=x")
        self.end_headers()
http.server.HTTPServer(("127.0.0.1", 8765), H).serve_forever()
PY
server=$!
sleep 1
out=$(GIT_TERMINAL_PROMPT=0 git push http://127.0.0.1:8765/x.git HEAD 2>&1)
kill $server
echo "$out" | grep -Eqi "could not read Username|terminal prompts disabled"
'''
        )
        assert_ok(result=result)

    def test_venv_in_volume_only(self, live: LiveWorld) -> None:
        (live.repo / "pyproject.toml").write_text(
            '[project]\nname = "tiny"\nversion = "0.1"\nrequires-python = ">=3.9"\ndependencies = []\n'
        )
        assert_ok(result=live.launch(script="uv sync"))
        assert not (live.repo / ".venv").exists()
        assert_ok(result=live.launch(script="test -e /venv/env"))

    def test_second_container_refused(self, live: LiveWorld) -> None:
        first = subprocess.Popen(
            ["bash", str(SCRIPT), str(live.repo), "60"],
            env=live.env(cmd="sleep"), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        try:
            for _ in range(120):
                ps = subprocess.run(["docker", "ps", "--format", "{{.Names}}"], capture_output=True, text=True,
                                    check=False, timeout=30)
                if live.container in ps.stdout.split():
                    break
                time.sleep(1)
            else:
                pytest.fail("first container never appeared")
            second = subprocess.run(
                ["bash", str(SCRIPT), str(live.repo), "1"],
                env=live.env(cmd="sleep"), stdin=subprocess.DEVNULL, capture_output=True, text=True,
                check=False, timeout=120,
            )
            assert second.returncode != 0
            assert "already in use" in second.stderr
        finally:
            subprocess.run(["docker", "stop", "-t", "1", live.container], capture_output=True, check=False,
                           timeout=60)
            first.wait(timeout=60)


@LIVE_SCREEN
class TestLiveScreen:
    def test_creates_detaches_and_reattaches(self, live: LiveWorld) -> None:
        """A disconnect detaches; the next launch reattaches to the same session, without a new docker run."""
        client = live.attach(script=TWO_CTRL_C)
        try:
            live.wait_for_container()
            live.wait_for_ready()
            pid = live.session_pid()
            assert pid, live.screen("-ls").stdout
            container = live.container_id()
            live.screen("-d", live.container)
            client.wait(timeout=120)
            assert live.container_id() == container, "a detach must leave the container running"
            client = live.attach(script="true")
            live.wait_for_attached()
            assert client.poll() is None, "the launcher did not stay attached to the session"
            assert live.session_pid() == pid, "the launcher created a second session"
            assert live.container_id() == container, "the launcher started a second container"
        finally:
            stop(process=client)

    def test_two_ctrl_c_quit_the_session_and_remove_the_container(self, live: LiveWorld) -> None:
        """Two ctrl+c quit Vibe: the container exits, is removed, and the screen session ends."""
        client = live.attach(script=TWO_CTRL_C)
        try:
            live.wait_for_container()
            live.wait_for_ready()
            assert live.session_pid(), live.screen("-ls").stdout
            live.screen("-S", live.container, "-X", "stuff", "\x03")
            time.sleep(2)
            assert live.container_id(), "one ctrl+c must not quit Vibe"
            live.screen("-S", live.container, "-X", "stuff", "\x03")
            live.wait_for_container_gone()
            assert live.session_pid() == "", "the screen session outlived the container"
            client.wait(timeout=120)
        finally:
            stop(process=client)


@LIVE
class TestLiveMounts:
    def test_extra_repositories_mounted_read_only_and_read_write(self, live: LiveWorld) -> None:
        """An extra rw-repo= is writable; an extra ro-repo= is readable and refuses writes."""
        extra = git_repo(path=live.root / "extra")
        readonly = git_repo(path=live.root / "readonly")
        (readonly / "note.txt").write_text("readable\n")
        live.conf(f"rw-repo={live.repo} {extra}", f"ro-repo={readonly}")
        result = live.launch(
            script=f"echo y > {extra}/written.txt && ! (echo y > {readonly}/written.txt) 2>/dev/null"
            f" && cat {readonly}/note.txt"
        )
        assert_ok(result=result)
        assert (extra / "written.txt").read_text() == "y\n"
        assert not (readonly / "written.txt").exists()
        assert "readable" in result.stdout

    def test_extra_read_write_repository_keeps_its_git_files_read_only(self, live: LiveWorld) -> None:
        """An extra rw-repo= gets the same .git protection as the main repository."""
        extra = git_repo(path=live.root / "extra")
        live.conf(f"rw-repo={live.repo} {extra}")
        result = live.launch(
            script=f"! (echo x >> {extra}/.git/config) 2>/dev/null"
            f" && ! (echo x > {extra}/.git/hooks/x) 2>/dev/null"
            f" && ! git -C {extra} config core.hooksPath x 2>/dev/null"
            f" && echo y > {extra}/written.txt"
        )
        assert_ok(result=result)
        assert "hooksPath" not in (extra / ".git" / "config").read_text()
        assert not (extra / ".git" / "hooks" / "x").exists()
        assert (extra / "written.txt").read_text() == "y\n"

    def test_config_worktree_of_an_rw_repo_is_read_only(self, live: LiveWorld) -> None:
        """The .git/config.worktree of an rw-repo= is read-only, like its .git/config."""
        extra = git_repo(path=live.root / "extra")
        (extra / ".git" / "config.worktree").write_text("")
        live.conf(f"rw-repo={live.repo} {extra}")
        result = live.launch(
            script=f"! (echo x >> {extra}/.git/config.worktree) 2>/dev/null"
            f" && test ! -s {extra}/.git/config.worktree"
        )
        assert_ok(result=result)
        assert (extra / ".git" / "config.worktree").read_text() == ""

    def test_worktree_beside_is_mounted_and_its_gitdir_reachable(self, live: LiveWorld) -> None:
        """A worktree beside the main repository mounts through rw-repo=, its gitdir reachable in the main one."""
        worktree = live.root / "wt"
        subprocess.run(["git", "-C", str(live.repo), "worktree", "add", "-q", str(worktree), "-b", "wt"],
                       check=True, timeout=60)
        live.conf(f"rw-repo={live.repo} {worktree}")
        result = live.launch(script=f"echo y > {worktree}/written.txt && git -C {worktree} status --porcelain")
        assert_ok(result=result)
        assert (worktree / "written.txt").read_text() == "y\n"
        assert "written.txt" in result.stdout
