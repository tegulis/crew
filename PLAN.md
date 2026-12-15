# PLAN: Crew

What is built next and what is left for later. [SPEC.md](SPEC.md) holds the design in force.

## Next

- **Platform assumptions.** Confirm each point of SPEC §10 by a live run, and change the design where one fails.
- **Level choice.** Run a set of prompts ten times with each candidate `lead` model; count the levels it chose, and
  skipped or reordered steps. This decides the `lead` model and whether a step has to move into code.

## Later

- **Replace OpenCode with the Pi coding agent.** Decided 2026-12-09: the MVP stays on OpenCode, and the move waits
  until its return improves. It happens when all four hold:
  1. Crew accepts writing and maintaining its own TypeScript: a subagent tool with background runs and resume, a
     permission hook, a web tool and a loader for the preferences.
  2. The planned open-model features are lighter to build in Pi than in OpenCode. Both would break the non-goal "no
     plugin" in SPEC §2.
  3. One shared harness with the Sisyphus project is worth the move.
  4. A spike passes: one level-3 coding run on each harness, with token totals from OpenRouter's usage figures.
