"""The harness of the package and its copy on the host.

The files next to this module are OpenCode configuration, not Python: `AGENTS.md`, `opencode.jsonc`, `cli.json`,
`agents/`, `prompts/`, `skills/`, `scripts/` and `contexts/`. SPEC.md §5 to §7 say what they hold.
"""

import hashlib
import shutil
from importlib import resources
from pathlib import Path

from crew import __version__
from crew.state import Home

STAMP = ".stamp"
"""The file of a copy that says which packaged harness it was made from."""

PLACED = ".contexts"
"""The file of a copy that names the contexts the package placed there, one per line."""

PLACED_BEFORE_THE_LIST = frozenset({"default", "lyceum"})
"""The contexts every version shipped from the first with `lyceum` up to the first that writes `PLACED`."""

ASIDE = ".shipped"
"""The suffix of a shipped context file placed beside a context of the user's with the same name."""

_NOT_HARNESS = shutil.ignore_patterns("__init__.py", "__pycache__")


def owned_contexts(home: Home) -> set[str]:
    """The names of the context files in the host's copy that the package owns.

    Those the copy's `PLACED` names, or for a copy without that file, `PLACED_BEFORE_THE_LIST`.
    """
    placed = _read_placed(home.harness)
    return set(PLACED_BEFORE_THE_LIST) if placed is None else placed


def sync(home: Home) -> str | None:
    """Makes the host's harness the packaged one, and returns what it did, or None when the stamp already matched.

    The package owns the harness: a copy with another stamp, or with none, is replaced whole and without asking.
    Its edits are lost. The user's context files stay: those `owned_contexts` does not name. When the package ships a context under
    the name of one of the user's, the user's stays and the shipped one arrives beside it as `<name>.jsonc.shipped`,
    which is no context: projects bound to the name keep the user's keys, memory and providers.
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
    shipped = {path.stem for path in (staging / "contexts").glob("*.jsonc")}
    owned = owned_contexts(home)
    own = sorted(
        path.stem
        for path in (home.harness / "contexts").glob("*.jsonc")
        if path.stem not in shipped or path.stem not in owned
    )
    clashing = [name for name in own if name in shipped]
    for name in clashing:
        (staging / "contexts" / f"{name}.jsonc").rename(staging / "contexts" / f"{name}.jsonc{ASIDE}")
    (staging / PLACED).write_text("".join(f"{name}\n" for name in sorted(shipped.difference(clashing))))
    (staging / STAMP).write_text(stamp + "\n")

    if not home.harness.exists():
        staging.rename(home.harness)
        return f"Copied the default harness to {home.harness}."

    _replace(staging, home.harness, [f"{name}.jsonc" for name in own])
    origin = f"from Crew {found.split()[0]}" if found else "without a stamp"
    kept = f" Kept your contexts: {', '.join(own)}." if own else ""
    for name in clashing:
        kept += (
            f" Crew {__version__} ships a context {name} too: yours stays, and the shipped one is "
            f"{home.harness / 'contexts' / f'{name}.jsonc{ASIDE}'}."
        )
    return f"Replaced the harness in {home.harness} ({origin}) by the one of Crew {__version__}.{kept}"


def _replace(staging: Path, harness: Path, own: list[str]) -> None:
    """Swaps the files of `harness` for those of `staging`, leaving the context files named in `own` in place.

    The directory itself stays: running jails have it mounted, and see the new harness with their next session.
    The old stamp goes first and the new one arrives last, so an interrupted replacement is done again. The old
    `PLACED` stays until the new one replaces it, so that one tells the user's contexts apart.
    """
    (harness / STAMP).unlink(missing_ok=True)
    for path in sorted(harness.rglob("*"), reverse=True):
        if path.is_dir() and not path.is_symlink():
            if not any(path.iterdir()):
                path.rmdir()
        elif path != harness / PLACED and not (path.parent == harness / "contexts" and path.name in own):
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


def _read_placed(harness: Path) -> set[str] | None:
    """The names of the contexts the package placed in the copy, or None when the copy does not say."""
    try:
        return set((harness / PLACED).read_text().split())
    except OSError:
        return None


def _read_stamp(harness: Path) -> str | None:
    try:
        return (harness / STAMP).read_text().strip() or None
    except OSError:
        return None
