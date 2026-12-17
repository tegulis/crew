# Crew

A team of AI developers running in a Docker jail: a lead chooses effort, workers from different labs compete, another lab reviews each, a judge from a lab that took no part picks.

[SPEC.md](SPEC.md) holds the design and its decisions, [PLAN.md](PLAN.md) what is built next and what is left for
later. [AGENTS.md](AGENTS.md) holds the rules for agents that work on this repository.

## Install

The host needs Docker, Git and [uv](https://docs.astral.sh/uv/).

```sh
uv tool install .
```

## Use

```sh
crew ~/code/shop                      # the jail of a project, with OpenCode and `lead`
crew --context company ~/code/shop    # bind the project to another context, then start
crew --shell ~/code/shop              # bash in the same jail
crew --maintain                       # write a context, try a prompt change, tidy memory
crew --login --context codex          # sign in to a provider that takes a login, once per context
```

The first run copies the harness to `~/.crew/shared/opencode/`, binds the project to a context and stops with
instructions for the key file. It asks for the context only when several exist. The package ships `default`, whose key
file is `~/.crew/keys/default.env` with `OPENROUTER_API_KEY`, `lyceum`, whose key file is `~/.crew/keys/lyceum.env`
with `LYCEUM_API_KEY`, and `codex`, whose key file `~/.crew/keys/codex.env` is empty. The next run builds the image,
once per version of Crew, and starts the jail.

`default` sends requests only to OpenRouter's zero-data-retention endpoints, the cheapest first, and none to Google
Vertex or OpenAI, which have Safety Retention endpoints: those may keep prompts to prevent abuse. Set "ZDR only" in
the account's privacy settings too, which excludes them at any provider. `lyceum` sends nothing for retention: under
Lyceum's terms for commercial customers, inputs and outputs of inference are not stored beyond what is technically
necessary. `codex` runs a ChatGPT Pro subscription through OpenCode's `openai` provider, and usage counts against the
plan. Its credential is a Sign in with ChatGPT login, made once with `crew --login --context codex`: every jail of
`codex` uses it, and no jail of another context can read it. There is no ZDR on this route, and a personal plan trains
by default until the account's data controls opt out. Do not use it for work that must not train a model.
[SPEC.md](SPEC.md) §3 says what is retained all the same, and how to sign in.

A project is the top of a checkout with a `.git` directory, or a directory in no repository. `crew` refuses a
subdirectory, a linked worktree, a bare repository, `/`, a directory that holds your home or Crew's state, and one
inside Crew's state.

`lead` works in levels: it answers a simple question itself, gives research to a fast worker and a reviewer, and gives
coding to two fast workers, their reviewers and a judge. Name a level or ask for more effort to go higher.

OpenCode takes no configuration from a repository, so its `opencode.json` and `.opencode/` have no effect in the jail.
Its root `AGENTS.md` is loaded.

The package owns the harness: a launch after an upgrade replaces the copy in `~/.crew/shared/opencode/`, edits
included. A context of your own starts as a copy of a shipped one (`contexts/default.jsonc`,
`contexts/lyceum.jsonc` or `contexts/codex.jsonc`) under another name and stays, also when a later version ships a
context of that name (SPEC.md §4); it holds the providers, the provider policy, a default model and a model per agent,
with its reasoning level. A provider may leave out `env` and take a login, as `codex` does: the key file is still
required, and the login is kept in the context's OpenCode database, which the context's jails share with their
sessions (SPEC.md §3).

`CREW_HOME` puts all state somewhere else than `~/.crew`, so two versions of Crew can run side by side.

## Development

```sh
uv run python -m pytest
```

The tests put a recording script in place of `docker`: they need no Docker daemon and no provider key. The tasks of
`mise.toml` wrap the same commands: `mise run test`, `mise run check`, `mise run build`, `mise run install`.

Every commit that changes code raises the version in `pyproject.toml` and is tagged `v<version>`.
