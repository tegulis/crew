"""The harness of the package and its copy on the host.

The files next to this module are OpenCode configuration, not Python: `AGENTS.md`, `opencode.jsonc`, `cli.json`,
`agents/`, `prompts/` and `contexts/`. SPEC.md §5 to §7 say what they hold.
"""

import hashlib
import shutil
from importlib import resources
from pathlib import Path

from crew import __version__
from crew.state import Home

STAMP = ".stamp"
"""The file of a copy that says which packaged harness it was made from."""

_NOT_HARNESS = shutil.ignore_patterns("__init__.py", "__pycache__")


def shipped_contexts() -> set[str]:
    """The names of the context files the package ships.

    The package owns them: it replaces them with every version, and it restores them when the harness is seeded
    again.
    """
    with resources.as_file(resources.files(__name__)) as packaged:
        return {path.stem for path in (packaged / "contexts").glob("*.jsonc")}


def sync(home: Home) -> str | None:
    """Makes the host's harness the packaged one, and returns what it did, or None when the stamp already matched.

    The package owns the harness: a copy with another stamp, or with none, is replaced whole and without asking.
    Its edits are lost. Only the context files the package does not ship stay, because they are the user's and
    nothing could replace them.
    """
    with resources.as_file(resources.files(__name__)) as packaged:
        stamp = _stamp(packaged)
        found = _read_stamp(home.harness)
        if found == stamp:
            return None
        staging = home.harness.with_name(home.harness.name + ".seeding")
        shutil.rmtree(staging, ignore_errors=True)
        shutil.copytree(packaged, staging, ignore=_NOT_HARNESS)
    (staging / "skills").mkdir(exist_ok=True)
    (staging / STAMP).write_text(stamp + "\n")

    if not home.harness.exists():
        staging.rename(home.harness)
        return f"Copied the default harness to {home.harness}."

    shipped = {f"{name}.jsonc" for name in shipped_contexts()}
    own = sorted(path.name for path in (home.harness / "contexts").glob("*.jsonc") if path.name not in shipped)
    _replace(staging, home.harness, own)
    origin = f"from Crew {found.split()[0]}" if found else "without a stamp"
    kept = f" Kept your contexts: {', '.join(Path(name).stem for name in own)}." if own else ""
    return f"Replaced the harness in {home.harness} ({origin}) by the one of Crew {__version__}.{kept}"


def _replace(staging: Path, harness: Path, own: list[str]) -> None:
    """Swaps the files of `harness` for those of `staging`, leaving the context files named in `own` in place.

    The directory itself stays: running jails have it mounted, and see the new harness with their next session.
    The old stamp goes first and the new one arrives last, so an interrupted replacement is done again.
    """
    (harness / STAMP).unlink(missing_ok=True)
    for path in sorted(harness.rglob("*"), reverse=True):
        if path.is_dir() and not path.is_symlink():
            if not any(path.iterdir()):
                path.rmdir()
        elif not (path.parent == harness / "contexts" and path.name in own):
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
