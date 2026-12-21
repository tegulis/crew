"""Crew's state on the host. The layout is SPEC.md §3."""

import hashlib
import os
import re
from dataclasses import dataclass
from pathlib import Path

from crew.errors import CrewError

CONTEXT_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
"""A context name becomes a file name: it starts with a letter or a digit and holds no path separator."""

SLUG_NAME = 48
"""The name part of a slug is cut to this many characters, so a container name stays short."""


@dataclass(frozen=True)
class Home:
    """The directory that holds all of Crew's state: `~/.crew`, or the one `CREW_HOME` names."""

    root: Path

    @classmethod
    def default(cls) -> "Home":
        named = os.environ.get("CREW_HOME")
        return cls(Path(named).expanduser().resolve() if named else Path.home() / ".crew")

    @property
    def harness(self) -> Path:
        """The OpenCode configuration every jail shares."""
        return self.root / "shared" / "opencode"

    @property
    def memory_root(self) -> Path:
        return self.root / "memory"

    @property
    def contexts(self) -> Path:
        return self.root / "contexts"

    def context_config(self, context: str) -> Path:
        """The host-only override of a context, in a directory mountable on its own."""
        return self.contexts / validate_context_name(context) / "opencode.jsonc"

    def key_file(self, context: str) -> Path:
        return self.root / "keys" / f"{validate_context_name(context)}.env"

    def memory(self, context: str) -> Path:
        return self.memory_root / validate_context_name(context)

    def system(self, context: str) -> Path:
        """The directory a jail sees as `/etc/opencode`."""
        return self.root / "system" / validate_context_name(context)

    def database(self, context: str) -> Path:
        """The directory of the context's OpenCode database: its sessions and its logins.

        Every jail of the context mounts it, and no jail of another context does.
        """
        return self.root / "db" / validate_context_name(context)

    def settings(self, context: str) -> Path:
        """The directory of the context's TUI settings, `cli.json`, which the launcher brings into each new jail.

        No jail mounts it.
        """
        return self.root / "settings" / validate_context_name(context)

    def jail_home(self, context: str, slug: str) -> Path:
        """The home of a project's jail in a context, or of the maintain jail when `slug` is "maintain".

        A context's jails see no other context's homes.
        """
        return self.root / "homes" / validate_context_name(context) / slug

    def worktrees(self, slug: str) -> Path:
        return self.root / "wt" / slug


def validate_context_name(name: str) -> str:
    """Returns the name when it can be a file name, and stops when it cannot."""
    if not CONTEXT_NAME.fullmatch(name) or ".." in name:
        raise CrewError(
            f'"{name}" is not a usable context name. It starts with a letter or a digit, '
            "and holds only letters, digits, dots, underscores and dashes."
        )
    return name


def slug(project: Path) -> str:
    """Names a project in state paths and in its container's name.

    The directory name makes it readable, the digest of the full path makes it unique, and the name is cut to
    `SLUG_NAME` characters so the container's name stays short. `project` is a resolved path.
    """
    name = re.sub(r"[^A-Za-z0-9_.-]", "-", project.name) or "root"
    digest = hashlib.sha256(os.fsencode(project)).hexdigest()[:8]
    return f"{name[:SLUG_NAME]}-{digest}"
