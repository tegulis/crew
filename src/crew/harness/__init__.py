"""The harness of the package and its copy on the host.

The files next to this module are OpenCode configuration, not Python: `AGENTS.md`, `opencode.jsonc`, `cli.json`,
`agents/`, `prompts/`, `skills/`, `scripts/` and `shipped-contexts/`. SPEC.md §5 to §7 say what they hold.
"""

import fcntl
import hashlib
import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from importlib import resources
from pathlib import Path

from crew import __version__
from crew.migration import require_separate_contexts
from crew.state import Home

STAMP = ".stamp"
"""The file of a copy that says which packaged harness it was made from."""

SHIPPED = "shipped-contexts"

_NOT_HARNESS = shutil.ignore_patterns("__init__.py", "__pycache__")


@contextmanager
def source(home: Home) -> Iterator[Path]:
    """The harness a successful launch will use, without changing the installed copy."""
    with resources.as_file(resources.files(__name__)) as packaged:
        yield home.harness if _read_stamp(home.harness) == _stamp(packaged) else packaged


def sync(home: Home) -> str | None:
    """Makes the host's harness the packaged one, and returns what it did, or None when the stamp already matched.

    The package owns the harness. User contexts are outside it. Concurrent launches share one staging directory.
    """
    home.harness.parent.mkdir(parents=True, exist_ok=True)
    with (home.harness.parent / ".opencode-sync.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return _sync(home)


def _sync(home: Home) -> str | None:
    with resources.as_file(resources.files(__name__)) as packaged:
        stamp = _stamp(packaged)
        found = _read_stamp(home.harness)
        if found == stamp:
            return None
        require_separate_contexts(home, found)
        staging = home.harness.with_name(home.harness.name + ".seeding")
        shutil.rmtree(staging, ignore_errors=True)
        shutil.copytree(packaged, staging, ignore=_NOT_HARNESS)
    (staging / "skills").mkdir(exist_ok=True)
    (staging / STAMP).write_text(stamp + "\n")

    if not home.harness.exists():
        staging.rename(home.harness)
        return f"Copied the default harness to {home.harness}."

    _replace(staging, home.harness)
    origin = f"from Crew {found.split()[0]}" if found else "without a stamp"
    return f"Replaced the harness in {home.harness} ({origin}) by the one of Crew {__version__}."


def _replace(staging: Path, harness: Path) -> None:
    """Swaps the files of `harness` for those of `staging`.

    The directory itself stays: running jails have it mounted, and see the new harness with their next session.
    The old stamp goes first and the new one arrives last, so an interrupted replacement is done again.
    """
    # Keep migration evidence until the verified legacy copies are gone, even if sync is interrupted.
    legacy = harness / "contexts"
    if legacy.is_dir() and not legacy.is_symlink():
        shutil.rmtree(legacy)
    (harness / STAMP).unlink(missing_ok=True)
    for path in sorted(harness.rglob("*"), reverse=True):
        if path.is_dir() and not path.is_symlink():
            if not any(path.iterdir()):
                path.rmdir()
        else:
            path.unlink()
    arriving = sorted(staging.rglob("*"), key=lambda path: (path.name == STAMP, path))
    for path in arriving:
        target = harness / path.relative_to(staging)
        if path.is_dir():
            target.mkdir(exist_ok=True)
        else:
            path.replace(target)
    shutil.rmtree(staging)


def _stamp(packaged: Path) -> str:
    """The version of Crew and a digest of every packaged file with its path.

    The digest makes a harness that changed without a new version, as during work on Crew itself, arrive too.
    """
    digest = hashlib.sha256()
    for path in sorted(packaged.rglob("*")):
        if path.is_file() and path.name != "__init__.py" and "__pycache__" not in path.parts:
            digest.update(path.relative_to(packaged).as_posix().encode() + b"\0" + path.read_bytes() + b"\0")
    return f"{__version__} {digest.hexdigest()[:16]}"


def _read_stamp(harness: Path) -> str | None:
    try:
        return (harness / STAMP).read_text().strip() or None
    except OSError:
        return None


def require_migrated(home: Home) -> None:
    require_separate_contexts(home, _read_stamp(home.harness))


def legacy_layout(home: Home) -> bool:
    """Whether an older maintain jail could still have a writable mount of the harness."""
    stamp = _read_stamp(home.harness) or ""
    return (home.harness / "contexts").exists() or (
        stamp.startswith(("1.", "2.")) and not (home.harness / SHIPPED).exists()
    )
