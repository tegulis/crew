"""What a jail mounts and exports, and the `docker run` that starts it. The layout is SPEC.md §3."""

import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from crew.state import Home, slug

JAIL_HOME = "/home/crew"
HARNESS = f"{JAIL_HOME}/.config/opencode"
MEMORY = f"{JAIL_HOME}/.crew"
SYSTEM_CONFIG = "/etc/opencode"
MAINTAIN = "maintain"

OPENCODE = ["opencode", "--standalone"]
"""A private OpenCode server per jail: a container has no background service to share."""

SHELL = ["bash"]


@dataclass(frozen=True)
class Mount:
    """A bind mount of a host path into the jail."""

    source: Path
    target: str
    readonly: bool = False

    def argument(self) -> str:
        """The value of `docker run --mount`. Docker reads it as one CSV record, so a path with a comma is quoted."""
        fields = ["type=bind", f"source={self.source}", f"target={self.target}"]
        if self.readonly:
            fields.append("readonly")
        return ",".join(_csv(value) for value in fields)


def _csv(value: str) -> str:
    if any(character in value for character in ',"\n'):
        return '"' + value.replace('"', '""') + '"'
    return value


@dataclass(frozen=True)
class Limits:
    """What a jail may use of the Docker host: 3/8 of its CPUs, half of its memory and 1024 processes.

    Several jails run side by side, and none of them may starve the host.
    """

    cpus: int
    memory: int
    processes: int = 1024

    @classmethod
    def of(cls, host_cpus: int, host_memory: int) -> "Limits":
        return cls(cpus=max(1, host_cpus * 3 // 8), memory=host_memory // 2)

    def arguments(self) -> list[str]:
        """Memory in bytes. Half of the limit is reserved: under pressure Docker shrinks a jail to that first."""
        return [
            "--cpus", str(self.cpus),
            "--memory", str(self.memory),
            "--memory-reservation", str(self.memory // 2),
            "--pids-limit", str(self.processes),
        ]


CONFINEMENT = ["--cap-drop", "ALL", "--security-opt", "no-new-privileges:true"]
"""A jail holds no capability and gains none: no setuid binary lifts the user `crew`."""


@dataclass(frozen=True)
class Jail:
    """One container: its name, where it starts, what it sees and what its environment holds."""

    name: str
    workdir: str
    key_file: Path
    mounts: list[Mount]
    env: dict[str, str] = field(default_factory=dict)
    labels: dict[str, str] = field(default_factory=dict)
    uid: int = field(default_factory=os.getuid)
    gid: int = field(default_factory=os.getgid)

    def run_arguments(self, image: str, command: list[str], tty: bool, limits: Limits) -> list[str]:
        """The arguments of `docker run`.

        The keys reach the jail through `--env-file`, so they never appear in a process list. The jail runs as the
        caller's uid and gid, which the image was built with, and its labels say what manages it. `TERM` and
        `COLORTERM` are passed on from the caller's terminal.
        """
        arguments = ["run", "--rm", "--init", "--interactive"]
        if tty:
            arguments.append("--tty")
        arguments += ["--name", self.name, "--user", f"{self.uid}:{self.gid}", *CONFINEMENT, *limits.arguments()]
        for label, value in self.labels.items():
            arguments += ["--label", f"{label}={value}"]
        arguments += ["--workdir", self.workdir, "--env-file", str(self.key_file)]
        for name, value in self.env.items():
            arguments += ["--env", f"{name}={value}"]
        arguments += ["--env", "TERM", "--env", "COLORTERM"]
        for mount in self.mounts:
            arguments += ["--mount", mount.argument()]
        return [*arguments, image, *command]


def project_jail(home: Home, project: Path, context: str, key_file: Path) -> Jail:
    """The jail of a project, after creating what it mounts.

    `project` is a resolved path. The project and its worktrees are mounted at their host paths, so a worktree is
    valid on both sides.
    """
    name = slug(project)
    worktrees = home.worktrees(name)
    worktrees.mkdir(parents=True, exist_ok=True)
    _prepare_jail_home(home.jail_home(name))
    _prepare_memory(home.memory(context))
    _link_system_config(home, context)

    mounts = [Mount(project, str(project))]
    git = project / ".git"
    if git.is_dir():
        # Closes two ways to make Git on the host run code of the jail. Others stay open (SPEC.md §8).
        for protected in (git / "config", git / "hooks"):
            if protected.exists():
                mounts.append(Mount(protected, str(protected), readonly=True))
    mounts += [
        Mount(worktrees, str(worktrees)),
        Mount(home.jail_home(name), JAIL_HOME),
        Mount(home.harness, HARNESS, readonly=True),
        Mount(home.system(context), SYSTEM_CONFIG, readonly=True),
        Mount(home.memory(context), MEMORY),
    ]
    env = {
        "CREW_CONTEXT": context,
        "CREW_AGENT": "lead",
        "CREW_WT_DIR": str(worktrees),
        # The harness names the project's instructions with it.
        "CREW_PROJECT": str(project),
        **_opencode_env(),
        **_tokensave_env(),
        **git_identity(project),
    }
    labels = {"crew.managed": "true", "crew.context": context, "crew.project": name}
    return Jail(f"crew-{name}", str(project), key_file, mounts, env, labels)


def maintain_jail(home: Home, context: str, key_file: Path) -> Jail:
    """The jail of `crew --maintain`: no project, the harness and the memory of every context writable.

    The context decides the keys and the models of the session.
    """
    home.memory_root.mkdir(parents=True, exist_ok=True)
    _prepare_jail_home(home.jail_home(MAINTAIN))
    _prepare_memory(home.memory(context))
    _link_system_config(home, context)
    mounts = [
        Mount(home.jail_home(MAINTAIN), JAIL_HOME),
        Mount(home.harness, HARNESS),
        Mount(home.system(context), SYSTEM_CONFIG, readonly=True),
        Mount(home.memory_root, MEMORY),
    ]
    env = {"CREW_CONTEXT": context, "CREW_AGENT": MAINTAIN, **_opencode_env(), **_tokensave_env()}
    labels = {"crew.managed": "true", "crew.context": context, "crew.mode": MAINTAIN}
    return Jail(f"crew-{MAINTAIN}", MEMORY, key_file, mounts, env, labels)


def git_identity(project: Path) -> dict[str, str]:
    """The host's effective `user.name` and `user.email` for the project, as the variables Git reads.

    `GIT_AUTHOR_*` and `GIT_COMMITTER_*` name author and committer. `GIT_CONFIG_*` makes `git config` answer with the
    same identity, which rules for agents ask for, without a write to a config file. What the host does not define is
    left out: `git commit` then fails in the jail, and `lead` asks.
    """
    identity = {}
    settings = []
    for key, suffix in (("user.name", "NAME"), ("user.email", "EMAIL")):
        try:
            result = subprocess.run(["git", "-C", str(project), "config", key], capture_output=True, text=True)
        except FileNotFoundError:
            return {}
        value = result.stdout.strip()
        if result.returncode == 0 and value:
            identity[f"GIT_AUTHOR_{suffix}"] = value
            identity[f"GIT_COMMITTER_{suffix}"] = value
            settings.append((key, value))
    for index, (key, value) in enumerate(settings):
        identity[f"GIT_CONFIG_KEY_{index}"] = key
        identity[f"GIT_CONFIG_VALUE_{index}"] = value
    if settings:
        identity["GIT_CONFIG_COUNT"] = str(len(settings))
    return identity


def _opencode_env() -> dict[str, str]:
    """OpenCode offers no model but those of the context, and reads no configuration from a project.

    A repository's `opencode.json` or `.opencode/` would otherwise replace agents, permissions and provider URLs.
    """
    return {"OPENCODE_DISABLE_FREE_MODELS": "1", "OPENCODE_DISABLE_PROJECT_CONFIG": "1"}


def _tokensave_env() -> dict[str, str]:
    """Tokensave keeps its index and its configuration in the jail's home: it writes nothing into a checkout."""
    return {
        "TOKENSAVE_STATE_DIR": f"{JAIL_HOME}/.local/state/tokensave",
        "TOKENSAVE_USER_CONFIG_DIR": f"{JAIL_HOME}/.config/tokensave",
    }


def _prepare_jail_home(jail_home: Path) -> None:
    """Creates the home and the mount points inside it. Docker would create missing ones as root."""
    for target in (HARNESS, MEMORY, f"{JAIL_HOME}/.config/tokensave", f"{JAIL_HOME}/.local/state/tokensave"):
        (jail_home / Path(target).relative_to(JAIL_HOME)).mkdir(parents=True, exist_ok=True)


def _prepare_memory(memory: Path) -> None:
    (memory / "notes").mkdir(parents=True, exist_ok=True)
    for name in ("preferences.md", "runs.jsonl"):
        (memory / name).touch()


def _link_system_config(home: Home, context: str) -> None:
    """Fills `system/<context>/`, OpenCode's system config in the jail, with links into the harness mount.

    `opencode.json` is the harness's config and `agents` its agents, which the system layer ranks above the global
    one. `opencode.jsonc` is the context's config, and OpenCode ranks it above `opencode.json`. The links dangle on
    the host and resolve in the jail. A replaced file is then seen by running jails, which a bind mount of a single
    file would not allow.
    """
    directory = home.system(context)
    directory.mkdir(parents=True, exist_ok=True)
    links = {
        "opencode.json": f"{HARNESS}/opencode.jsonc",
        "opencode.jsonc": f"{HARNESS}/contexts/{context}.jsonc",
        "agents": f"{HARNESS}/agents",
    }
    for name, target in links.items():
        link = directory / name
        if not (link.is_symlink() and os.readlink(link) == target):
            link.unlink(missing_ok=True)
            link.symlink_to(target)
