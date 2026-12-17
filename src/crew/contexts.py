"""Contexts: which exist, which one a project is bound to, the models and the key file each needs."""

import json
import re
import stat
from pathlib import Path

from crew import harness, jsonc
from crew.errors import CrewError
from crew.state import Home, validate_context_name

DEFAULT = "default"
"""A context of the package, and the shape the launcher shows for a context."""

MAINTAIN_HINT = "A context is the file contexts/<name>.jsonc of the harness, written in `crew --maintain`."

POLICY_ACTIONS = frozenset({
    "integration.connect", "integration.use", "mcp.use", "plugin.use", "provider.use", "skill.use", "tool.use",
    "websearch.use",
})
"""The actions of a policy statement the pinned OpenCode knows."""

MODEL = re.compile(r"[^/#]+/[^#]+(#[^#]+)?")
"""A model reference the pinned OpenCode accepts: `provider/model`, optionally `#variant`. It drops an agent whose
model does not match, and a variant the model does not offer stops the session."""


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
    Stops when one of the two configs is missing or does not hold what OpenCode accepts.
    """
    shared = _read_config(home, home.harness / "opencode.jsonc")
    own = _read_config(home, home.context_config(context)).get("agents", {})
    declared = {path.stem for path in (home.harness / "agents").glob("*.md")}
    declared |= {name for name, agent in shared.get("agents", {}).items() if agent.get("disabled") is not True}
    given = {name for name, agent in own.items() if "model" in agent or agent.get("disabled") is True}
    return sorted(declared - given)


def require_models(home: Home, context: str) -> None:
    """Stops when the context's config is broken, or an agent would run on a model nobody chose for it.

    OpenCode drops a file it cannot parse and a statement or an agent's model it does not accept, and goes on
    without them. An agent without a model falls back to the default one, and two seats that should differ are one.
    """
    missing = unpinned(home, context)
    path = home.context_config(context)
    config = _read_config(home, path)
    problems = _model_problems(config)
    if problems:
        raise _broken(home, path, "\n".join(problems))
    if missing:
        shown = ", ".join(missing[:4]) + (", …" if len(missing) > 4 else "")
        raise CrewError(
            f'The context "{context}" gives no model to {len(missing)} of the harness\'s agents: {shown}\n'
            f'Each needs "model", or "disabled": true, under "agents" in {path}\n'
            f"{home.context_config(DEFAULT)} shows the shape."
        )


def expected_keys(home: Home, context: str) -> list[str]:
    """The environment variables the context's providers take their credentials from.

    Read from `providers.<id>.env` of the context's config. Empty when the config declares none or cannot be read:
    `require_models` reports that.
    """
    try:
        config = jsonc.loads(home.context_config(context).read_text())
        providers = config.get("providers", {}).values()
        return [name for provider in providers for name in provider.get("env", [])]
    except (OSError, ValueError, AttributeError, TypeError):
        return []


def _read_config(home: Home, path: Path) -> dict:
    """A config of the harness with `agents`, `providers` and `policies` of the right shape, or stops."""
    try:
        config = jsonc.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise _broken(home, path, "The file is missing.") from None
    except (OSError, ValueError) as error:
        raise _broken(home, path, f"It does not parse: {error}") from None
    problems = _shape_problems(config)
    if problems:
        raise _broken(home, path, "\n".join(problems))
    return config


def _shape_problems(config: object) -> list[str]:
    if not isinstance(config, dict):
        return ["It is not an object."]
    problems = []
    for key in ("agents", "providers"):
        entries = config.get(key, {})
        if not isinstance(entries, dict):
            problems.append(f'"{key}" is not an object.')
            continue
        problems += [
            f"{key}.{name} is not an object." for name, value in entries.items() if not isinstance(value, dict)
        ]
    policies = config.get("policies", [])
    if not isinstance(policies, list):
        return [*problems, '"policies" is not a list.']
    problems += [
        f"policies[{index}] is not a statement: {json.dumps(statement)}"
        for index, statement in enumerate(policies)
        if not _is_statement(statement)
    ]
    return problems


def _is_statement(statement: object) -> bool:
    """Whether OpenCode keeps a policy statement: it drops any other one, which may be the one that denies."""
    if not isinstance(statement, dict):
        return False
    action, resource, effect = (statement.get(key) for key in ("action", "resource", "effect"))
    return (
        isinstance(action, str) and action in POLICY_ACTIONS
        and isinstance(resource, str) and resource != ""
        and effect in ("allow", "deny")
    )


def _model_problems(config: dict) -> list[str]:
    """What is wrong with the models a context names: the default `model`, and each agent's `model` and `disabled`."""
    providers = config.get("providers", {})
    named = {"model": config["model"]} if "model" in config else {}
    problems = []
    for name, agent in config.get("agents", {}).items():
        if "model" in agent:
            named[f"agents.{name}.model"] = agent["model"]
        if not isinstance(agent.get("disabled", False), bool):
            problems.append(f"agents.{name}.disabled is neither true nor false.")
    for where, model in named.items():
        if not isinstance(model, str) or not MODEL.fullmatch(model):
            problems.append(f'{where} is not a "provider/model" or "provider/model#variant": {json.dumps(model)}')
            continue
        provider = model.partition("/")[0]
        if provider not in providers:
            problems.append(f'{where} names the provider "{provider}", which "providers" does not list.')
    return problems


def _broken(home: Home, path: Path, problem: str) -> CrewError:
    if path.parent == home.harness or _shipped(home, path):
        stamp = home.harness / harness.STAMP
        remedy = f"Fix it on the host, or delete {stamp}: the next launch restores the package's."
    else:
        remedy = "Fix it on the host, or in `crew --maintain --context <another one>`."
    return CrewError(f"{path} is broken, and the jail does not start.\n{problem}\n{remedy}")


def _shipped(home: Home, path: Path) -> bool:
    """Whether the package owns the file: it ships the context and replaces it with every version."""
    return path.parent == home.harness / "contexts" and path.stem in harness.owned_contexts(home)


def key_file(home: Home, context: str) -> Path:
    """Returns the context's key file, or stops with instructions when it is missing or wrong to read."""
    path = home.key_file(context)
    try:
        mode = path.stat().st_mode
    except FileNotFoundError:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        keys = expected_keys(home, context)
        if keys:
            defines, login = f"It must define {', '.join(keys)}. ", ""
        else:
            defines = "No provider of this context declares a key variable, so the file may stay empty. "
            login = (
                "\n\nA provider without a key variable takes a login, made once in each jail of the context and kept "
                "in its home: run `opencode auth login` in `crew --shell <project>`, and in "
                f"`crew --shell --maintain --context {context}` for the maintain session. The jail publishes no port: "
                "when the browser lands on an address that does not load, paste that address at the prompt."
            )
        raise CrewError(
            f'The context "{context}" has no key file. Create it with mode 600:\n\n'
            f"  install -m 600 /dev/null {path}\n\n"
            f"Write one NAME=value per line, the value without quotes. {defines}"
            f"GH_TOKEN is optional: gh reads from GitHub with it.{login}"
        ) from None
    if not stat.S_ISREG(mode):
        raise CrewError(f"{path} is not a file. The key file of a context is a file with one NAME=value per line.")
    if mode & (stat.S_IRWXG | stat.S_IRWXO):
        raise CrewError(f"Group or others can access {path}. Run:\n\n  chmod 600 {path}")
    if not mode & stat.S_IRUSR:
        raise CrewError(f"The owner cannot read {path}. Run:\n\n  chmod 600 {path}")
    return path
