"""What a jail mounts and exports, and the `docker run` that starts it. The layout is SPEC.md §3."""

import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from crew import harness
from crew.errors import CrewError
from crew.state import Home, slug

JAIL_HOME = "/home/crew"
HARNESS = f"{JAIL_HOME}/.config/opencode"
MEMORY = f"{JAIL_HOME}/.crew"
SYSTEM_CONFIG = "/etc/opencode"
USER_CONFIG = "/etc/crew-context"
DATABASE = "/var/lib/opencode"
"""Where a jail sees the directory of its context's OpenCode database. Outside the home, Docker creates the mount
point in the container, not in a home on the host."""
MAINTAIN = "maintain"
LOGIN = "login"

OPENCODE = ["opencode", "--standalone"]
"""A private OpenCode server per jail: a container has no background service to share."""

SHELL = ["bash"]

SIGN_IN = ["opencode", "auth", "login", "--standalone"]
"""OpenCode's login. Without `--standalone` it starts OpenCode's background service, which writes
`~/.config/opencode/service.json` and fails on the read-only harness mount."""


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
    key_file: Path | None
    mounts: list[Mount]
    env: dict[str, str] = field(default_factory=dict)
    labels: dict[str, str] = field(default_factory=dict)
    uid: int = field(default_factory=os.getuid)
    gid: int = field(default_factory=os.getgid)

    def run_arguments(self, image: str, command: list[str], tty: bool, limits: Limits) -> list[str]:
        """The arguments of `docker run`.

        The keys reach the jail through `--env-file`, so they never appear in a process list; a jail without a key
        file gets none. The jail runs as the caller's uid and gid, which the image was built with, and its labels say
        what manages it. `TERM` and `COLORTERM` are passed on from the caller's terminal.
        """
        arguments = ["run", "--rm", "--init", "--interactive"]
        if tty:
            arguments.append("--tty")
        arguments += ["--name", self.name, "--user", f"{self.uid}:{self.gid}", *CONFINEMENT, *limits.arguments()]
        for label, value in self.labels.items():
            arguments += ["--label", f"{label}={value}"]
        arguments += ["--workdir", self.workdir]
        if self.key_file is not None:
            arguments += ["--env-file", str(self.key_file)]
        for name, value in self.env.items():
            arguments += ["--env", f"{name}={value}"]
        arguments += ["--env", "TERM", "--env", "COLORTERM"]
        for mount in self.mounts:
            arguments += ["--mount", mount.argument()]
        return [*arguments, image, *command]


def project_jail(home: Home, project: Path, context: str, key_file: Path, *, override: Path | None = None) -> Jail:
    """The jail of a project, after creating what it mounts.

    `project` is a resolved path. The project and its worktrees are mounted at their host paths, so a worktree is
    valid on both sides.
    """
    name = slug(project)
    worktrees = home.worktrees(name)
    mounts = [Mount(project, str(project))]
    git = project / ".git"
    if git.is_dir():
        # Closes two ways to make Git on the host run code of the jail. Others stay open (SPEC.md §8).
        for protected in (git / "config", git / "hooks"):
            if protected.exists():
                mounts.append(Mount(protected, str(protected), readonly=True))
        for record in hidden_worktree_records(git, (project, worktrees)):
            mounts.append(Mount(record, str(record), readonly=True))

    worktrees.mkdir(parents=True, exist_ok=True)
    _prepare_jail_home(home.jail_home(context, name))
    _prepare_memory(home.memory(context))
    _prepare_database(home, context)
    mounts += [
        Mount(worktrees, str(worktrees)),
        Mount(home.jail_home(context, name), JAIL_HOME),
        *_config_mounts(home, context, override),
        Mount(home.memory(context), MEMORY),
        Mount(home.database(context), DATABASE),
    ]
    env = {
        "CREW_CONTEXT": context,
        "CREW_AGENT": "lead",
        "CREW_WT_DIR": str(worktrees),
        # The harness names the project's instructions with it.
        "CREW_PROJECT": str(project),
        **_opencode_env(),
        **_tokensave_env(),
        **git_env(project),
    }
    labels = {"crew.managed": "true", "crew.context": context, "crew.project": name}
    return Jail(container_name(project=project), str(project), key_file, mounts, env, labels)


def maintain_jail(home: Home, context: str, key_file: Path, *, override: Path | None = None) -> Jail:
    """The jail of `crew --maintain`: no project, read-only config, and writable context memory.

    The context decides the keys, the models and the home of the session. Its memory is mounted at
    `~/.crew/<context>/`, the path the prompts name, and no other context's memory is: it would reach the providers
    of this context.
    """
    memory = f"{MEMORY}/{context}"
    jail_home = home.jail_home(context, MAINTAIN)
    _prepare_jail_home(jail_home)
    (jail_home / Path(memory).relative_to(JAIL_HOME)).mkdir(exist_ok=True)
    _prepare_memory(home.memory(context))
    _prepare_database(home, context)
    mounts = [
        Mount(jail_home, JAIL_HOME),
        *_config_mounts(home, context, override),
        Mount(home.memory(context), memory),
        Mount(home.database(context), DATABASE),
    ]
    env = {"CREW_CONTEXT": context, "CREW_AGENT": MAINTAIN, **_opencode_env(), **_tokensave_env()}
    labels = {"crew.managed": "true", "crew.context": context, "crew.mode": MAINTAIN}
    return Jail(container_name(mode=MAINTAIN, context=context), MEMORY, key_file, mounts, env, labels)


def login_jail(home: Home, context: str, *, override: Path | None = None) -> Jail:
    """The jail of `crew --login`: OpenCode's login, which it keeps in the context's database.

    It mounts no project, no memory, no home and no key file: what OpenCode leaves in the home goes with the
    container. The harness and the context's config are mounted as in the other jails, so OpenCode knows a provider
    that only the context declares.
    """
    _prepare_database(home, context)
    mounts = [
        *_config_mounts(home, context, override),
        Mount(home.database(context), DATABASE),
    ]
    env = {"CREW_CONTEXT": context, **_opencode_env()}
    labels = {"crew.managed": "true", "crew.context": context, "crew.mode": LOGIN}
    return Jail(container_name(mode=LOGIN, context=context), JAIL_HOME, None, mounts, env, labels)


def container_name(*, project: Path | None = None, mode: str = "", context: str = "") -> str:
    """The project owns its container name across contexts; projectless modes name the context."""
    return f"crew-{slug(project)}" if project is not None else f"crew-{mode}-{context}"


def hidden_worktree_records(git: Path, mounted: tuple[Path, ...]) -> list[Path]:
    """The records in `.git/worktrees` of the linked worktrees that lie outside `mounted`.

    The jail does not see such a worktree, so to Git there it looks deleted: `git gc`, `git worktree prune` and
    `git worktree remove` delete its record, and on the host the worktree then answers "not a git repository". A
    read-only mount keeps the record. The record names its worktree in `gitdir`; a record without a readable one is
    kept too.

    A jail can write `.git`, so no mount may follow a link out of it: the launch stops when `.git/worktrees` is a
    link, and a record that resolves outside `.git/worktrees` is left out.
    """
    records = git / "worktrees"
    if records.is_symlink():
        raise CrewError(
            f"{records} is a symbolic link. The jail mounts the records of linked worktrees from there read-only and "
            "would follow the link out of the repository.\n"
            "Remove the link, or replace it with the directory it points to, and start again."
        )
    if not records.is_dir():
        return []
    own = git.resolve() / "worktrees"
    inside = [path.resolve() for path in mounted]
    hidden = []
    for record in sorted(records.iterdir()):
        if record.is_symlink() or not record.is_dir() or record.resolve().parent != own:
            continue
        try:
            worktree = (record / (record / "gitdir").read_text().strip()).resolve().parent
        except (OSError, ValueError):
            worktree = None
        if worktree is None or not any(worktree.is_relative_to(path) for path in inside):
            hidden.append(record)
    return hidden


GIT_SETTINGS = {
    # No `git gc` or `git maintenance` runs on its own after a commit, a merge or a fetch.
    "gc.auto": "0",
    "maintenance.auto": "false",
    # A `git gc` that runs anyway keeps the record of a worktree the jail does not see.
    "gc.worktreePruneExpire": "never",
}
"""Git settings of every project jail. They protect the records of worktrees that no mount keeps read-only, such
as one the user adds while the jail runs."""


def git_identity(project: Path) -> dict[str, str]:
    """The host's effective `user.name` and `user.email` for the project. What the host does not define is left
    out: `git commit` then fails in the jail, and `lead` asks."""
    identity = {}
    for key in ("user.name", "user.email"):
        try:
            result = subprocess.run(["git", "-C", str(project), "config", key], capture_output=True, text=True)
        except FileNotFoundError:
            return {}
        value = result.stdout.strip()
        if result.returncode == 0 and value:
            identity[key] = value
    return identity


def git_env(project: Path) -> dict[str, str]:
    """The identity and the settings of Git in the jail, as the variables Git reads.

    `GIT_AUTHOR_*` and `GIT_COMMITTER_*` name author and committer. `GIT_CONFIG_*` carries `GIT_SETTINGS` and makes
    `git config` answer with the same identity, which rules for agents ask for, without a write to a config file.
    Git ranks these variables above every config file.
    """
    identity = git_identity(project)
    env = {}
    for key, suffix in (("user.name", "NAME"), ("user.email", "EMAIL")):
        if key in identity:
            env[f"GIT_AUTHOR_{suffix}"] = env[f"GIT_COMMITTER_{suffix}"] = identity[key]
    settings = {**GIT_SETTINGS, **identity}
    for index, (key, value) in enumerate(settings.items()):
        env[f"GIT_CONFIG_KEY_{index}"] = key
        env[f"GIT_CONFIG_VALUE_{index}"] = value
    env["GIT_CONFIG_COUNT"] = str(len(settings))
    return env


def _opencode_env() -> dict[str, str]:
    """OpenCode offers no model but those of the context, reads no configuration from a project, and keeps its
    database in the context's directory.

    A repository's `opencode.json` or `.opencode/` would otherwise replace agents, permissions and provider URLs.
    """
    return {
        "OPENCODE_DISABLE_FREE_MODELS": "1",
        "OPENCODE_DISABLE_PROJECT_CONFIG": "1",
        "OPENCODE_DB": f"{DATABASE}/opencode.db",
    }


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


def _prepare_database(home: Home, context: str) -> None:
    """Creates the directory of the context's database, readable by the user alone: it holds the logins.

    OpenCode creates the database, but not its directory: without one its server does not start.
    """
    home.database(context).mkdir(mode=0o700, parents=True, exist_ok=True)


def _prepare_memory(memory: Path) -> None:
    (memory / "notes").mkdir(parents=True, exist_ok=True)
    for name in ("preferences.md", "runs.jsonl"):
        (memory / name).touch()


def _config_mounts(home: Home, context: str, override: Path | None) -> list[Mount]:
    """Mount the shared harness and only the selected host override, if any, read-only.

    `opencode.json` is the harness's config and `agents` its agents, which the system layer ranks above the global
    one. `opencode.jsonc` links to the context. Keep separate link directories so selecting an override later
    doesn't redirect a running jail to a mount it lacks. Directory mounts let running jails see file replacements.
    """
    directory = home.system(context) / ("user" if override is not None else "shipped")
    directory.mkdir(parents=True, exist_ok=True)
    target_config = (
        f"{USER_CONFIG}/opencode.jsonc"
        if override is not None
        else f"{HARNESS}/{harness.SHIPPED}/{context}.jsonc"
    )
    links = {
        "opencode.json": f"{HARNESS}/opencode.jsonc",
        "opencode.jsonc": target_config,
        "agents": f"{HARNESS}/agents",
    }
    for name, target in links.items():
        link = directory / name
        if not (link.is_symlink() and os.readlink(link) == target):
            link.unlink(missing_ok=True)
            link.symlink_to(target)
    mounts = [Mount(home.harness, HARNESS, readonly=True), Mount(directory, SYSTEM_CONFIG, readonly=True)]
    if override is not None:
        mounts.append(Mount(override.parent, USER_CONFIG, readonly=True))
    return mounts
