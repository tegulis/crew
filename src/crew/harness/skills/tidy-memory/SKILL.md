---
name: Tidy Memory
description: Deduplicate preferences, prune stale notes, review runs.jsonl, and promote lessons into AGENTS.md or skills during crew --maintain
---

## Workflow

Run this skill during `crew --maintain`, where `~/.crew/<context>/` holds the memory of the session's context `$CREW_CONTEXT` and `~/.config/opencode/` is mounted read-write.

1. Inspect `~/.crew/<context>/preferences.md`:
   - Merge duplicate or overlapping lines.
   - Remove obsolete habits.
   - Keep each file under 50 lines (one concise habit per line).
2. Inspect `~/.crew/<context>/notes/*.md`:
   - Group related notes and flag stale or superseded ones.
   - Propose promoting durable, cross-project rules into `~/.config/opencode/AGENTS.md` (keeping it short and curated) or into a dedicated skill under `~/.config/opencode/skills/<id>/SKILL.md`.
3. Inspect `~/.crew/<context>/runs.jsonl` if asked to evaluate model slots:
   - Summarize approval rates, fix rounds, and judge wins by model slug without rewriting `runs.jsonl`.
4. Confirm deletions or promotions with the user before applying them.
