"""Contexts: which exist, which one a project is bound to, the models and the key file each needs."""

import json
import stat
from pathlib import Path

from crew import jsonc
from crew.errors import CrewError
from crew.state import Home, validate_context_name

DEFAULT = "default"
"""The context the package ships."""

MAINTAIN_HINT = "A context is the file contexts/<name>.jsonc of the harness, written in `crew --maintain`."


def names(home: Home) -> list[str]:
    """The contexts the harness defines, sorted."""
    return sorted(path.stem for path in (home.harness / "contexts").glob("*.jsonc"))


def require(home: Home, context: str) -> str:
    """Returns `context`, or stops when the harness does not define it."""
    validate_context_name(context)
    known = names(home)
    if context not in known:
        listed = ", ".join(known) if known else "none"
        raise CrewError(f'There is no context "{context}". Known contexts: {listed}.\n{MAINTAIN_HINT}')
    return context


def bound(home: Home, slug: str) -> str | None:
    """The context stored for a project, or None before its first launch."""
    try:
        stored = home.binding(slug).read_text().strip()
    except FileNotFoundError:
        return None
    return validate_context_name(stored) if stored else None


def bind(home: Home, slug: str, context: str) -> None:
    """Stores the context of a project for its next launch."""
    validate_context_name(context)
    binding = home.binding(slug)
    binding.parent.mkdir(parents=True, exist_ok=True)
    binding.write_text(context + "\n")


def unpinned(home: Home, context: str) -> list[str]:
    """The agents of the harness that the context gives no model to and does not disable, sorted.

    The harness declares `lead` and `maintain` as files in `agents/` and the subagents in its `opencode.jsonc`.
    Empty when a config cannot be parsed: OpenCode reports a broken config itself.
    """
    try:
        shared = jsonc.loads((home.harness / "opencode.jsonc").read_text()).get("agents", {})
        own = jsonc.loads(home.context_config(context).read_text()).get("agents", {})
        declared = {path.stem for path in (home.harness / "agents").glob("*.md")}
        declared |= {name for name, agent in shared.items() if not agent.get("disabled")}
        return sorted(name for name in declared if not {"model", "disabled"} & own.get(name, {}).keys())
    except (OSError, json.JSONDecodeError, AttributeError, TypeError):
        return []


def require_models(home: Home, context: str) -> None:
    """Stops when an agent would run on a model nobody chose for it.

    Without this an agent falls back to the context's default model, and two labs that should differ are one.
    """
    missing = unpinned(home, context)
    if missing:
        shown = ", ".join(missing[:4]) + (", …" if len(missing) > 4 else "")
        raise CrewError(
            f'The context "{context}" gives no model to {len(missing)} of the harness\'s agents: {shown}\n'
            f'Each needs "model", or "disabled": true, under "agents" in {home.context_config(context)}\n'
            f"{home.context_config(DEFAULT)} shows the shape."
        )


def expected_keys(home: Home, context: str) -> list[str]:
    """The environment variables the context's providers take their credentials from.

    Read from `providers.<id>.env` of the context's config. Empty when the config declares none or cannot be parsed:
    OpenCode reports a broken config itself.
    """
    try:
        config = jsonc.loads(home.context_config(context).read_text())
        providers = config.get("providers", {}).values()
        return [name for provider in providers for name in provider.get("env", [])]
    except (OSError, json.JSONDecodeError, AttributeError, TypeError):
        return []


def key_file(home: Home, context: str) -> Path:
    """Returns the context's key file, or stops with instructions when it is missing or wrong to read."""
    path = home.key_file(context)
    try:
        mode = path.stat().st_mode
    except FileNotFoundError:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        keys = expected_keys(home, context)
        defines = f"It must define {', '.join(keys)}. " if keys else ""
        raise CrewError(
            f'The context "{context}" has no key file. Create it with mode 600:\n\n'
            f"  install -m 600 /dev/null {path}\n\n"
            f"Write one NAME=value per line, the value without quotes. {defines}"
            "GH_TOKEN is optional: gh reads from GitHub with it."
        ) from None
    if not stat.S_ISREG(mode):
        raise CrewError(f"{path} is not a file. The key file of a context is a file with one NAME=value per line.")
    if mode & (stat.S_IRWXG | stat.S_IRWXO):
        raise CrewError(f"Group or others can access {path}. Run:\n\n  chmod 600 {path}")
    if not mode & stat.S_IRUSR:
        raise CrewError(f"The owner cannot read {path}. Run:\n\n  chmod 600 {path}")
    return path
