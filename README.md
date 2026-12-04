# Crew

A team of AI "junior developers" for any project: a lead chooses how much effort a prompt needs, workers from
different labs compete in Git worktrees, a model of another lab reviews each, a judge from a lab that took no
part picks. Each project runs in its own container jail.

[SPEC.md](SPEC.md) holds the design and its decisions. [AGENTS.md](AGENTS.md) holds the rules for agents that work on
this repository.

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
crew --maintain                       # write a context, try a change to a prompt, tidy memory
```

The first run copies the harness to `~/.crew/shared/opencode/`, binds the project to a context and stops with
instructions for the key file. It asks for the context only when there are several. The package ships two: `default`,
whose key file is `~/.crew/keys/default.env` with `OPENROUTER_API_KEY`, and `lyceum`, whose key file is
`~/.crew/keys/lyceum.env` with `LYCEUM_API_KEY`. The next run builds the image, once per version of Crew, and starts
the jail.

The directory is the top of a checkout with a `.git` directory, or lies in no repository: `crew` refuses a
subdirectory, a linked worktree and a bare repository. It also refuses `/`, a directory that holds your home or
Crew's state, and one inside Crew's state.

`lead` works in levels: it answers a simple question itself, gives research to a fast worker and a reviewer, and
gives coding to two fast workers, their reviewers and a judge. Name a level or ask for more effort to go higher.

OpenCode takes no configuration from a repository, so its `opencode.json` and `.opencode/` have no effect in the
jail. Its root `AGENTS.md` is loaded.

The package owns the harness: a launch after an upgrade replaces the copy in `~/.crew/shared/opencode/`, edits
included. A context of your own stays. It is a copy of `contexts/default.jsonc` or `contexts/lyceum.jsonc` under
another name, and holds the providers and one model per agent.

`CREW_HOME` puts all state somewhere else than `~/.crew`. Use it to run two versions of Crew side by side.

## Development

```sh
uv run python -m pytest
```

The tests put a recording script in place of `docker`: they need no Docker daemon and no provider key. The tasks of
`mise.toml` wrap the same commands: `mise run test`, `mise run check`, `mise run build`, `mise run install`.

Every commit that changes code raises the version in `pyproject.toml` and is tagged `v<version>`.
