# Crew

A team of AI developers running in a Docker jail. A lead assigns a worker and an independent reviewer. When you
ask for competing attempts, a judge picks among the approved ones.

[SPEC.md](SPEC.md) holds the design and its decisions, [PLAN.md](PLAN.md) what is built next and what is left for
later. [AGENTS.md](AGENTS.md) holds the rules for agents that work on this repository.

## Install

The host needs Docker, Git and [uv](https://docs.astral.sh/uv/).

```sh
uv tool install .
```

## Use

```sh
crew --context default ~/code/shop    # OpenCode and lead in the project's jail
crew --context default --shell ~/code/shop
crew --context company --maintain      # tidy the company's memory, without a project
crew --context codex --login           # sign in once for this context
```

All launch modes require `--context` when more than one exists. Crew ships `default` (key `OPENROUTER_API_KEY`),
`lyceum` (key `LYCEUM_API_KEY`) and `codex` (login). Put the key in `~/.crew/keys/<name>.env`, mode 600, as
`NAME=value`. The `codex` file may be empty; `--login` does not use it. After preflight succeeds, Crew syncs the
harness and builds the image if needed.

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

`lead` answers simple questions itself. Coding and research start with one worker and a reviewer. Ask for competing
attempts or name level 3 or 5 to add a second attempt and a judge.

OpenCode takes no configuration from a repository, so its `opencode.json` and `.opencode/` have no effect in the jail.
Its root `AGENTS.md` is loaded.

The package replaces the read-only harness in `~/.crew/shared/opencode/` on upgrade. To make a user context, copy
one of its `shipped-contexts/*.jsonc` files to `~/.crew/contexts/<name>/opencode.jsonc` and edit it on the host. Use
a regular file, not a symbolic link. Your file takes precedence over a shipped config of the same name and uses
the same keys, login and memory. Use another name for a separate account. `--maintain` can propose config changes.

What you set in OpenCode's TUI, such as the theme or the sidebar, is kept per context in
`~/.crew/settings/<name>/cli.json` and reaches each jail of the context you start afterwards. TUI plugins and
their switches stay with the project.

`CREW_HOME` replaces `~/.crew` in these paths.

### Upgrade from Crew 1 or 2

Stop old jails before upgrading. An unmodified shipped context from a release needs no move. For each legacy file
Crew flags in `~/.crew/shared/opencode/contexts/<name>.jsonc`, move it to `~/.crew/contexts/<name>/opencode.jsonc` on
the host, keeping the name to preserve keys, login, home and memory. Create the destination directory and don't
overwrite an existing config: compare the files, keep the intended one there, and archive the other outside the
harness. If you intend to use a shipped config instead, archive the legacy override outside the harness. Crew
doesn't read old project bindings; select a context on each launch.

## Development

```sh
uv run python -m pytest
```

The tests put a recording script in place of `docker`: they need no Docker daemon and no provider key. The tasks of
`mise.toml` wrap the same commands: `mise run test`, `mise run check`, `mise run build`, `mise run install`.

Every commit that changes code raises the version in `pyproject.toml` and is tagged `v<version>`.
