"""Guard the one-time move of user contexts out of the pre-3.0 harness."""

import hashlib

from crew.errors import CrewError
from crew.state import Home, validate_context_name

# Inclusive version ranges and SHA-256 digests of the context files in the release tags.
_RELEASES = {
    "default": (
        ("1.0.0", "1.0.1", "8fb96fcaec6a2ce54ff20acecc6e45f7cbf72794b5e741cc719fa1cd6abedbee"),
        ("1.0.2", "1.0.3", "64e8b783c1532a9495955df25a482d539743fdb1cf9e845c48054300ca7fa461"),
        ("1.0.4", "1.0.12", "5e7d8dd471a42d3914b3e9a594e30c26ab3c738e1199ccb8b10590b11b3726ab"),
        ("2.0.0", "2.0.4", "17c3d42a8947725da905a0edaa42728b4dfa5f6e053d11e0fe832481e47ddc04"),
        ("2.0.5", "2.0.5", "89233b075d57b05cbfb9740b424766a3c6f771ffb34d56daa335a2bfe0b645b5"),
        ("2.0.6", "2.0.7", "38ca3f1b306e9d6fc42681589312055786a5d2f302a6316ea12d8ec818068066"),
        ("2.0.8", "2.0.18", "f6d12888b4c219ed0a1ecac79b19cc3d01018b654dcf32d78c66740b0e470e16"),
    ),
    "lyceum": (
        ("1.0.12", "1.0.12", "6f3240144052b838a59f09b908b63905bfc099d294f43d2034d83f4f0fdf3da5"),
        ("2.0.0", "2.0.5", "abcb2df61a3c6fc08a83f98a993849e5042f0d38ec69cb97070f51845fd4dc8a"),
        ("2.0.6", "2.0.7", "775ab4bf8be66978b110687a9e4fda8a4b300ee279ce9b5eaaadb0fbe0d94d98"),
        ("2.0.8", "2.0.18", "dc98fee5a7749a0f518ad26c757c7064c90d794675e62898bbe319aeebc8a45d"),
    ),
    "codex": (
        ("2.0.16", "2.0.16", "4b3b9b06dbdbe7dc3e97d1b37a9f7361d8ceb71b20213103ee789f11784f4eac"),
        ("2.0.17", "2.0.17", "a2b03cd68fab42be65798407963b56099923b1c004615fa6be96cbf20cfaeb96"),
        ("2.0.18", "2.0.18", "ac8bb408b40f291eaffb42965be591cef24f7cf4dbbd3e80894f57dabc16a3bd"),
    ),
}


def _version(text: str) -> tuple[int, ...]:
    try:
        return tuple(map(int, text.split(".")))
    except ValueError:
        return ()


def require_separate_contexts(home: Home, stamp: str | None) -> None:
    """Refuse to replace a legacy config unless this release can identify it as unmodified and shipped."""
    legacy = home.harness / "contexts"
    configs = sorted(legacy.glob("*.jsonc"))
    if not configs:
        return
    version = _version((stamp or "").partition(" ")[0])
    try:
        placed = set((home.harness / ".contexts").read_text().split())
    except FileNotFoundError:
        # Older copies had no list. A shipped hash alone is insufficient for a name they did not own.
        placed = {"default", "lyceum"} if version < (2, 0, 11) else set()
    except (OSError, UnicodeError):
        placed = set()

    moves = []
    for path in configs:
        if path.stem in placed and path.is_file() and not path.is_symlink():
            ranges = _RELEASES.get(path.stem, ())
            expected = next((digest for lo, hi, digest in ranges if _version(lo) <= version <= _version(hi)), None)
            try:
                if expected and hashlib.sha256(path.read_bytes()).hexdigest() == expected:
                    continue
            except OSError:
                pass
        try:
            target = home.context_config(validate_context_name(path.stem))
        except CrewError:
            target = home.contexts / "<valid-name>" / "opencode.jsonc"
        moves.append(f"  {path} → {target}")
    if moves:
        raise CrewError(
            "Crew 3 cannot replace the old harness while it holds these context files. Stop old jails, then move "
            "each file on the host as shown (create the destination directories and do not overwrite existing "
            "files). If a file is no longer needed, archive it outside the harness instead.\n"
            + "\n".join(moves)
        )
