# PLAN: Crew

What is built next and what is left for later. [SPEC.md](SPEC.md) holds the design in force.

## Next

- **Platform facts.** Confirm the facts of SPEC §10 by a live run.
- **Agents across two config layers.** A subagent declared in the harness's `opencode.jsonc` should take its `model`
  from the context config, as `lead` does from its Markdown file. Until a run confirms the merge, the launcher stops
  a context that leaves a declared agent without a model.
- **`default_agent` from `{env:CREW_AGENT}`**, and a permission rule with the action `*`.
- **Level choice.** Run a set of prompts ten times with each candidate `lead` model; count the levels it chose, and
  skipped or reordered steps. This decides the `lead` model and whether a step has to move into code.
- **Cost per run.** Record the cost of each run in its line of `runs.jsonl`, so the seat review ranks models by it
  instead of by list prices. Find out first whether OpenCode exposes a session's cost to the agent that ran it.
- **The serving provider behind OpenRouter.** OpenRouter reports which provider served a request. Find out whether
  OpenCode exposes it to the session, so the incident entries in [MODELS.md](MODELS.md) and `runs.jsonl` can hold it:
  a looping or distracted session may be the serving of one provider, not the model. Research it with the cost per
  run, which needs the same session data.

## Later

- **Replace OpenCode with the Pi coding agent.** Decided 2026-12-09: the MVP stays on OpenCode, and the move waits
  until its return improves. It happens when all four hold:
  1. Crew accepts writing and maintaining its own TypeScript: a subagent tool with background runs and resume, a
     permission hook, a web tool and a loader for the preferences.
  2. The planned open-model features are lighter to build in Pi than in OpenCode. Both would break the non-goal "no
     plugin" in SPEC §2.
  3. One shared harness with the Sisyphus project is worth the move.
  4. A spike passes: one level-3 coding run on each harness, with token totals from OpenRouter's usage figures.
