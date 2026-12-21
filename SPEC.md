# SPEC: Crew, jailed multi-model agent teams

A Python launcher that starts Docker jails, the container image they run, and the Markdown and JSON configuration
for OpenCode.

## 1. Goal

A team of AI developers you can point at any project, personal or company work.

- `lead` chooses a tier per task. The default coding run has one worker and an independent reviewer. When the
  user opts into competition, a judge from a seat that took no part can choose among approved attempts (§6).
- Work happens in external Git worktrees inside a per-project container jail. Nothing Crew-specific is written into a
  repository.
- Company and personal work use separate keys, models and memory.

## 2. Non-goals

- No fork of OpenCode, no plugin, no host services.
- No Docker inside jails, no egress allowlist, no enterprise sandboxing.
- No budget enforcement: the provider caps spending.
- No pushing, PR creation, issue queue or multi-user features.
- No provider switching in the middle of a run.
- No guarantees enforced by code inside the jail. Flow rules are prompts; the hard boundaries are mounts and which keys
  are present.

## 3. Architecture

```
HOST
├─ ~/.crew/keys/<context>.env        provider keys for that context (mode 600)
├─ ~/.crew/contexts/<context>/       opencode.jsonc: user config, edited on the host
├─ ~/.crew/shared/opencode/          HARNESS: AGENTS.md, opencode.jsonc, cli.json, agents/, prompts/,
│                                    skills/, scripts/, shipped-contexts/<context>.jsonc
├─ ~/.crew/system/<context>/{user,shipped}/  links to harness and selected context config
├─ ~/.crew/memory/<context>/         preferences.md, notes/, runs.jsonl
├─ ~/.crew/db/<context>/             OpenCode's database of the context: sessions, logins (mode 700)
├─ ~/.crew/settings/<context>/       cli.json: the TUI's settings of the context (mode 700)
├─ ~/.crew/homes/<context>/<slug>/   private home per context and project (snapshots, logs, caches, indexes,
│                                    .config/opencode-settings/)
├─ ~/.crew/homes/<context>/maintain/ the home of the context's maintain jail
└─ ~/.crew/wt/<slug>/                run directories: external worktrees, research answers

JAIL (one per project; user `crew` with host uid)
  <project>                 (same host path)  rw
  <project>/.git/config, <project>/.git/hooks ro   (when .git is a directory)
  <project>/.git/worktrees/<id>              ro   (each whose worktree lies outside these mounts)
  ~/.crew/wt/<slug>         (same host path)  rw
  /home/crew                ← homes/<context>/<slug>
  /home/crew/.config/opencode ← shared/opencode                   ro
  /etc/opencode             ← system/<context>/{user,shipped}     ro
  /etc/crew-context         ← contexts/<context> (user only)      ro
  /home/crew/.crew          ← memory/<context>                    rw
  /var/lib/opencode         ← db/<context>                        rw
  env: keys/<context>.env, CREW_PROJECT, CREW_WT_DIR, CREW_CONTEXT, CREW_AGENT, OPENCODE_DB, OPENCODE_CONFIG_DIR,
       OPENCODE_DISABLE_FREE_MODELS, OPENCODE_DISABLE_PROJECT_CONFIG, TOKENSAVE_STATE_DIR, TOKENSAVE_USER_CONFIG_DIR,
       GIT_AUTHOR_NAME/EMAIL, GIT_COMMITTER_NAME/EMAIL, GIT_CONFIG_COUNT/KEY_<n>/VALUE_<n> (identity, gc settings)
```

- **`CREW_HOME`** names another directory than `~/.crew`. Two versions of Crew that are compared need one each:
  sharing it, both run whichever harness was installed last.
- **Context** = one key file + one model config + one memory directory + one OpenCode database + its jails' homes.
  Names come from the union of shipped configs and user configs. A user config wins on the same name. The package
  ships `default` (every model through
  OpenRouter), `lyceum` (Lyceum serverless inference) and `codex` (a ChatGPT Pro subscription through OpenCode's
  `openai` provider, signed in with ChatGPT). A provider whose key is not in the context's key
  file, or whose login is not in the context's database, cannot be used from that jail. A `provider.use` policy of
  the harness denies every provider and the context's allows its own: when OpenCode drops a context it cannot read,
  as a running jail would with a file broken meanwhile, no provider is left.
- **Login providers.** A provider that declares no `env` takes a login instead of a key, as `codex` does. The key
  file is still required, mode 600, and may stay empty (`GH_TOKEN` is optional). OpenCode keeps the login in the
  context's database (below): one login serves every jail of the context, and no jail of another context sees it.
  `crew --login --context <name>` makes it: a jail of the context runs `opencode auth login --standalone` (§10.2)
  with the harness, the context's config and its database, and no project, memory, home or key file. The launcher's
  stop for a missing key file names the command. For `codex`, choose OpenAI and "Sign in with ChatGPT", open the link
  in a browser on the host and allow token sharing, which OpenCode requires. The browser then lands on an address in
  the jail, which publishes no port: paste that address at OpenCode's prompt (§10.12).
- **Data retention.** Each shipped context sends what its provider lets a request set for zero data retention, or
  nothing when it lets none. A context of yours carries its own. The query of a web search is outside it (below).
  - `default`. OpenRouter serves a model from many providers, some of which store prompts or train on them. The
    context merges a `provider` object into every request (`providers.openrouter.body`): `zdr: true` and
    `data_collection: "deny"` admit only endpoints of OpenRouter's zero-data-retention list that train on nothing,
    and `sort: "price"` tries them cheapest first, so the price of a seat is known (MODELS.md). A model without such
    an endpoint cannot hold a seat there. The list includes Safety Retention endpoints, which may keep prompts to
    prevent abuse, and no request field excludes them as a class. `ignore` therefore names the providers that have
    them, `google-vertex` and `openai`, which drops their other endpoints too. A Safety Retention endpoint of another
    provider stays admitted until the account's privacy settings say "ZDR only": set that for company work.
  - "ZDR only" is set in the OpenRouter account's privacy settings or in a guardrail. Two switches let OpenRouter store
    content, both off by default: "Input & Output Logging" in the workspace's Observability settings and "OpenRouter
    Use of Inputs/Outputs" in its privacy settings. No setting ends OpenRouter's screening for CSAM, which may keep
    what it flags, and ZDR admits an endpoint's in-memory prompt cache.
  - `lyceum`. Lyceum documents no request parameter and no account setting for retention, so the context sends none.
    Section 5.2 of its terms, for commercial customers: inputs and outputs of inference are processed to generate the
    result, not stored beyond what is technically necessary and not used for training. Its legal page adds that
    prompt prefixes stay cached in GPU memory until newer requests replace them, and that usage records and system
    logs hold no prompt or response.
  - `codex`. This is a personal-plan login (above), not the API, so no ZDR setting is available and no request
    field sets one: the context sends no `body`. Usage counts against the plan, so sessions report no cost (§6).
    Personal Free, Plus and Pro accounts share content for training by default; the opt-out is Settings -> Data
    controls -> "Improve the model for everyone", or the Privacy Portal, which Codex on a personal account follows.
    Do not use this context for work that must not train a model.
- **The harness declares the agents, a context gives them models.** `opencode.jsonc` declares every subagent of §5
  with its prompt and permissions. A context config holds the providers, the policy, a default `model` and one model
  per agent: a context of yours stays valid when a prompt or a permission changes. The design relies on OpenCode
  merging the two (§10.3).
- **No project config.** All jails set `OPENCODE_DISABLE_PROJECT_CONFIG`: a repository's `opencode.json` or
  `.opencode/` could otherwise replace agents, permissions and provider URLs, and start plugins and MCP servers with
  the keys in reach. The switch drops the project's instructions too, so the harness names `$CREW_PROJECT/AGENTS.md`
  in `instructions`. A nested `AGENTS.md` or `CLAUDE.md` still loads when an agent reads a file in or below its
  directory. A root `CLAUDE.md` and the repository's skills, commands and agents do not load.
- **System config through links.** OpenCode ranks `/etc/opencode` above the global config, so the harness is in both.
  `opencode.json` there links to the harness's `opencode.jsonc`, `agents` to `agents/`, and `opencode.jsonc`, which
  ranks highest, to the selected config in the harness or the separate read-only user context directory. Directory
  mounts let running jails see file replacements on their next session. Adding or removing an override changes
  which directory is mounted, so that change takes a fresh launch.
- **TUI settings per context.** OpenCode's TUI saves what the user sets (theme, sidebar) in `cli.json` by renaming
  a new file over it in its global config directory (§10.2), which must therefore be writable. So each project and
  maintain jail has its own, `~/.config/opencode-settings` in its home, named by `OPENCODE_CONFIG_DIR`, with a link
  to each entry of the harness, which keeps the global layer of `~/.config/opencode`. At each launch the newest
  `cli.json` of the context's homes and of `settings/<context>` becomes the store and the new jail's, without
  `plugins` (TUI plugins and their switches), which stays in its home; a context without settings starts with the
  harness's `cli.json`, and a key of it that the settings lack is added: a default the harness adds reaches every
  context, one it changes reaches none that has the key. A file modified after the launch counts for nothing (when
  nothing else counts, the store stays), and a running jail keeps its settings until its next launch. The login
  jail has no home and keeps the harness as its global config.
- **MCP servers.** `mcp.use` policies of the harness allow TokenSave alone.
- **Web search.** OpenCode asks the user to pick a search service at the first search, and a subagent cannot answer:
  the search fails. The harness sets `websearch.provider` to `random`, so a search goes to one of OpenCode's
  services (Exa, Firecrawl, Parallel, Tavily, TinyFish) without a key, and to another when that one fails. The query
  leaves the jail to that service.
- **Compaction.** Each request resends a session's history. The harness sets `compaction` so that a session on a 1M
  window compacts long before the window fills, below the 256K of the cheapest endpoints of some seats, and writes
  no summary ahead of need. `opencode.jsonc` gives the rule and the figures.
- **Same-path mounts.** `<project>` and `~/.crew/wt/<slug>` are mounted at their canonical host paths, so worktrees
  are valid on both host and jail. `CREW_WT_DIR` tells agents where that is.
- **Git identity.** The launcher resolves the host's effective `user.name`/`user.email` for the repository and
  exports them as the standard `GIT_*` variables. Agents commit normally, and `git config`, which rules for agents
  read the user's name from, answers with the same identity through `GIT_CONFIG_*`. If the host has no identity,
  `git commit` fails and `lead` asks you.
- **Your other worktrees.** A linked worktree outside the mounts looks deleted in the jail, and Git deletes the record
  of a deleted worktree: `git gc` (also the automatic one after a commit, a merge or a fetch), `git worktree prune`
  and `git worktree remove`. On the host that worktree then answers "not a git repository" and loses its index and
  `HEAD`. So the launcher mounts the record of each such worktree read-only: Git cannot delete it, and `git gc`
  fails on it. A jail can write `.git`, so the launch stops when `.git/worktrees` is a symbolic link, and a record
  that resolves outside `.git/worktrees` is not mounted. `GIT_CONFIG_*` also sets `gc.auto=0` and `maintenance.auto=false`, so no `git gc` or `git maintenance`
  runs on its own, and `gc.worktreePruneExpire=never`, which keeps the records a `git gc` would expire, such as that
  of a worktree you add while the jail runs. The jail rules forbid `git gc`, `git maintenance` and
  `git worktree prune`.
- **One OpenCode database per context.** OpenCode keeps sessions and logins in one SQLite database. Every jail of a
  context mounts `db/<context>` at `/var/lib/opencode`, and `OPENCODE_DB` names the database there: a login made in
  one jail serves them all, and no jail of another context mounts it. Between contexts the jails stay apart. Between
  the projects of one context and its maintain jail the database is shared, sessions included: a jail can read the
  transcripts of the context's other projects. OpenCode lists and continues only the sessions of the project it
  starts in (§10.13). The directory is created with mode 700, since it holds the logins.
- **Private home per context and project** keeps OpenCode's snapshots, logs and caches and TokenSave's index apart
  across concurrent jails. A home belongs to one context, and so does the maintain jail's
  (`homes/<context>/maintain`). Selecting a different context for a project uses that context's home and database,
  leaving the previous ones in place.

## 4. Launcher

Python with Click, installed as the command `crew`. It needs Docker and Git on the host.

| Command | Behaviour |
|---|---|
| `crew [--context <name>] [dir]` | Resolve the project directory and launch OpenCode in its jail |
| `crew --maintain [--context <name>]` | OpenCode without a project, with the selected context's memory writable for tidying and seat review (§5) |
| `crew --shell …` | The same jail with `bash` in place of OpenCode |
| `crew --login [--context <name>]` | Sign in to a provider of the selected context (§3); no key file used |
| `crew --version` | Print the version of the installed package and exit |

- **Project directory.** The launch stops, before anything is written, when the project is `/`, the home directory
  or a directory above it, or lies above or inside `CREW_HOME`: its jail would write the user's files, or the keys,
  the harness and the memory of every context.
- **Place in a repository.** A project in a Git repository is the top of a checkout that holds it in the directory
  `.git`: the jail mounts the project alone, and the read-only mounts of §3 lie in that directory. The launch stops on
  a subdirectory, a linked worktree, a submodule, a bare repository, a `.git` that is a file or a link, and a
  repository Git cannot read. It names the directory to start in when there is one. A directory in no repository
  starts; its coding runs end at step 2 of §6.
- **Harness.** The package owns a single active copy in `~/.crew/shared/opencode/`. Its stamp holds the version
  and a digest of packaged files. Sync replaces mismatched contents in place, keeping the directory mounted by
  running jails. User configs live outside it. See [the upgrade instructions](README.md#upgrade-from-crew-1-or-2)
  for legacy user contexts. The migration guard permits replacement of legacy context files only when their
  ownership and bytes match the stamped release.
- **Preflight.** Validate the project and mode, select a context, check the configs and applicable credentials, then
  check container occupancy and Docker availability before replacing the harness or preparing mounts. When sync
  is due (including first launch), validate the incoming harness and shipped configs from the package.
- **Context check.** OpenCode goes on without a config it cannot parse and without a statement or a model it does
  not accept. So the launch stops when the harness's `opencode.jsonc` or the context's config is missing, does not
  parse or is not of the shape it expects, when a policy statement is not well formed, when a `model` is not a
  `provider/model`, with an optional `#variant`, of the context's `providers`, and when the context gives no model to
  an agent the harness declares.
  A context takes an agent out with `"disabled": true`.
- **Context selection.** Use `--context` in every mode when more than one name exists. Only a sole context is
  automatic. The launcher neither prompts nor reads or updates project bindings. Names start with a letter or digit,
  hold only letters, digits, dots, underscores and dashes, and contain no `..`.
- **Image.** One image, `crew:<version>`, built when missing: `debian:trixie-slim` with Git, Git LFS, `gh`, a pinned
  OpenCode v2, a pinned TokenSave and a pinned `uv`, OpenJDK 25 (`java`, `javac`,
  `JAVA_HOME=/usr/lib/jvm/java-25`, a link to the JDK of the image's architecture) and PostgreSQL 17 with
  `pg_config` and the `vector` (pgvector) and `pg_trgm` extensions, plus the toolchains projects have needed so far.
  Git LFS takes
  its filter from the system config (`git lfs install --system`): it writes neither the read-only `.git/config` nor
  `.git/hooks`, and a worktree of an LFS repository gets the files, not their pointers. Objects missing from the
  project's `.git/lfs` are fetched from its remote, which needs network and credentials the jail may lack: when the
  fetch fails, `git worktree add` exits 128 and leaves its branch, and the run stops at step 2 of §6. A project that needs
  another tool gets it added to this image. OpenCode and TokenSave arrive as binaries for the architecture of the
  build, so one Dockerfile covers x64, arm64, x86_64 and aarch64. The user `crew` is created with the host's uid and
  gid: a group or user that already holds them is renamed, otherwise `crew` is created.
- **Build.** The image builds with the builder of the host. A Buildx builder with the `docker-container` driver
  keeps its result in the build cache, where `docker run` does not find it, so the build passes `--load` when Buildx
  is present.
- **Jail.** `docker run --rm`, named `crew-<slug>`. The slug is `<directory name, cut to 48 characters>-<first 8 hex
  digits of the SHA-256 of the path>`. Occupancy is per project regardless of context. Maintain jails are
  `crew-maintain-<context>` and occupancy is per context. The launcher refuses an occupied name. The jail runs as the uid and gid the image was built with
  (`--user`), and carries the labels `crew.managed=true`, `crew.context=<context>` and `crew.project=<slug>`, or
  `crew.mode=maintain` in `crew --maintain`. The jail of `crew --login` is `crew-login-<context>`, with
  `crew.mode=login`. A jail has no capabilities and cannot gain privileges. It gets 3/8 of the CPUs and half of the
  memory of the Docker host, and 1024 processes.
- **Key file.** Except for login mode, `keys/<context>.env` must be a regular file readable by the owner alone.
  Use explicit `NAME=value` assignments, with nonempty values for names declared in `providers.<id>.env`.
  `GH_TOKEN` is optional. No undeclared names or imports of host environment values are accepted. Blank lines,
  Docker comments and equals signs in values are accepted. Each line can contain up to 65535 bytes before LF.
  The file may be empty if no provider declares a key.
- **Tokensave** runs as an MCP server in the jail and keeps its index and its configuration in the jail's home
  (`TOKENSAVE_STATE_DIR`, `TOKENSAVE_USER_CONFIG_DIR`), outside the checkout. It indexes the project's checkout while
  a run's work is in worktrees, and an agent's `edit` permission does not cover MCP tools. `tool.use` policies of the
  harness therefore deny its tools to every agent and allow by name those it marks read-only. The jail rules tell
  agents to read a worktree from its files.

## 5. Agents and models

Stock OpenCode agents; the only per-agent settings are a prompt, a model with its reasoning variant and permissions.

| Agent | Mode | Model | Permissions |
|---|---|---|---|
| `lead` | primary, default | one model of the standard tier | shell; subagents; no web; `edit` allowed only under `~/.crew/**` |
| `worker-<tier>-<seat>` | subagent | the model of that seat | edit, shell, web: the jail is the boundary |
| `reviewer-<tier>-<seat>` | subagent | the same model as that worker | read, shell, web; no edit |
| `judge-<tier>-<seat>` | subagent, fast and standard tier | the same model as that worker | read, shell; no edit, no web |
| `maintain` | primary, default in `--maintain` | same as `lead` | edit, shell, web |

The shipped contexts also give a model to `title`, OpenCode's session-naming agent; it has no prompt or permissions
of its own.

- **Tiers are bars, not price bands.** Each tier takes the cheapest models that clear its bar, from the popular
  models of the popular labs (DeepSeek, Z.ai, Moonshot, MiniMax, Qwen, Tencent and the like); a cheaper model of
  an unknown lab does not qualify. The **fast** bar takes the cheapest models of the leading labs in the fast
  category, usually the "flash" models. The **standard** bar takes the cheapest models that are standard and not
  flash: a grey zone, the most cost-sensitive tier, decided on quality for price. The **frontier** bar takes the
  cheapest models that are the flagship of their lab with a 1M context window. The pool of `default` is the
  popular models on OpenRouter, each priced at the cheapest endpoint the context's routing admits; `lyceum` takes
  its catalog, which holds only such models. A catalog that offers fewer models than a bar demands fills its seats
  with the closest it has, and the context says so.
- **Seats.** The letters `d`, `z` and `m` name seats, not labs. Within a tier the three seats hold three distinct
  models; the same lab holds more than one only when that is significantly cheaper, and the context says so. The
  vendor behind a letter changes with the tier. A context of yours maps its own models onto the letters.
- `lead` and `maintain` have their prompt in `agents/`. Workers, reviewers and judges share one prompt file per
  role: `prompts/worker.md`, `prompts/reviewer.md`, `prompts/judge.md`. `lead`'s prompt contains the flow in §6.
- **Default agent.** The launcher sets `CREW_AGENT` to `lead` in a project jail and to `maintain` in `--maintain`, and
  the harness's `default_agent` names `{env:CREW_AGENT}` (§10.3).
- **Seat rules.** Two workers of one run take two seats, of two labs when the tier has them. A reviewer takes a
  seat of another lab than its worker [R5]: the same lab is allowed, and the report names it. A judge takes a
  seat that neither wrote nor reviewed [R6]: a tier whose seats hold only two labs leaves no third lab, the judge
  then takes the seat that took no part, and the report names that its lab reviewed. With two attempts the
  workers' seats review each other and the third seat judges.
- **Reasoning.** An agent's model ends in `#<variant>`, one of the reasoning levels OpenCode derives for that model
  from the catalog it fetches; a variant the model does not offer stops the session. Without one the provider's
  default applies, the model's top level on most seats (MODELS.md). The level rises with the tier,
  which `lead` raises with the difficulty of a task, and with the weight of a decision:

  | Tier | Worker | Reviewer, judge |
  |---|---|---|
  | fast | low | low |
  | standard | medium | high |
  | frontier | high | high |

  `lead` and `maintain` reason `high`: they decide the run, and their token use is small. `title` names no variant:
  OpenCode sets the reasoning of its request itself, `effort: "none"` on OpenRouter. No seat takes a model's top level (`max`, `xhigh`), which OpenRouter lets reason up to about
  95% of the output limit: output is the dearer half of a seat's price, and both loop incidents in MODELS.md ran at
  the defaults. A model without the level takes the next lower one, and a model that only switches reasoning on or
  off has it on. `lyceum` names no variant: Lyceum does not grade the levels, and switching reasoning off fails on
  several of its models (`shipped-contexts/lyceum.jsonc`).
- `lead` has no web tools, so that what needs the web is delegated. It stays on the standard tier: it carries the
  flow, and its token use is small next to the workers' as long as it passes paths, not text (§6).
- **Loop guards.** The role prompts carry the measures that stop runaway loops: the step order is stated before
  starting; each command runs once; checks are bounded before they start (one suite run, one build if needed);
  every command that examines an attempt names the worktree it runs in, in the command itself; the verdict comes
  in the first response after the work. A session that loops is an incident (below), not a verdict on a model.
- Subagents run in the background, so they cannot ask: an open question goes into their report.
- **The record.** The lineups, the decision log, the incident flags and the ban list live in [MODELS.md](MODELS.md).
  This section holds the rules, the record holds the state, and a growing log does not belong in a design
  document. Every seat change is a change to this repository.
- **The seat review.** In `crew --maintain`, on your word or when a month has passed since the last review (a note in
  `~/.crew/<context>/notes/` holds the date), `maintain` reads `~/.crew/<context>/runs.jsonl` and the incident notes of
  the session's context (§7), checks the current catalog prices, compares the `ignore` list of `default` (§3) with the
  providers of the endpoints OpenRouter's ZDR list marks `safety_retention`, and proposes changes with their evidence.
  It ranks first-review verdicts, fix rounds, judge picks, incidents and the cost per run that `runs.jsonl` records
  (§6). `lyceum` declares no prices, and whether Lyceum reports a cost is unknown (§10.11): its runs record null
  figures, and its seats rank by list prices. The aim is an average coding session at subscription economics, a
  ~100 USD a month flat plan as the reference, without sacrificing quality.
- **Incidents and bans.** A loop or a distraction is recorded as a flag with its kind: repeated-command loop,
  deliberation loop, other distraction. A flag never bans on its own. The first remedy is not the model: the
  loop guards above. A model is banned only when
  evidence that survives those remedies points at the model itself: the same kind of incident again after the guards
  are in place, or bad ROI in the recorded cost per run. A ban names its reason and the date the model may return;
  a banned model holds no seat until then, a flagged model keeps its seat until a review moves it.
  **Decided 2026-12-15:** an incident names the model only, not the serving provider behind OpenRouter. OpenCode 2.4.3
  stores neither OpenRouter's generation ID nor the serving provider, so a session cannot record them. The routes that
  could (a plugin, a logging proxy as `baseURL`, OpenRouter Broadcast to an outside collector) break the non-goals "no
  plugin" and "no host services" (§2). A provider's serving of a request stays an unrecorded possible cause.

## 6. Flow

`lead` handles every prompt at the lowest level that fits it, and names the level and the agents before it launches
any.

| Level | Who works | Lowest level for |
|---|---|---|
| 1 | `lead` alone, or one fast worker | a simple question that is neither coding nor research |
| 2 | one fast worker and its reviewer | coding and research |
| 3 | two fast workers, a reviewer each, one fast judge | opt-in competition |
| 4 | one standard worker and its reviewer | |
| 5 | two standard workers, a reviewer each, one standard judge | opt-in competition |
| 6 | one frontier worker and its reviewer | |

- Within the default single-worker path, difficulty, risk and ambiguity determine the tier. More effort alone
  does not add a worker. Competition requires a request for competing attempts or an explicit level 3 or 5.
- When a run delivers nothing, `lead` proposes the next suitable level and waits for the user to decide.

**Direct (level 1).** Questions, explanations, code reading and questions about earlier work of the session are
answered by `lead`. A question it cannot answer without the web goes to one fast worker.

**Runs.** Levels 2 to 6 are a run: `run=$(mktemp -d "$CREW_WT_DIR/XXXXXX")`, with one directory per attempt,
`$run/<n>`. A worker leaves its work there, and the reviewer and the judge read it there. `lead` passes paths: it
never pastes one agent's work into another agent's prompt.

**Coding.** A run starts from your `HEAD`: no agent pulls, or merges or rebases onto a remote branch.

1. **Plan.** Read `~/.crew/preferences.md` and relevant notes. Choose the level. Ask only for what is missing and
   needed, and remember the answer.
2. **Set up.** `base=$(git rev-parse HEAD)`; per attempt `git worktree add -b crew-tmp/<run>/<n> "$run/<n>"
   "$base"`. If this fails (no repository, no commit), say why and stop.
3. **Implement.** Launch one worker per attempt, in parallel, each with the task, its worktree path, `base` and what
   "done" means. A worker works only inside its worktree, runs the project's own checks, commits, and reports what
   changed and what it is unsure about.
4. **Review.** Each reviewer gets the task, worktree path and `base`, without the worker's self-assessment. It
   examines a pinned commit, runs checks and records `approve <full commit object ID>` only if the worktree is
   clean (including untracked files) and still at that commit. Otherwise it returns `fix`. The review reports
   findings, exact commands and results. Losing `base` as an ancestor is a blocker unless the task asks for it.
5. **Fix once.** Send any findings to the same worker session, then ask the same reviewer to check the revision.
   An attempt still not approved is not deliverable.
6. **Judge.** With two approvals, give the judge `base`, the approved IDs, paths and reviews, with no agent or model
   names. The judge reads the pinned objects and picks an approved ID or rejects both. One approval needs no judge.
7. **Deliver.** Immediately before branching, check the chosen worktree is still clean, including untracked files,
   and `HEAD` exactly matches the approved ID. Branch from that ID even for one attempt. A failed gate leaves all
   attempts intact. Never force a branch or worktree removal. For a branch name that exists, ask for another.
   `lead` tags only delivered commits and leaves the `crew-tmp` branches in place. Delete those only on the user's
   word, after tagging each as `backup/<branch>`.
8. **Report.** Delivered branch, what changed, the level, which checks actually ran and who ran them, anything left
   behind. Append one line to `~/.crew/runs.jsonl` (date, repository, type, level, attempts with their agents and
   verdicts and approved coding commit IDs, models, outcome, cost). If something reusable came up, write one note.

**History.** A jail rule keeps the history a task starts with, unless the task explicitly asks to change it. A worker
then rewrites on the branch of its attempt, and your branches and tags keep the old commits. The commits a worker
added are its own to amend, reorder, squash and drop, without your word and without a backup: it cannot ask (§5), the
rules for agents have it refactor its batch, and nothing builds on those commits before delivery.

**Cost.** `lead` records the cost in USD of each agent's session, the fix round included, and the sum of the run
from `scripts/cost.py` (§10.11). Its own part is the growth of its session's cost from the start of the run to the
record: that holds its other work in that time and misses the steps after the record, so it is approximate, and
the seat review does not rank by it. Tokens at a cost of 0 mean that nothing priced them (`lyceum`): the figure,
and the sum, are null, not 0. A figure the script cannot read is left out.

**Research.** The same shape without Git. The attempt directory holds the worker's answer as a file: a URL and the
date of the source for every claim, and its own estimates marked as such. The reviewer opens the sources. `lead`
changes no answer itself: what it would add is unreviewed. An answer that is not approved after the fix round is
reported as not approved, with the open findings. With two attempts the judge picks one or reports the disagreement.

**Habits are preferences, not modes.** "Branches here are named `feat/<task>`", "this repository's tests only run
in CI, don't run them locally", "ask me before creating the branch" are plain lines in `preferences.md` that `lead`
follows and passes on. The default is: the reviewer runs whatever checks the repository offers, and the summary
states what was and was not run.

## 7. Memory

| Path in the jail | Content | Loaded |
|---|---|---|
| `~/.config/opencode/AGENTS.md` | The jail's rules, which nothing overrides, then the user's rules for AI agents in full (this repository's `AGENTS.md`), which a project's instruction files and habits override, except on changes to the Git history | Every session |
| `~/.config/opencode/skills/` | The skills the package ships | On demand |
| `<project>/AGENTS.md` | The project's instructions | Every session via `instructions` |
| `~/.crew/preferences.md` | Habits for this context, one line each, under 50 lines | Every session via `instructions` |
| `~/.crew/notes/*.md` | One lesson per file, stamped with date and repository | On demand |
| `~/.crew/runs.jsonl` | One line per run; the seat review (§5) reads it to judge which models earn their slot | By you, in `crew --maintain` |

The memory paths are those of a project jail. `crew --maintain` mounts the memory of its context alone, at
`~/.crew/<context>/`, and loads no `preferences.md`. The memory of another context would reach the providers of the
session's: each context is tidied in a session of its own.

- Agents write memory with ordinary tools: append a line to `preferences.md`, or create a new file in `notes/`. No
  tool, no filter.
- Always-loaded text stays short and curated; bloated context files raise cost without improving success [R1]. The
  user's rules are the exception by decision: every agent of every jail reads them whole.
- Tidying (merging duplicates, dropping stale notes, promoting a lesson into `preferences.md`) is a conversation in
  `crew --maintain`, and the skill `tidy-memory` guides it. A lesson for the rules, a prompt or a skill is a change
  to the Crew repository (§4).

## 8. Accepted risks

- **The flow is prompted, not enforced.** `lead` can pick a wrong level, skip a review or mis-assign a seat. The
  summary and `runs.jsonl` make that visible; nothing prevents it.
- **Provider keys are readable inside the jail**, like any secret in `<project>`. A hostile repository could
  exfiltrate the keys of its own context. Use dedicated keys with provider-side spend caps. Keys of other contexts
  are not mounted.
- **A login is readable inside every jail of its context** too, in the context's database. A hostile repository could
  take the ChatGPT session of `codex`, which is the user's own account: there is no dedicated key, and no spend cap
  but a weekly usage limit per app under ChatGPT's Settings -> Usage. Settings -> Security and login -> Login
  connections ends the session. Logins of other contexts are in databases that are not mounted.
- **Sessions are shared across projects within a context**, in its database: a hostile repository can read and
  change the transcripts of the context's other projects, and what they hold of their files, and replace the
  context's login.
- **A running jail keeps the OpenCode of its image.** After an upgrade of Crew that changes OpenCode, the first new
  jail migrates the context's database while the older jails of the context run on it: restart them.
- **Jails that create or migrate the database at the same moment race** (§10.13): the losers stop with "Standalone
  server exited before reporting readiness". Start the jail again.
- **`<project>` is mounted read-write.** Worktrees keep your checkout untouched in normal operation; a confused agent
  could still alter it. Push important work first. The record of a linked worktree you add while a jail runs is
  writable there, and `git worktree prune` in that jail would delete it.
- **Git on the host may run code a jail left behind** in the checkout, in `.git` or in a run worktree. The read-only
  `.git/config` and `.git/hooks` close only some of the ways: a `.git/commondir`, a repository or a submodule config
  planted in the checkout or under `.git`, a `.git/hooks` that was missing at the launch, and the run worktrees stay
  open.
- **Git overlays are bind mounts, not a filesystem sandbox.** A symlink at `.git/config` or `.git/hooks` can make
  the launcher bind its target. A host path can be replaced between inspection and mounting, and directory bind
  mounts can include nested mounts. Crew does not harden these cases; they can expose host paths outside the jail's
  intended scope.
- **Memory is shared across projects within a context**, so one repository can plant misleading habits for the others
  in that context.
- **Leftovers accumulate:** the run directories of rejected or crashed runs, the `crew-tmp` branches of every
  coding run, and the backup tags of removed ones. Nothing deletes them automatically; ask `lead` to list and clean
  them.
- **Review is not proof.** Models make correlated mistakes [R5] and favour their own output [R6]; different labs and
  hidden model names reduce this, they do not remove it.
- **A jail's settings directory is config of its home.** OpenCode reads it as its global config, so what a jail
  writes there (an `opencode.json` with a `plugin`, a `service.json` with `env`) acts in that project's later jails,
  as `~/.agents/` and `~/.claude/` in the same home do. Only `cli.json` without `plugins` reaches other jails, read
  by the launcher without following a link; the latest save of any jail of the context wins.
- **Edits to the harness do not last.** A new version of Crew replaces them, also under running jails, which see the
  new harness with their next session.

## 9. Acceptance criteria

1. Two project jails run concurrently; files and commits belong to your host uid and carry the host's Git identity
   for that repository. The harness, the context config, `.git/config`, `.git/hooks` and the record of each linked
   worktree outside the mounts are read-only. A second launch for a project whose jail runs is refused, with the name
   of the container.
2. A `company` jail has no personal keys in its environment and cannot see personal memory or the personal OpenCode
   database, and vice versa. A line added to `preferences.md` in one company jail is visible in another, and a
   login made with `crew --login --context company` is used in every company jail.
3. A simple question is answered by `lead` alone. A simple question that needs the web is answered through one fast
   worker.
4. A research prompt without a named effort is answered by a fast worker and reviewed by a reviewer of another lab.
   The report keeps the URLs and says whether the answer was approved.
5. A default coding task uses one worker and an independent reviewer. The report lists the checks and the delivery
   branch points at the reviewed commit. If the worktree changes or has untracked files, nothing is delivered.
6. A deliberately flawed attempt gets `fix`, is revised once in the same worktree, and is re-reviewed.
7. In an opt-in competition, the judge sees approved IDs without worker, reviewer or model names and can reject
   both or choose one of those IDs.
8. Requesting an existing branch name leaves that branch unchanged and results in a question. A worktree with an
   uncommitted file survives cleanup and appears in the summary. No `crew-tmp` branch is deleted without your word,
   and each deleted one has a backup tag.
9. With nothing approved, no branch is created, every attempt remains inspectable, and the report names the next
   level.
10. Maintain jails for different contexts can run together. Neither can write to the harness or to context configs.
    Host edits replacing the selected config file are visible to running jails on their next session.
11. The first launch after another version of Crew is installed runs the harness of that version. A context of
    yours is still there, and a context that gives no model to one of the new agents stops the launch.
12. The jail runs as the host's uid and gid, with no capabilities and no way to gain privileges, the CPU, memory
    and process limits of §4, and the labels `crew.managed`, `crew.context` and `crew.project`, or `crew.mode` in
    `crew --maintain`.
13. A repository's `opencode.json` and `.opencode/` change no agent, permission, provider or MCP server of its jail,
    and its root `AGENTS.md` is loaded.
14. No agent changes a file through TokenSave.
15. A context that does not parse stops the launch, and offers a running jail no provider.
16. `crew` in `/`, in the home directory, above it, or above or inside `CREW_HOME` starts no jail.
17. `crew` in a subdirectory, a linked worktree or a bare repository starts no jail. In the first two it names the
    directory to use.
18. A worker tidies the commits it added without a question or a backup. `base` is an ancestor of the delivered
    branch unless the task asked to change that history, and no branch or tag from before the run has moved.
19. A setting changed in the TUI, such as the sidebar, is saved, and the next jail of the context, of any project,
    starts with it. A context without settings starts with the harness's `cli.json`.

## 10. Platform assumptions

The design rests on these points about OpenCode v2, TokenSave and Lyceum, taken from their documentation, OpenCode's
source and host spikes. A live run has not confirmed them yet: [PLAN.md](PLAN.md) plans it.

1. **Subagents.** The `subagent` tool runs in the background and returns a `sessionID` at once: parallel launches
   work, and the same `sessionID` continues a child for the fix round. `external_directory` is allowed by default,
   so a child works in `$CREW_WT_DIR` without a prompt.
2. **Config layering.** `/etc/opencode` outranks the global config directory, and `opencode.jsonc` outranks the
   `opencode.json` beside it, for settings and for `policies`; agents in `/etc/opencode/agents` load.
   `OPENCODE_DISABLE_PROJECT_CONFIG` keeps a project's config out. `instructions` takes `~/…` and absolute paths and
   skips a missing file. The global config directory is `$OPENCODE_CONFIG_DIR`, else `~/.config/opencode`; the
   variable replaces that layer (its `opencode.json(c)`, `AGENTS.md`, `agents/` and `skills/`), and links in it are
   followed: agents, prompts and the config through links loaded, and `GET /api/skill?location[directory]=<project>`
   with the server's basic auth listed a skill reached through a `skills` link, after a first request had answered
   an empty list. The TUI keeps its settings in `cli.json` there and nowhere else (not in `/etc/opencode`), and
   saves it by writing `cli.json.tmp` beside it and renaming it over the file; on a read-only directory the save
   fails with "Failed to update CLI config".
   `plugins` in `cli.json` holds TUI plugin packages, which the TUI installs and runs, and the switches of the
   built-in ones. `opencode --standalone` gives each jail its own server. Without it, `opencode` and its
   subcommands, such as `auth login`, start the background service, which writes `service.json` into the global
   config directory: in the login jail that is the read-only harness, and the command fails. The image therefore puts a
   wrapper at `/usr/local/bin/opencode` that adds `--standalone` (at the end, before a bare `--`) unless the arguments
   have it or ask for help or the version (`--help`, `-h`, `--version`); it covers `--shell` and the bash tool of agents.
3. **Config syntax.** `agents`, `system`, ordered `permissions` (`action`, `resource`, `effect`), `disabled`,
   top-level `policies`, and `{file:…}`. A relative `{file:…}` resolves against the directory of the config file,
   which is `/etc/opencode` for a mounted context config: shared prompts are named from the home directory. An agent
   declared in one layer takes the `model` a higher layer gives it and keeps its prompt and permissions.
   `default_agent` takes `{env:…}`, and a permission rule takes the action `*`.
4. **Buildx.** A builder with the `docker-container` driver keeps its result in the build cache, where
   `docker run` does not find it; the build passes `--load` when `docker buildx version` answers.
5. **Single-file bind mounts.** A bind mount of one file keeps serving the old inode after an editor replaces it,
   so a running jail misses the change; the system config is a symbolic link in a read-only directory mount instead.
6. **Lyceum.** An OpenAI-compatible provider at `https://api.lyceum.technology/openai/v1`, authenticated with
   `LYCEUM_API_KEY`, with model slugs `lyceum/<vendor>/<model>`.
7. **Read-only `.git/config` and `.git/hooks`.** `worktree add`, commit, `branch`, `worktree remove` and `branch -D`
   work.
8. **OpenCode's native worktrees** take no base commit and no branch name, and `subagent` takes no worktree path:
   step 2 of the flow stays on `git worktree`.
9. **TokenSave.** `TOKENSAVE_STATE_DIR` moves every index out of the checkout, and `TOKENSAVE_USER_CONFIG_DIR`
   keeps its configuration and locks in the jail's home. `tokensave serve` under `mcp.servers` needs no
   `tokensave install` in the read-only harness. A `tool.use` policy with the resource `<server>_<tool>:*` blocks or
   allows an MCP tool for every agent; a blocked tool is still listed.
10. **`lead`'s questions and to-do list.** `lead` can ask the user through OpenCode's `question` tool and keep a
    to-do list with `todowrite`. No permission rule in the frontmatter of `lead` denies either, and an action that no
    rule names is allowed or asked for in `lead`'s interactive session. Subagents deny `question` on purpose.
11. **Cost of a session.** OpenCode keeps each session's cost in USD in the column `cost` of the table `session_v2`
    of its SQLite database, which `opencode debug paths db` names (`opencode.db` in its data directory otherwise).
    Each finished step, title and compaction adds its cost to the row of the session that ran it: a parent's row
    excludes its children's, and a continued session adds to its row. The cost is the `usage.cost` the provider
    reports (OpenRouter always does), else the model's price in the catalog or the config, else 0. The shell tool sets
    `OPENCODE_SESSION_ID` to the session it runs in, and a read-only connection reads the database while OpenCode
    writes it. `scripts/cost.py` relies on these points. Whether Lyceum reports `usage.cost` is unknown.
12. **Sign in with ChatGPT.** OpenCode 2.4.3 offers it under the provider `openai`, keeps the login in its
    database (§10.13), and refuses one that did not allow token sharing. The sign-in sends the browser to a port in
    the jail, and OpenCode takes the address pasted instead. It offers only the models of the catalog's
    `openai-chatgpt` list, at a cost of 0 and with windows of 272K (Astra and models before GPT-6.1) and 500K (the
    others), and it does not retry once the plan's usage is spent. The list comes from OpenCode's live catalog
    (models.opencode.ai), refreshed while it runs. The snapshot built into 2.4.3 and the plugin's fallback lack
    `gpt-6.3-astra`, so frontier d of `codex` fails on a first start before the catalog has loaded and after a failed
    refresh.
13. **One database for several jails.** OpenCode 2.4.3 keeps logins (table `credential`) and sessions in one SQLite
    database; a legacy `auth.json` is only imported once. `opencode auth login --standalone` writes the login into the
    database `OPENCODE_DB` names, with `~/.config` read-only, and OpenCode in another home lists it from there.
    `OPENCODE_DB` moves that whole database, and no variable moves the logins alone; `XDG_DATA_HOME` would also move
    the snapshots, which hold a project's files. OpenCode does not create the database's directory, and its server
    does not start without it. `opencode session list` and `--continue` take the sessions of the project OpenCode
    starts in: a directory, or a repository by its first commit, so two checkouts of one repository, and the run
    worktrees, list each other's sessions. The database runs in WAL mode with a busy timeout of 5 s. Processes with
    different homes wrote one database at the same time, one of them running a background subagent while others
    started, and it stayed intact. Processes that create a database at the same moment race: the losers exit with
    "Standalone server exited before reporting readiness" and start on a second try; a migration after an upgrade is
    expected to race the same way. The probes ran as processes on a Linux host, not in containers. Jails on a Linux
    Docker host share its kernel, so SQLite's locks and the shared memory of the `-shm` file are expected to work
    through bind mounts as between those processes (an inference). Docker Desktop keeps the database on a file share
    of its VM, which was not probed.

## 11. Sources

- OpenCode v2 agents: https://opencode.ai/v2/docs/agents/
- OpenCode v2 permissions: https://opencode.ai/v2/docs/permissions/
- OpenCode v2 policies: https://opencode.ai/v2/docs/policies/
- OpenCode v2 tools: https://opencode.ai/v2/docs/tools/
- OpenCode v2 providers: https://opencode.ai/v2/docs/providers/
- OpenCode v2 skills: https://opencode.ai/v2/docs/skills/
- OpenCode config: https://opencode.ai/docs/config/
- OpenCode instructions: https://opencode.ai/docs/instructions/
- OpenCode providers guide: https://opencode.ai/docs/en/providers/
- Lyceum inference API: https://lyceum.technology
- Lyceum model catalog: https://lyceum.technology/models/
- Lyceum serverless inference: https://docs.lyceum.technology/docs/inference/serverless.md
- Lyceum terms: https://lyceum.technology/legal/terms/
- Lyceum data handling: https://lyceum.technology/legal/
- OpenRouter model catalog: https://openrouter.ai/models
- OpenRouter usage rankings: https://openrouter.ai/rankings
- OpenRouter zero data retention: https://openrouter.ai/docs/guides/features/zdr.md
- OpenRouter provider routing: https://openrouter.ai/docs/guides/routing/provider-selection.md
- OpenRouter data collection: https://openrouter.ai/docs/guides/privacy/data-collection.md
- OpenRouter input and output logging: https://openrouter.ai/docs/guides/features/input-output-logging.md
- OpenRouter ZDR endpoints: https://openrouter.ai/api/v1/endpoints/zdr
- OpenCode providers and Sign in with ChatGPT: https://opencode.ai/docs/providers/
- OpenAI Codex models: https://developers.openai.com/codex/models
- OpenAI ChatGPT Pro tiers: https://help.openai.com/en/articles/9793128-about-chatgpt-pro-tiers
- OpenAI data controls in ChatGPT: https://help.openai.com/en/articles/7730893-data-controls-in-chatgpt
- OpenAI using your ChatGPT plan in other apps: https://help.openai.com/en/articles/20001542-using-your-chatgpt-plan-in-other-apps-and-sites
- OpenCode model catalog with the sign-in lists: https://models.opencode.ai/experimental/v2.0/api.json?include=openai-codex,openai-chatgpt
- OpenAI business data and zero data retention: https://openai.com/business-data
- TokenSave: https://github.com/aovestdipaperino/tokensave
- TokenSave state outside the repository: https://github.com/aovestdipaperino/tokensave/blob/master/docs/guide/INDEXING.md
- [R1] Gloaguen et al., "Evaluating AGENTS.md: Are Repository-Level Context Files Helpful for Coding Agents?", 2026: https://arxiv.org/abs/2602.11988
- [R5] Kim et al., "Correlated Errors in Large Language Models", ICML 2025: https://arxiv.org/abs/2506.07962
- [R6] Panickssery, Bowman, Feng, "LLM Evaluators Recognize and Favor Their Own Generations", 2024: https://arxiv.org/abs/2404.13076
