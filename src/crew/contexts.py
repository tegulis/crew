"""Context selection, model validation and credential-file preflight."""

import json
import re
import shlex
import stat
from pathlib import Path

from crew import harness, jsonc
from crew.errors import CrewError
from crew.state import CONTEXT_NAME, Home, validate_context_name

DEFAULT = "default"
"""A context of the package, and the shape the launcher shows for a context."""

ENV_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
DOCKER_LINE_BUFFER = 64 * 1024
"""Docker's Go scanner needs room for the line ending or an EOF read."""

DOCKER_SPACE = (
    "\t\n\v\f\r \u0085\u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005"
    "\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000"
)
"""Whitespace recognized by Docker's Go env-file parser."""

POLICY_ACTIONS = frozenset({
    "integration.connect", "integration.use", "mcp.use", "plugin.use", "provider.use", "skill.use", "tool.use",
    "websearch.use",
})
"""The actions of a policy statement the pinned OpenCode knows."""

MODEL = re.compile(r"[^/#]+/[^#]+(#[^#]+)?")
"""A model reference the pinned OpenCode accepts: `provider/model`, optionally `#variant`. It drops an agent whose
model does not match, and a variant the model does not offer stops the session."""


def user_config(home: Home, context: str) -> Path | None:
    """Keep a broken override selected so it fails validation instead of falling back to a shipped provider."""
    path = home.context_config(context)
    return path if path.exists() or path.is_symlink() else None


def config_path(home: Home, context: str, source: Path) -> Path:
    return user_config(home, context) or source / harness.SHIPPED / f"{validate_context_name(context)}.jsonc"


def names(home: Home, source: Path | None = None) -> list[str]:
    """The union of shipped and user context names, sorted."""
    shipped = {path.stem for path in ((source or home.harness) / harness.SHIPPED).glob("*.jsonc")}
    own = {path.name for path in home.contexts.glob("*") if CONTEXT_NAME.fullmatch(path.name) and ".." not in path.name}
    return sorted(shipped | {name for name in own if user_config(home, name) is not None})


def choose(home: Home, requested: str | None, source: Path) -> str:
    """Use an explicit context, or the sole one available. Never infer a provider from a project."""
    known = names(home, source)
    if requested is not None:
        validate_context_name(requested)
        if requested in known:
            return requested
        listed = ", ".join(known) if known else "none"
        raise CrewError(f'There is no context "{requested}". Known contexts: {listed}.')
    if len(known) == 1:
        return known[0]
    if known:
        raise CrewError(f"Choose a context with --context NAME. Available: {', '.join(known)}.")
    raise CrewError(f"No context is available. Add one on the host as {home.contexts}/<name>/opencode.jsonc.")


def _unpinned(source: Path, shared: dict, own: dict) -> list[str]:
    """The harness agents the context neither pins nor disables."""
    declared = {path.stem for path in (source / "agents").glob("*.md")}
    declared |= {name for name, agent in shared.get("agents", {}).items() if agent.get("disabled") is not True}
    given = {name for name, agent in own.items() if "model" in agent or agent.get("disabled") is True}
    return sorted(declared - given)


def require_models(home: Home, context: str, source: Path, path: Path | None = None) -> dict:
    """Stops when the context's config is broken, or an agent would run on a model nobody chose for it.

    OpenCode drops a file it cannot parse and a statement or an agent's model it does not accept, and goes on
    without them. An agent without a model falls back to the default one, and two seats that should differ are one.
    """
    shared = _read_config(home, source / "opencode.jsonc")
    path = path or config_path(home, context, source)
    config = _read_config(home, path)
    missing = _unpinned(source, shared, config.get("agents", {}))
    problems = _model_problems(config)
    if problems:
        raise _broken(home, path, "\n".join(problems))
    if missing:
        shown = ", ".join(missing[:4]) + (", …" if len(missing) > 4 else "")
        raise CrewError(
            f'The context "{context}" gives no model to {len(missing)} of the harness\'s agents: {shown}\n'
            f'Each needs "model", or "disabled": true, under "agents" in {path}\n'
            f"The shipped {DEFAULT} context shows the shape."
        )
    return config


def expected_keys(config: dict) -> list[str]:
    """The environment variables declared by the validated context's providers."""
    return sorted({name for provider in config.get("providers", {}).values() for name in provider.get("env", [])})


def _read_config(home: Home, path: Path) -> dict:
    """A config of the harness with `agents`, `providers` and `policies` of the right shape, or stops."""
    try:
        if path.is_relative_to(home.contexts) and (path.is_symlink() or not path.is_file()):
            raise _broken(home, path, "A user context must be a regular file, not a symbolic link.")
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
        if key == "providers":
            for name, provider in entries.items():
                if isinstance(provider, dict):
                    env = provider.get("env", [])
                    if not isinstance(env, list) or not all(
                        isinstance(var, str) and ENV_NAME.fullmatch(var) for var in env
                    ):
                        problems.append(f"providers.{name}.env must be a list of environment variable names.")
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
    if path.is_relative_to(home.harness):
        stamp = home.harness / harness.STAMP
        remedy = f"Fix it on the host, or delete {stamp}: the next launch restores the package's."
    else:
        remedy = "Fix it on the host." if path.is_relative_to(home.contexts) else "Reinstall Crew."
    return CrewError(f"{path} is broken, and the jail does not start.\n{problem}\n{remedy}")


def key_file(home: Home, context: str, keys: list[str]) -> Path:
    """Returns the context's key file, or stops with instructions when it is missing or wrong to read."""
    path = home.key_file(context)
    quoted = shlex.quote(str(path))
    try:
        mode = path.stat().st_mode
    except FileNotFoundError:
        if keys:
            defines, login = f"It must define {', '.join(keys)}. ", ""
        else:
            defines = "No provider of this context declares a key variable, so the file may stay empty. "
            login = (
                "\n\nA provider without a key variable takes a login, made once for the context and kept in its "
                f"database: run `crew --login --context {context}`. The jail publishes no port: when the browser "
                "lands on an address that does not load, paste that address at the prompt."
            )
        raise CrewError(
            f'The context "{context}" has no key file. Create it with mode 600:\n\n'
            f"  mkdir -p -m 700 {shlex.quote(str(path.parent))}\n"
            f"  install -m 600 /dev/null {quoted}\n\n"
            f"Write one NAME=value per line, the value without quotes. {defines}"
            f"GH_TOKEN is optional: gh reads from GitHub with it.{login}"
        ) from None
    except OSError:
        raise CrewError(f"Cannot access the key file {path}.") from None
    if not stat.S_ISREG(mode):
        raise CrewError(f"{path} is not a file. The key file of a context is a file with one NAME=value per line.")
    if mode & (stat.S_IRWXG | stat.S_IRWXO):
        raise CrewError(f"Group or others can access {path}. Run:\n\n  chmod 600 {quoted}")
    if not mode & stat.S_IRUSR:
        raise CrewError(f"The owner cannot read {path}. Run:\n\n  chmod 600 {quoted}")
    defined = _credential_names(path, {*keys, "GH_TOKEN"})
    missing = set(keys) - defined
    if missing:
        raise CrewError(f"{path}: missing a value for {', '.join(sorted(missing))}.")
    return path


def _credential_names(path: Path, allowed: set[str]) -> set[str]:
    """Validate Docker env-file lines and report only variable names, never values."""
    defined = set()
    try:
        with path.open("rb") as stream:
            for number, raw in enumerate(iter(lambda: stream.readline(DOCKER_LINE_BUFFER), b""), 1):
                if len(raw) == DOCKER_LINE_BUFFER and not raw.endswith(b"\n"):
                    raise CrewError(f"{path}:{number}: line exceeds Docker's env-file limit of 65535 bytes before LF.")
                line = raw.decode("utf-8-sig" if number == 1 else "utf-8")
                line = line.removesuffix("\n").removesuffix("\r").lstrip(DOCKER_SPACE)
                if not line or line.startswith("#"):
                    continue
                name, equals, value = line.partition("=")
                if not equals or not ENV_NAME.fullmatch(name) or "\0" in value or "\r" in value:
                    raise CrewError(f"{path}:{number}: expected NAME=value. Bare host imports are not allowed.")
                if name not in allowed:
                    raise CrewError(f"{path}:{number}: variable not declared by this context's providers or GH_TOKEN.")
                if value.strip(DOCKER_SPACE):
                    defined.add(name)
                else:
                    defined.discard(name)
    except (OSError, UnicodeError):
        raise CrewError(f"Cannot read the key file {path} as UTF-8.") from None
    return defined
