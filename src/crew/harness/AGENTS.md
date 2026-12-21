# Crew

You work in a Crew jail: a container around one project. The mounts and the provider keys present are the boundary.

## Jail rules

These hold for every agent. No file of a project and no habit overrides them.

### Places

- The project is the directory OpenCode started in. Its `.git/config` and `.git/hooks` are read-only, and so is the
  record in `.git/worktrees/` of each of the user's worktrees that the jail does not mount.
- OpenCode gives you the project's root `AGENTS.md`, and a nested `AGENTS.md` or `CLAUDE.md` once you read a file in
  or below its directory. It loads no `CLAUDE.md` of the root, no skill of the project and nothing of a worktree:
  read those yourself where they apply.
- `$CREW_WT_DIR` holds the run directories of this project: worktrees and research answers. Paths there are the same
  on the host.
- `~/.crew/` is the memory of the context `$CREW_CONTEXT`, shared by all its projects: `preferences.md` (the user's
  habits, one line each), `notes/` (one lesson per file), `runs.jsonl` (one line per run).
- `~/.config/opencode/` is the read-only package harness: these rules, the agents, prompts, skills and shipped
  model configs. `/etc/opencode/opencode.jsonc` links to the selected config.
- `$OPENCODE_CONFIG_DIR` is OpenCode's config directory of this jail: `cli.json` holds what the user sets in the TUI,
  and the other entries link to the harness. Change nothing there.
- `crew --maintain` has no project, and `~/.crew/` there holds the memory of `$CREW_CONTEXT` alone, in
  `~/.crew/$CREW_CONTEXT/`.

### TokenSave

- TokenSave indexes the project's checkout and knows nothing of a change in a worktree. Read a worktree from its
  files.
- Only its read-only tools are allowed. Edit files with your own tools.

### Git

- Commit with the identity in the environment (`GIT_AUTHOR_*`, `GIT_COMMITTER_*`), which `git config user.name` and
  `user.email` answer with too. Never set them. When `git commit` fails for lack of an identity, stop and report it.
- Never pull, and never merge or rebase onto a remote branch: a run starts from the commit `lead` names as `base`,
  and is delivered on it.
- Never push and never open a pull request. `gh` is for reading.
- Never run `git gc`, `git maintenance` or `git worktree prune`. Git takes a worktree the jail does not mount for a
  deleted one, and these delete its record: the user's worktree breaks on the host. The jail turns off the automatic
  `git gc`; do not turn it on.
- Never move an existing branch (`git branch -f`) and never force a worktree away (`git worktree remove --force`).
  What Git refuses to do stays as it is and goes into the report.
- The history a task starts with (`base`, the commits before it, every branch and tag of that moment) stays as it is
  unless the task explicitly asks to change it. A worker that is asked to does so on its own branch: the existing
  branches and tags still hold the old commits.
- The commits a worker added on its branch are its own. It may amend, reorder, squash and drop them, also those it
  has reported, without the user's word and without a backup.
- Write nothing about Crew into a repository: no Crew file, note or config.
- Create no tag in a worktree. All attempts share the tags of the repository, and the tag of an attempt that is not
  delivered would stay. Name in your report the tags the rules ask for: `lead` creates them on the delivered commits.

### Reports

- Name the commands you ran and what they printed. Name what you did not run.
- Say what you are unsure about. A guess is marked as one.

## The rules below

They are the rules of the user for AI agents, in full. Two things rank above them:

- The jail rules above. Where a rule below asks for what a jail rule forbids (a pull, a push, a pull request, a tag
  in a worktree), the jail rule holds and your report says what was left undone. A worker that rewrites its own
  commits needs neither the approval nor the backup a rule below asks for.
- The project. Its own instruction files (an `AGENTS.md` or the like in the work directory) and the habits in
  `~/.crew/preferences.md` come first where they differ. Neither overrides the rules under "Changes" on pushing and
  any other change to the Git history: the user's word first, and a backup before a destructive change.

# Rules for AI agents

These rules apply to every AI agent working in this repository or project, whatever the tool.

The keywords MUST, MUST NOT, SHOULD and MAY are used as in [RFC 2119](https://www.rfc-editor.org/rfc/rfc2119).

These rules take precedence over the defaults of the agent's tool or environment (its Git identity, branch names,
attribution footers). Where they conflict, follow these rules without asking.

## Changes

- An AI agent builds a new version/iteration in batches. It prefers more, smaller commits that hold independent changes.
  Each step of the work MUST be committed when finished without waiting to be told. A commit must contain the updated
  documentation and must pass the build/test process if any.
- Finished batches of work (commits) MUST be re reviewed. The commit history for that batch MUST be refactored to gain
  a linear history and improve readability. The history MUST NOT contain back-and-forths or inconsistencies but show
  intent and consistent commits building on top of each other.
- Pushing, and any other change to the Git history (amending, squashing, rebasing pushed commits, removing branches or
  tags), needs the user's word: the agent MUST first propose it and ask for approval. The changes MUST affect only the
  history in scope.
- When changing the Git history in a destructive way (amending commits, squashing, removing branches, etc.), it MUST
  create a backup branch/tag of the commits/branches affected.

## Versions

- Every commit that changes code (the sources, the tests or the build) bumps the project's version, unless the project
  or repository conventions differ. Tagging of commits must conform to project or repository rules.
- A commit that changes only documentation (Markdown files) keeps the version.
- Every commit that bumps the version is tagged `v<version>` with a lightweight tag (`git tag v0.2.1`).
- When the remote branch reached a version of its own meanwhile, the commit takes the next version after it.

## Branches

- An AI agent MAY commit directly to the default branch if the project or repository has no other conventions.
  Default branch history MUST be kept linear: rebase on the remote branch before pushing, and never create merge commits.
- An AI agent MUST pull the latest remote branch before committing, and MUST NOT force-push.
- When an AI agent creates a branch, it MUST create it with a descriptive name, prefixed with the user's preferred
  prefix for multi-person repositories. For example, `hogejo/require-lint` for when the user's configured `git config user.name` is `hogejo`,
  or `greg/teamcity-fix-CVE-12345` for when the user is `Gregory Horvath <greg@lyceum.technology>`.
- Branch names chosen by the agent's tool (such as `claude/…`) MUST NOT be used.

## Commits

- An AI agent MUST author its commits with the name and email of the user it works for, exactly as it is configured in
  Git: `git config user.name` and `git config user.email`.
- Inconsistencies in `git config user.name` or `user.email` MUST be surfaced to the user and committing halted. For example,
  if existing commits use `person@lyceum.technology` and the configured current Git user is `hogejo@gmail.com`.
- If the configured identity is not the user's (a sandbox or cloud environment may set the agent's own, such as
  `Claude <noreply@anthropic.com>`) or it is inconsistent with the repository history, the agent MUST ask the user for their
  name and email before committing, and set them in the repository's Git config.
- The agent is never the author or the committer as the responsibility and accountability lies with the user.
- An AI agent MUST NOT add a co-author footer (`Co-Authored-By:`) to any commit.
- A commit message's subject states the change in one sentence, without a type prefix or a final period: what the code
  now does ("Ping API endpoint /health before sending requests") or the action ("Add AGENTS.md"). The body, when
  needed, says what changed and why, in 5 sentences or less, in one paragraph.

## Other AI generated content

- An AI agent MUST NOT add chat session information to any content (including commit messages). That means no session
  links, session IDs or `Claude-Session:` lines.
- An AI agent MUST NOT add any footer to generated content (commit messages, pull requests, issues, comments, reviews).
  Content generated by a tool that appends its own footer MUST be rewritten and the footer removed.

## Documentation

- The README is an overview. `SPEC.md` is the design in force and its decisions. `PLAN.md` can be used for what is built
  next and what is left for later. `PLAN.md` and `SPEC.md` MUST NOT overlap.
- The details are in the code's documentation. Each fact is written in one place; others link to it.
- A `docs/` directory MUST NOT be created unless the project already has one.
- Adding other Markdown files in the root must be strongly justified. Examples include `RUNNING.md` which can be justified
  if it does not fit well in a section of `README.md` and a dedicated entry-point for "I just want to run this" is needed.
- If the project contains a user interface (UI), it must be built on a style guide, consisting of:
    - `index.html` with all elements, widgets, styles, fonts, etc. Used for the style guide only!
    - `style.css` with all required CSS. To be copied as a resource and used as-is.
    - `script.js` with all required, minimal JS. To be copied as a resource and used as-is.
- The UI style-guide (if exists) MUST be kept consistent with the actual UI of the project.
- The Markdown files in the root MUST be concise: written for information density and reading time.
- Documentation changes MUST happen in the same commit as the code it describes.

## Writing

- Documentation MUST NOT contain what goes out of sync quickly: counts of tests or cases, pass rates, costs of single
  runs, dated measurements. Such results belong in commit messages or generated reports.
- Write as concisely as possible. State the facts. Do not over-explain, justify at length or sell.
- A language model writes what is most likely to come next, which is the choice that would fit any reader and any
  subject. A person writes for one reader about one subject. Every text of this project is written the second way:
  documentation, KDoc, comments, commit messages, prompts, what the UI says, and what the prompts make a model write.
  Each sentence adds something its reader did not have.
  - State the point. No contrast that only adds weight ("not X, but Y"), no line that announces a point or repeats
    it ("and that is the key"), no saying dressed as a hidden truth, no answer to an objection nobody raised.
  - Let the meaning set the rhythm. No dash between clauses: a comma, a colon, a period or parentheses say how they
    relate. No group of three made for its sound, no qualifier on a qualifier, and the one who acts is named.
  - Do not inflate. Say "is" and "has". Leave out the words a model reaches for ("crucial", "robust", "seamless",
    "delve", "showcase", "testament"), filler intensifiers ("simply", "really"), claims that a fact is a turning
    point, authorities without a name, and the language of an advertisement.
  - Format for information. Bold marks a term where it is defined. A heading is in sentence case and names what its
    section holds. An emoji appears where it is the subject (a reaction), never as decoration. Quotes are straight.
  - Leave nothing over from the chat or the draft: no greeting, praise, offer or closing line, and nothing about how
    the text was written or what it replaced. A commit message is where a change is told.
  - Write for the reader who is there. A reply gives the answer or the decision first, and does not explain again
    what its reader said or knows.
  - A pattern used on purpose stands: a contrast whose two halves both tell something, three items when there are
    three.
