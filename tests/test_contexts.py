import pytest

from crew import contexts
from crew.errors import CrewError


def test_contexts_are_the_config_files_of_the_harness(home):
    (home.harness / "contexts" / "company.jsonc").write_text("{}")
    (home.harness / "contexts" / "notes.md").write_text("not a context")
    assert contexts.names(home) == ["company", "default"]


def test_an_unknown_context_stops_and_lists_the_known_ones(home):
    assert contexts.require(home, "default") == "default"
    with pytest.raises(CrewError) as error:
        contexts.require(home, "company")
    assert 'no context "company"' in error.value.message
    assert "Known contexts: default." in error.value.message


def test_a_context_name_that_is_not_a_file_name_stops(home):
    with pytest.raises(CrewError) as error:
        contexts.require(home, "../escape")
    assert "not a usable context name" in error.value.message


def test_a_project_has_no_context_before_it_is_bound(home):
    assert contexts.bound(home, "shop-12345678") is None


def test_a_binding_is_one_line_and_can_be_replaced(home):
    contexts.bind(home, "shop-12345678", "default")
    assert home.binding("shop-12345678").read_text() == "default\n"
    assert contexts.bound(home, "shop-12345678") == "default"
    contexts.bind(home, "shop-12345678", "company")
    assert contexts.bound(home, "shop-12345678") == "company"


def test_a_binding_to_a_context_that_is_not_a_file_name_stops(home):
    home.binding("shop-12345678").parent.mkdir(parents=True)
    home.binding("shop-12345678").write_text("../escape\n")
    with pytest.raises(CrewError):
        contexts.bound(home, "shop-12345678")


def test_a_binding_to_a_name_that_is_not_a_file_name_is_not_written(home):
    with pytest.raises(CrewError):
        contexts.bind(home, "shop-12345678", "../escape")
    assert not home.binding("shop-12345678").exists()


def test_expected_keys_come_from_the_providers_of_the_context(home):
    assert contexts.expected_keys(home, "default") == ["OPENROUTER_API_KEY"]


def test_a_config_that_cannot_be_read_expects_no_keys(home):
    home.context_config("default").write_text("{ broken")
    assert contexts.expected_keys(home, "default") == []
    assert contexts.expected_keys(home, "missing") == []


def test_a_missing_key_file_stops_with_the_file_and_the_variables(home):
    with pytest.raises(CrewError) as error:
        contexts.key_file(home, "default")
    assert str(home.key_file("default")) in error.value.message
    assert "It must define OPENROUTER_API_KEY." in error.value.message


def test_the_directory_of_the_key_files_is_there_for_the_instructions_to_work(home):
    with pytest.raises(CrewError):
        contexts.key_file(home, "default")
    assert home.key_file("default").parent.stat().st_mode & 0o777 == 0o700


def test_a_key_file_others_can_read_stops(home):
    path = home.key_file("default")
    path.parent.mkdir(parents=True)
    path.write_text("OPENROUTER_API_KEY=secret\n")
    path.chmod(0o640)
    with pytest.raises(CrewError) as error:
        contexts.key_file(home, "default")
    assert f"chmod 600 {path}" in error.value.message


def test_a_key_file_its_owner_cannot_read_stops(home):
    path = home.key_file("default")
    path.parent.mkdir(parents=True)
    path.write_text("OPENROUTER_API_KEY=secret\n")
    path.chmod(0o200)
    with pytest.raises(CrewError) as error:
        contexts.key_file(home, "default")
    assert f"chmod 600 {path}" in error.value.message


def test_a_private_key_file_is_returned(home):
    path = home.key_file("default")
    path.parent.mkdir(parents=True)
    path.write_text("OPENROUTER_API_KEY=secret\n")
    path.chmod(0o600)
    assert contexts.key_file(home, "default") == path


def test_a_key_file_that_is_a_directory_stops(home):
    home.key_file("default").mkdir(parents=True)
    with pytest.raises(CrewError) as error:
        contexts.key_file(home, "default")
    assert "is not a file" in error.value.message


def declare(home, shared: str, context: str) -> None:
    """A harness that declares `lead` as a file and subagents in its config, and a context config."""
    (home.harness / "agents").mkdir()
    (home.harness / "agents" / "lead.md").write_text("")
    (home.harness / "opencode.jsonc").write_text(shared)
    home.context_config("default").write_text(context)


def test_a_context_that_gives_every_agent_a_model_has_none_unpinned(home):
    declare(
        home,
        '{ "agents": { "build": { "disabled": true }, "worker-fast-d": { "mode": "subagent" } } }',
        '{ "agents": { "lead": { "model": "p/m" }, "worker-fast-d": { "model": "p/n" }, "title": { "model": "p/o" } } }',
    )
    assert contexts.unpinned(home, "default") == []
    contexts.require_models(home, "default")


def test_an_agent_without_a_model_stops_the_launch(home):
    declare(
        home,
        '{ "agents": { "worker-fast-d": { "mode": "subagent" }, "judge-fast-d": { "mode": "subagent" } } }',
        '{ "agents": { "worker-fast-d": { "model": "p/n" } } }',
    )
    assert contexts.unpinned(home, "default") == ["judge-fast-d", "lead"]
    with pytest.raises(CrewError) as error:
        contexts.require_models(home, "default")
    assert "gives no model to 2 of the harness's agents: judge-fast-d, lead" in error.value.message
    assert str(home.context_config("default")) in error.value.message


def test_a_context_takes_an_agent_out_by_disabling_it(home):
    declare(
        home,
        '{ "agents": { "worker-frontier-m": { "mode": "subagent" } } }',
        '{ "agents": { "lead": { "model": "p/m" }, "worker-frontier-m": { "disabled": true } } }',
    )
    assert contexts.unpinned(home, "default") == []


def test_a_config_that_cannot_be_read_is_left_to_opencode(home):
    declare(home, "{ broken", "{}")
    assert contexts.unpinned(home, "default") == []
