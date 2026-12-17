import json
import re
from importlib import resources
from pathlib import Path
from itertools import product

import pytest

from crew import __version__, contexts, harness, jsonc
from crew.state import Home

DEFAULTS = resources.files("crew.harness")

ROLES = ("worker", "reviewer", "judge")
TIERS = ("fast", "standard", "frontier")
SEAT_LETTERS = ("d", "z", "m")
SEATS = [(role, tier, letter) for role, tier, letter in product(ROLES, TIERS, SEAT_LETTERS)
         if (role, tier) != ("judge", "frontier")]
"""No level has two frontier workers, so the frontier tier has no judge."""

SUBAGENTS = {f"{role}-{tier}-{letter}" for role, tier, letter in SEATS}

SHIPPED = ("codex", "default", "lyceum")
"""The contexts the package ships."""


def read(path: str) -> str:
    return DEFAULTS.joinpath(path).read_text()


def shared() -> dict:
    return jsonc.loads(read("opencode.jsonc"))


def context(name: str) -> dict:
    return jsonc.loads(read(f"contexts/{name}.jsonc"))


def base(model: str) -> str:
    """The model without its reasoning variant."""
    return model.partition("#")[0]


def variant(model: str) -> str:
    return model.partition("#")[2]


def files(home: Home) -> set[str]:
    return {str(path.relative_to(home.harness)) for path in home.harness.rglob("*") if path.is_file()}


@pytest.fixture
def seeded(tmp_path) -> Home:
    home = Home(tmp_path)
    harness.sync(home)
    return home


def test_the_first_sync_copies_the_harness_with_its_stamp(tmp_path):
    home = Home(tmp_path)
    assert harness.sync(home) == f"Copied the default harness to {home.harness}."
    for name in ("AGENTS.md", "opencode.jsonc", "cli.json", "agents/lead.md", "agents/maintain.md",
                 "prompts/worker.md", "prompts/reviewer.md", "prompts/judge.md", "contexts/default.jsonc",
                 "contexts/lyceum.jsonc", "contexts/codex.jsonc", "skills/tidy-memory/SKILL.md", "scripts/cost.py"):
        assert (home.harness / name).is_file(), name
    assert (home.harness / "skills").is_dir()
    assert not (home.harness / "__init__.py").exists()
    assert not (home.harness.parent / "opencode.seeding").exists()
    assert (home.harness / ".stamp").read_text().startswith(f"{__version__} ")


def test_a_harness_with_the_stamp_of_the_package_is_left_alone(seeded):
    rules = seeded.harness / "AGENTS.md"
    rules.write_text("a trial in crew --maintain\n")
    assert harness.sync(seeded) is None
    assert rules.read_text() == "a trial in crew --maintain\n"


def test_another_stamp_replaces_every_file(seeded):
    before = files(seeded)
    (seeded.harness / ".stamp").write_text("0.4.2 0123456789abcdef\n")
    (seeded.harness / "AGENTS.md").write_text("old rules\n")
    (seeded.harness / "prompts" / "worker.md").unlink()
    (seeded.harness / "prompts" / "dev.md").write_text("a prompt the package no longer ships\n")
    (seeded.harness / "skills" / "old").mkdir()
    (seeded.harness / "skills" / "old" / "SKILL.md").write_text("an old skill\n")
    (seeded.harness / "contexts" / "default.jsonc").write_text("{}")

    message = harness.sync(seeded)

    assert message == (
        f"Replaced the harness in {seeded.harness} (from Crew 0.4.2) by the one of Crew {__version__}."
    )
    assert files(seeded) == before
    assert (seeded.harness / "AGENTS.md").read_text() == read("AGENTS.md")
    assert (seeded.harness / "contexts" / "default.jsonc").read_text() == read("contexts/default.jsonc")
    assert not (seeded.harness / "skills" / "old").exists()
    assert harness.sync(seeded) is None


def test_a_harness_without_a_stamp_is_replaced(seeded):
    (seeded.harness / ".stamp").unlink()
    (seeded.harness / "agents" / "judge.md").write_text("from a version before the stamp\n")
    assert "(without a stamp)" in harness.sync(seeded)
    assert not (seeded.harness / "agents" / "judge.md").exists()


def test_the_package_ships_the_default_the_lyceum_and_the_codex_context(seeded):
    assert contexts.names(seeded) == ["codex", "default", "lyceum"]


def test_the_contexts_the_package_does_not_ship_stay(seeded):
    (seeded.harness / ".stamp").write_text("0.4.2 0123456789abcdef\n")
    company = seeded.harness / "contexts" / "company.jsonc"
    company.write_text('{ "model": "lyceum/z-ai/glm-5.3" }')
    (seeded.harness / "contexts" / "notes.md").write_text("not a context\n")

    message = harness.sync(seeded)

    assert message.endswith("Kept your contexts: company.")
    assert company.read_text() == '{ "model": "lyceum/z-ai/glm-5.3" }'
    assert not (seeded.harness / "contexts" / "notes.md").exists()
    assert contexts.names(seeded) == ["codex", "company", "default", "lyceum"]


def test_the_directory_of_the_harness_stays_the_one_running_jails_mounted(seeded):
    inode = seeded.harness.stat().st_ino
    (seeded.harness / ".stamp").write_text("0.4.2 0123456789abcdef\n")
    harness.sync(seeded)
    assert seeded.harness.stat().st_ino == inode


def test_an_interrupted_replacement_is_done_again(seeded):
    (seeded.harness / ".stamp").unlink()
    (seeded.harness / "opencode.jsonc").unlink()
    staging = seeded.harness.parent / "opencode.seeding"
    staging.mkdir()
    (staging / "half").write_text("")
    assert harness.sync(seeded) is not None
    assert (seeded.harness / "opencode.jsonc").is_file()
    assert not (seeded.harness / "half").exists()
    assert not staging.exists()


def test_the_rules_are_the_jails_and_then_the_whole_agents_file_of_this_repository():
    rules = read("AGENTS.md")
    users = (Path(__file__).parent.parent / "AGENTS.md").read_text()
    assert rules.endswith(users)
    jail_rules = rules.removesuffix(users)
    assert "No file of a project and no habit overrides them." in jail_rules
    assert "The project. Its own instruction files" in jail_rules
    assert "the jail rule holds" in jail_rules
    assert 'Neither overrides the rules under "Changes" on pushing and any other change to the Git history' in " ".join(
        jail_rules.split()
    )
    assert "Never pull, and never merge or rebase onto a remote branch" in jail_rules


def test_a_jail_rule_keeps_the_history_of_a_task_and_gives_a_worker_its_own_commits():
    jail_rules = " ".join(read("AGENTS.md").partition("# Rules for AI agents")[0].split())
    assert "stays as it is unless the task explicitly asks to change it" in jail_rules
    assert "The commits a worker added on its branch are its own" in jail_rules
    assert "without the user's word and without a backup" in jail_rules
    assert "A worker that rewrites its own commits needs neither the approval nor the backup" in jail_rules


def test_a_jail_rule_forbids_what_deletes_the_records_of_the_users_worktrees():
    jail_rules = " ".join(read("AGENTS.md").partition("# Rules for AI agents")[0].split())
    assert "Never run `git gc`, `git maintenance` or `git worktree prune`." in jail_rules
    assert "record in `.git/worktrees/` of each of the user's worktrees that the jail does not mount" in jail_rules


def test_a_worker_gets_the_base_and_its_reviewer_checks_that_it_stays():
    lead = " ".join(read("agents/lead.md").split())
    assert "each with the task, the path of its worktree, `base`" in lead
    assert "the commit your work starts from (`base`)" in " ".join(read("prompts/worker.md").split())
    assert "git -C <worktree> merge-base --is-ancestor <base> HEAD" in read("prompts/reviewer.md")


def test_the_shared_config_selects_the_agent_and_loads_the_preferences():
    config = shared()
    assert config["default_agent"] == "{env:CREW_AGENT}"
    assert config["instructions"] == ["{env:CREW_PROJECT}/AGENTS.md", "~/.crew/preferences.md"]
    assert config["mcp"]["servers"]["tokensave"]["command"] == ["tokensave", "serve"]


def statements(config: dict, action: str) -> list[tuple[str, str]]:
    """The resource and the effect of every policy statement of one action, in order."""
    return [(policy["resource"], policy["effect"]) for policy in config["policies"] if policy["action"] == action]


def test_a_search_needs_no_answer_from_the_user():
    assert shared()["websearch"] == {"provider": "random"}


def test_a_session_on_a_1m_window_compacts_at_200k_and_writes_no_summary_ahead():
    compaction = shared()["compaction"]
    assert set(compaction) == {"buffer", "background"}
    assert 1_048_576 - compaction["buffer"] == 200_000
    assert compaction["background"] is False


def test_the_shared_config_allows_no_mcp_server_but_tokensave():
    assert statements(shared(), "mcp.use") == [("*", "deny"), ("tokensave", "allow")]


def test_the_shared_config_denies_every_provider():
    assert statements(shared(), "provider.use") == [("*", "deny")]


def test_the_shipped_configs_pass_the_launchers_validation(seeded):
    for name in contexts.names(seeded):
        contexts.require_models(seeded, name)


def test_key_variables_come_from_the_providers_that_declare_them(seeded):
    assert contexts.expected_keys(seeded, "default") == ["OPENROUTER_API_KEY"]
    assert contexts.expected_keys(seeded, "lyceum") == ["LYCEUM_API_KEY"]
    assert contexts.expected_keys(seeded, "codex") == []


def test_every_tokensave_tool_is_denied_and_read_tools_are_allowed_by_name():
    first, *allowed = statements(shared(), "tool.use")
    assert first == ("tokensave_*", "deny")
    assert all(effect == "allow" for _, effect in allowed)
    names = {re.fullmatch(r"tokensave_(tokensave_[a-z_]+):\*", resource).group(1) for resource, _ in allowed}
    assert {"tokensave_context", "tokensave_search", "tokensave_read", "tokensave_more"} <= names
    writing = {
        "str_replace", "multi_str_replace", "insert_at", "insert_at_symbol", "replace_lines", "replace_symbol",
        "delete_symbol", "create_file", "rename", "ast_grep_rewrite", "diagnostics", "run_affected_tests",
        "record_decision", "record_code_area", "session_start", "session_end", "vuln_reachability",
    }
    assert not names & {f"tokensave_{name}" for name in writing}


@pytest.mark.parametrize("role", ROLES)
def test_a_role_that_works_in_a_worktree_is_told_where_its_shell_starts(role):
    prompt = " ".join(read(f"prompts/{role}.md").split())
    assert "Your shell starts in the project's checkout on every call" in prompt
    assert "`workdir`" in prompt


@pytest.mark.parametrize("role", ROLES)
def test_the_role_prompts_hold_the_loop_guards(role):
    prompt = " ".join(read(f"prompts/{role}.md").split())
    for guard in ("before you start", "Each command runs once", "one suite run and one build",
                  "names the worktree it runs in, in the command itself", "first response"):
        assert guard in prompt, (role, guard)


def test_the_harness_declares_a_subagent_per_role_tier_and_seat_and_disables_opencodes_own():
    agents = shared()["agents"]
    assert {name for name, agent in agents.items() if agent.get("disabled")} == {"build", "plan", "general", "explore"}
    assert {name for name, agent in agents.items() if not agent.get("disabled")} == SUBAGENTS


def test_a_subagent_has_the_prompt_and_the_permissions_of_its_role_and_no_model():
    agents = shared()["agents"]

    def denied(name: str) -> set[str]:
        return {rule["action"] for rule in agents[name]["permissions"][1:] if rule["effect"] == "deny"}

    for role, tier, letter in SEATS:
        name = f"{role}-{tier}-{letter}"
        agent = agents[name]
        assert agent["mode"] == "subagent", name
        assert agent["system"] == f"{{file:~/.config/opencode/prompts/{role}.md}}", name
        assert agent["description"].endswith(f"{tier.capitalize()} tier, seat {letter}."), name
        assert "model" not in agent, name
        assert agent["permissions"][0] == {"action": "*", "resource": "*", "effect": "allow"}, name
        assert all(rule["resource"] == "*" for rule in agent["permissions"]), name
    for role, tier, letter in SEATS:
        assert denied(f"{role}-{tier}-{letter}") == {
            "worker": {"subagent", "question"},
            "reviewer": {"edit", "subagent", "question"},
            "judge": {"edit", "webfetch", "websearch", "subagent", "question"},
        }[role]


@pytest.mark.parametrize("name", SHIPPED)
def test_a_context_allows_only_its_providers(name):
    config = context(name)
    assert config["policies"][0] == {"action": "provider.use", "resource": "*", "effect": "deny"}
    allowed = {policy["resource"] for policy in config["policies"][1:] if policy["effect"] == "allow"}
    assert allowed == set(config["providers"])


@pytest.mark.parametrize("name, provider, key", [("default", "openrouter", "OPENROUTER_API_KEY"),
                                                  ("lyceum", "lyceum", "LYCEUM_API_KEY")])
def test_a_context_names_the_variable_of_its_key(name, provider, key):
    assert context(name)["providers"][provider]["env"] == [key]


def test_the_default_context_routes_to_the_cheapest_endpoint_that_keeps_no_data():
    body = context("default")["providers"]["openrouter"]["body"]
    assert body == {"provider": {"zdr": True, "data_collection": "deny", "ignore": ["google-vertex", "openai"],
                                 "sort": "price"}}


def test_the_lyceum_context_sends_no_retention_field_its_api_does_not_have():
    assert "body" not in context("lyceum")["providers"]["lyceum"]


def test_the_codex_context_has_no_key_variable_and_no_retention_field():
    config = context("codex")
    assert config["providers"] == {"openai": {}}
    assert "body" not in config["providers"]["openai"]


@pytest.mark.parametrize("name", SHIPPED)
def test_a_context_holds_a_pinned_model_per_agent_and_nothing_else(name):
    config = context(name)
    agents = config["agents"]
    assert set(agents) == SUBAGENTS | {"lead", "maintain", "title"}
    for agent_name, agent in agents.items():
        assert set(agent) == {"model"}, agent_name
        provider, _, model = agent["model"].partition("/")
        assert provider in config["providers"], agent_name
        assert model and "latest" not in model, agent_name


def test_the_seeded_default_context_passes_the_launchers_check(seeded):
    assert contexts.unpinned(seeded, "default") == []


@pytest.mark.parametrize("name", SHIPPED)
def test_the_roles_of_one_seat_share_a_model_and_a_tier_holds_three_distinct_models(name):
    agents = context(name)["agents"]
    for tier in TIERS:
        for letter in SEAT_LETTERS:
            models = {base(agents[f"{role}-{tier}-{letter}"]["model"])
                      for role in ROLES if (role, tier, letter) in SEATS}
            assert len(models) == 1, (name, tier, letter)
        seats = {base(agents[f"worker-{tier}-{letter}"]["model"]) for letter in SEAT_LETTERS}
        assert len(seats) == 3, (name, tier)


def test_the_lyceum_context_names_only_models_its_provider_offers():
    config = context("lyceum")
    offered = config["providers"]["lyceum"]["models"]
    named = [config["model"], *[agent["model"] for agent in config["agents"].values()]]
    assert all(model.removeprefix("lyceum/") in offered for model in named), named


@pytest.mark.parametrize("name", SHIPPED)
def test_lead_runs_on_a_model_of_the_standard_tier(name):
    agents = context(name)["agents"]
    standard = {base(agents[f"worker-standard-{letter}"]["model"]) for letter in SEAT_LETTERS}
    assert base(agents["lead"]["model"]) in standard


@pytest.mark.parametrize("name", SHIPPED)
def test_a_context_runs_maintain_on_the_model_of_lead(name):
    agents = context(name)["agents"]
    assert agents["maintain"]["model"] == agents["lead"]["model"]


LEVELS = ("low", "medium", "high")
"""The graded reasoning variants a seat may take, in order. `none` and `thinking` switch reasoning off and on."""


def test_every_agent_of_default_but_title_names_a_variant_below_the_models_top_level():
    agents = context("default")["agents"]
    assert variant(agents.pop("title")["model"]) == ""  # OpenCode turns the title's reasoning off
    for name, agent in agents.items():
        assert variant(agent["model"]) in (*LEVELS, "thinking"), name


def test_lead_and_maintain_reason_high():
    agents = context("default")["agents"]
    assert variant(agents["lead"]["model"]) == variant(agents["maintain"]["model"]) == "high"


def test_reasoning_rises_with_the_tier_and_a_review_reasons_at_least_as_much_as_the_work():
    agents = context("default")["agents"]

    def level(role, tier, letter):
        return variant(agents[f"{role}-{tier}-{letter}"]["model"])

    for letter in SEAT_LETTERS:
        for role in ROLES:
            graded = [LEVELS.index(level(role, tier, letter)) for tier in TIERS
                      if (role, tier, letter) in SEATS and level(role, tier, letter) in LEVELS]
            assert graded == sorted(graded), (role, letter)
        for tier in TIERS:
            work = level("worker", tier, letter)
            for role in ("reviewer", "judge"):
                if (role, tier, letter) in SEATS and work in LEVELS:
                    assert LEVELS.index(level(role, tier, letter)) >= LEVELS.index(work), (role, tier, letter)
    assert {level(role, "fast", letter) for role, tier, letter in SEATS if tier == "fast"} <= {"low", "thinking"}
    assert {level(role, "frontier", letter) for role, tier, letter in SEATS if tier == "frontier"} == {"high"}


def test_the_lyceum_context_names_no_variant():
    config = context("lyceum")
    assert all("#" not in agent["model"] for agent in config["agents"].values())


def test_every_agent_of_codex_but_title_names_a_graded_variant():
    agents = context("codex")["agents"]
    assert variant(agents.pop("title")["model"]) == ""
    for name, agent in agents.items():
        assert variant(agent["model"]) in LEVELS, name


def test_codex_reasoning_rises_with_the_tier_and_a_review_reasons_at_least_as_much_as_the_work():
    agents = context("codex")["agents"]

    def level(role, tier, letter):
        return variant(agents[f"{role}-{tier}-{letter}"]["model"])

    assert variant(agents["lead"]["model"]) == variant(agents["maintain"]["model"]) == "high"
    for letter in SEAT_LETTERS:
        for role in ROLES:
            graded = [LEVELS.index(level(role, tier, letter)) for tier in TIERS if (role, tier, letter) in SEATS]
            assert graded == sorted(graded), (role, letter)
        for tier in TIERS:
            for role in ("reviewer", "judge"):
                if (role, tier, letter) in SEATS:
                    assert LEVELS.index(level(role, tier, letter)) >= LEVELS.index(level("worker", tier, letter))
    assert {level(role, "fast", letter) for role, tier, letter in SEATS if tier == "fast"} == {"low"}
    assert {level(role, "frontier", letter) for role, tier, letter in SEATS if tier == "frontier"} == {"high"}


RECORD = Path(__file__).parent.parent / "MODELS.md"
"""The seat record: the lineups, the decision log, the incident flags and the ban list."""


def lineup(name: str) -> dict[str, str]:
    """The seats and models that MODELS.md records for one shipped context."""
    section = RECORD.read_text().partition(f"### `{name}`")[2].partition("\n#")[0]
    return dict(re.findall(r"^\| ([a-z ]+) \| `([^`]+)` \|$", section, re.MULTILINE))


@pytest.mark.parametrize("name", SHIPPED)
def test_the_record_holds_the_lineup_the_context_ships(name):
    seated = lineup(name)
    assert set(seated) == {"lead", "maintain", "title"} | {f"{tier} {letter}" for tier in TIERS
                                                           for letter in SEAT_LETTERS}
    agents = context(name)["agents"]
    for seat, model in seated.items():
        if " " in seat:
            tier, letter = seat.split()
            for role in ROLES:
                if (role, tier, letter) in SEATS:
                    assert base(agents[f"{role}-{tier}-{letter}"]["model"]) == model, (name, seat, role)
        else:
            assert base(agents[seat]["model"]) == model, (name, seat)


def test_the_record_holds_the_incident_flags_and_no_ban_yet():
    record = RECORD.read_text()
    incidents = record.partition("## Incidents")[2].partition("\n## ")[0]
    for model, kind in [("openrouter/deepseek/deepseek-v4.1-flash-1017", "deliberation loop"),
                        ("openrouter/z-ai/glm-5.3-flash", "repeated-command loop")]:
        row = next(line for line in incidents.splitlines() if f"`{model}`" in line)
        assert kind in row and "keeps its seat" in row, model
    assert record.partition("## Bans")[2].strip().startswith("None.")


def frontmatter(path: str) -> str:
    return re.match(r"---\n(.*?)\n---\n", read(path), re.DOTALL).group(1)


def rules(path: str) -> list[tuple[str, str, str]]:
    return re.findall(r'- action: (\S+)\n\s+resource: (\S+)\n\s+effect: (\S+)', frontmatter(path))


def test_lead_and_maintain_are_primary():
    assert "mode: primary" in frontmatter("agents/lead.md")
    assert "mode: primary" in frontmatter("agents/maintain.md")


def test_lead_edits_only_the_memory():
    edits = [rule for rule in rules("agents/lead.md") if rule[0] == "edit"]
    assert edits == [("edit", '"*"', "deny"), ("edit", '"~/.crew/**"', "allow")]


def test_lead_launches_only_the_three_roles_and_has_no_web():
    found = rules("agents/lead.md")
    assert [rule for rule in found if rule[0] == "subagent"] == [
        ("subagent", '"*"', "deny"),
        ("subagent", '"worker-*"', "allow"),
        ("subagent", '"reviewer-*"', "allow"),
        ("subagent", '"judge-*"', "allow"),
    ]
    assert ("webfetch", '"*"', "deny") in found
    assert ("websearch", '"*"', "deny") in found


def test_the_prompt_of_lead_names_the_six_levels_and_the_two_minimums():
    prompt = read("agents/lead.md")
    for level in range(1, 7):
        assert f"| {level} |" in prompt
    assert "Research is at least level 2. Coding is at least level 3." in prompt


def test_lead_removes_a_branch_only_on_the_users_word_and_after_a_backup():
    prompt = read("agents/lead.md")
    flat = " ".join(prompt.split())
    assert "remove a branch only on the user's word" in flat
    assert prompt.count("git branch -D") == 1
    assert flat.index("Once the user agrees") < flat.index("git tag backup/") < flat.index("git branch -D")


def test_lead_records_the_cost_the_script_reads_at_the_start_and_the_end_of_a_run():
    prompt = read("agents/lead.md")
    flat = " ".join(prompt.split())
    assert prompt.count("python3 ~/.config/opencode/scripts/cost.py ") == 2
    assert flat.index("cost.py start") < flat.index("cost.py run --since <figure> <session ID>...")
    record = json.loads(re.search(r"```json\n(.*)\n```", prompt).group(1))
    assert {"lead_usd", "usd"} <= set(record)
    assert all({"worker_usd", "reviewer_usd"} <= set(attempt) for attempt in record["attempts"])
    assert "Copy a null: it marks tokens that nothing priced" in flat


@pytest.mark.parametrize("path", ["agents/maintain.md", "skills/tidy-memory/SKILL.md"])
def test_a_summary_of_the_runs_holds_their_cost_and_reads_null_as_unpriced(path):
    text = " ".join(read(path).split())
    assert "`*_usd` fields, null where nothing priced the tokens" in text


def test_the_seat_review_rechecks_the_providers_the_default_context_ignores():
    prompt = " ".join(read("agents/maintain.md").split())
    assert "Compare `provider.ignore` in `contexts/default.jsonc`" in prompt
    assert "https://openrouter.ai/api/v1/endpoints/zdr marks `safety_retention`" in prompt


def test_the_harness_ships_the_tidy_memory_skill():
    skill = read("skills/tidy-memory/SKILL.md")
    assert skill.startswith("---\nname: Tidy Memory\n")
    text = " ".join(skill.split())
    assert "~/.crew/<context>/preferences.md" in text
    assert "No other context's memory is mounted" in text
    assert "A lesson for the rules, a prompt or a skill is a change to the Crew repository" in text
    assert "edit no harness file for it" in text
    assert "act on the user's word" in text


def test_a_context_of_the_users_keeps_its_name_when_a_new_version_ships_one_of_that_name(seeded):
    (seeded.harness / "contexts" / "lyceum.jsonc").write_text('{ "model": "lyceum/z-ai/glm-5.3" }')
    (seeded.harness / ".contexts").write_text("codex\ndefault\n")
    (seeded.harness / ".stamp").write_text("0.4.2 0123456789abcdef\n")

    message = harness.sync(seeded)

    aside = seeded.harness / "contexts" / "lyceum.jsonc.shipped"
    assert message.endswith(
        f"Kept your contexts: lyceum. Crew {__version__} ships a context lyceum too: yours stays, and the shipped one "
        f"is {aside}."
    )
    assert (seeded.harness / "contexts" / "lyceum.jsonc").read_text() == '{ "model": "lyceum/z-ai/glm-5.3" }'
    assert aside.read_text() == read("contexts/lyceum.jsonc")
    assert contexts.names(seeded) == ["codex", "default", "lyceum"]

    (seeded.harness / ".stamp").write_text("0.4.3 0123456789abcdef\n")
    assert "ships a context lyceum too" in harness.sync(seeded)
    assert (seeded.harness / "contexts" / "lyceum.jsonc").read_text() == '{ "model": "lyceum/z-ai/glm-5.3" }'


def test_a_shipped_context_arrives_once_the_users_of_that_name_is_gone(seeded):
    (seeded.harness / "contexts" / "lyceum.jsonc").write_text('{ "model": "lyceum/z-ai/glm-5.3" }')
    (seeded.harness / ".contexts").write_text("codex\ndefault\n")
    (seeded.harness / ".stamp").write_text("0.4.2 0123456789abcdef\n")
    harness.sync(seeded)
    (seeded.harness / "contexts" / "lyceum.jsonc").unlink()
    (seeded.harness / ".stamp").write_text("0.4.3 0123456789abcdef\n")

    assert harness.sync(seeded).endswith(f"by the one of Crew {__version__}.")
    assert (seeded.harness / "contexts" / "lyceum.jsonc").read_text() == read("contexts/lyceum.jsonc")
    assert not (seeded.harness / "contexts" / "lyceum.jsonc.shipped").exists()
    assert (seeded.harness / ".contexts").read_text() == "codex\ndefault\nlyceum\n"


def test_a_copy_without_the_list_of_its_contexts_counts_default_and_lyceum_as_the_packages(seeded):
    (seeded.harness / ".contexts").unlink()
    assert harness.owned_contexts(seeded) == {"default", "lyceum"}
    (seeded.harness / "contexts" / "lyceum.jsonc").write_text("{}")
    (seeded.harness / ".stamp").write_text("0.4.2 0123456789abcdef\n")
    harness.sync(seeded)
    assert (seeded.harness / "contexts" / "lyceum.jsonc").read_text() == read("contexts/lyceum.jsonc")
    assert (seeded.harness / ".contexts").read_text() == "default\nlyceum\n"


def test_a_copy_without_the_list_keeps_a_context_of_the_users_that_a_newer_package_ships(seeded, monkeypatch):
    """As if the package shipped `lyceum` first after the versions without the list."""
    monkeypatch.setattr(harness, "PLACED_BEFORE_THE_LIST", frozenset({"default"}))
    (seeded.harness / ".contexts").unlink()
    (seeded.harness / "contexts" / "lyceum.jsonc").write_text("{}")
    (seeded.harness / ".stamp").write_text("0.4.2 0123456789abcdef\n")
    assert "ships a context lyceum too" in harness.sync(seeded)
    assert (seeded.harness / "contexts" / "lyceum.jsonc").read_text() == "{}"
