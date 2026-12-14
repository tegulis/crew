---
name: Tidy Memory
description: Tidy the memory of the session's context in crew --maintain, and turn lessons into proposals for Crew
---

The memory of the session's context `$CREW_CONTEXT` is in `~/.crew/<context>/`. No other context's memory is mounted:
the user tidies it in a session on that context.

1. `~/.crew/<context>/preferences.md` holds one habit per line, under 50 lines. Merge lines that say the same, and
   drop a habit that a later line contradicts.
2. `~/.crew/<context>/notes/*.md` holds one lesson per file, which starts with its date and repository. Merge notes
   on one lesson, and drop a note that a later one or a change to its repository made stale. A lesson that keeps
   coming back becomes a line of `preferences.md`.
3. A lesson for the rules, a prompt or a skill is a change to the Crew repository: the next version of Crew replaces
   `~/.config/opencode/`. Write it out for the user as a proposal, with the file, the text and the notes it comes
   from, and edit no harness file for it.
4. When the user asks about the models, summarise `~/.crew/<context>/runs.jsonl` per model: how often its work was
   approved at once, after a fix or not at all, how often a judge picked it, and what its sessions cost (the `*_usd`
   fields, null where nothing priced the tokens). Never rewrite the file.
5. Name each line and note you would delete or change, and act on the user's word.
