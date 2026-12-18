import pytest

from crew import contexts, harness
from crew.errors import CrewError


def test_a_sole_context_is_selected_without_input(home):
    assert contexts.choose(home, None, home.harness) == "default"


def test_contexts_are_the_config_files_of_the_harness(home):
    (home.harness / "shipped-contexts" / "company.jsonc").write_text("{}")
    (home.harness / "shipped-contexts" / "notes.md").write_text("not a context")
    assert contexts.names(home) == ["company", "default"]


def test_an_unknown_context_stops_and_lists_the_known_ones(home):
    assert contexts.choose(home, "default", home.harness) == "default"
    with pytest.raises(CrewError) as error:
        contexts.choose(home, "company", home.harness)
    assert 'no context "company"' in error.value.message
    assert "Known contexts: default." in error.value.message


def test_a_context_name_that_is_not_a_file_name_stops(home):
    with pytest.raises(CrewError) as error:
        contexts.choose(home, "../escape", home.harness)
    assert "not a usable context name" in error.value.message


def test_expected_keys_come_from_the_providers_of_the_context(home):
    assert contexts.expected_keys({"providers": {"p": {"env": ["OPENROUTER_API_KEY"]}}}) == ["OPENROUTER_API_KEY"]


def test_a_missing_key_file_stops_with_the_file_and_the_variables(home):
    with pytest.raises(CrewError) as error:
        contexts.key_file(home, "default", ["OPENROUTER_API_KEY"])
    assert str(home.key_file("default")) in error.value.message
    assert "It must define OPENROUTER_API_KEY." in error.value.message
    assert "takes a login" not in error.value.message


def test_a_context_whose_provider_needs_no_key_names_its_empty_key_file(home):
    (home.harness / "shipped-contexts" / "codex.jsonc").write_text('{ "providers": { "openai": {} } }')
    with pytest.raises(CrewError) as error:
        contexts.key_file(home, "codex", [])
    message = error.value.message
    assert f"install -m 600 /dev/null {home.key_file('codex')}" in message
    assert "the file may stay empty" in message
    assert "It must define" not in message
    assert "made once for the context and kept in its database" in message
    assert "run `crew --login --context codex`" in message
    assert "paste that address" in message


def test_a_key_file_others_can_read_stops(home):
    path = home.key_file("default")
    path.parent.mkdir(parents=True)
    path.write_text("OPENROUTER_API_KEY=secret\n")
    path.chmod(0o640)
    with pytest.raises(CrewError) as error:
        contexts.key_file(home, "default", ["OPENROUTER_API_KEY"])
    assert f"chmod 600 {path}" in error.value.message


def test_a_key_file_its_owner_cannot_read_stops(home):
    path = home.key_file("default")
    path.parent.mkdir(parents=True)
    path.write_text("OPENROUTER_API_KEY=secret\n")
    path.chmod(0o200)
    with pytest.raises(CrewError) as error:
        contexts.key_file(home, "default", ["OPENROUTER_API_KEY"])
    assert f"chmod 600 {path}" in error.value.message


def test_a_private_key_file_is_returned(home):
    path = home.key_file("default")
    path.parent.mkdir(parents=True)
    path.write_text("OPENROUTER_API_KEY=secret\n")
    path.chmod(0o600)
    assert contexts.key_file(home, "default", ["OPENROUTER_API_KEY"]) == path


def test_a_key_file_that_is_a_directory_stops(home):
    home.key_file("default").mkdir(parents=True)
    with pytest.raises(CrewError) as error:
        contexts.key_file(home, "default", ["OPENROUTER_API_KEY"])
    assert "is not a file" in error.value.message


@pytest.mark.parametrize(
    "content, message",
    [
        (b"OPENROUTER_API_KEY\n", "Bare host imports are not allowed."),
        (b"OPENROUTER_API_KEY=ok\nGH_TOKEN\n", "Bare host imports are not allowed."),
        (b"UNDECLARED=placeholder\n", "variable not declared"),
        (b"BAD-NAME=placeholder\n", "expected NAME=value"),
        (b"OPENROUTER_API_KEY =placeholder\n", "expected NAME=value"),
        (b"OPENROUTER_API_KEY=placeholder\0\n", "expected NAME=value"),
        (b"OPENROUTER_API_KEY=placeholder\nOPENROUTER_API_KEY=\n", "missing a value for OPENROUTER_API_KEY"),
        (b"OPENROUTER_API_KEY=placeholder\xff\n", "as UTF-8"),
    ],
)
def test_key_files_reject_bad_assignments_without_echoing_file_contents(home, content, message):
    path = home.key_file("default")
    path.parent.mkdir()
    path.write_bytes(content)
    path.chmod(0o600)
    with pytest.raises(CrewError, match=message) as error:
        contexts.key_file(home, "default", ["OPENROUTER_API_KEY"])
    assert "placeholder" not in error.value.message


def test_key_file_accepts_docker_comments_blanks_and_equals_in_values(home):
    path = home.key_file("default")
    path.parent.mkdir()
    path.write_bytes(b"\xef\xbb\xbf  # a comment\r\n\t\r\n OPENROUTER_API_KEY=fixture=a=b\r\nGH_TOKEN=fixture\n")
    path.chmod(0o600)
    assert contexts.key_file(home, "default", ["OPENROUTER_API_KEY"]) == path


@pytest.mark.parametrize("ending", [b"", b"\n", b"\r\n"])
def test_key_file_accepts_a_line_that_fits_dockers_scanner(home, ending):
    path = home.key_file("default")
    path.parent.mkdir()
    prefix = b"OPENROUTER_API_KEY="
    carriage_return = int(ending == b"\r\n")
    path.write_bytes(prefix + b"x" * (65535 - len(prefix) - carriage_return) + ending)
    path.chmod(0o600)
    assert contexts.key_file(home, "default", ["OPENROUTER_API_KEY"]) == path


@pytest.mark.parametrize(
    "line",
    [b"#" + b"x" * 65535, b"GH_TOKEN=fixture" + "é".encode() * 32768, b"#" + b"x" * 65534 + b"\r"],
)
def test_key_file_counts_comment_and_assignment_bytes_before_lf(home, line):
    path = home.key_file("default")
    path.parent.mkdir()
    path.write_bytes(b"OPENROUTER_API_KEY=fixture\n" + line + b"\n")
    path.chmod(0o600)
    with pytest.raises(CrewError, match=r":2: line exceeds Docker's env-file limit of 65535 bytes") as error:
        contexts.key_file(home, "default", ["OPENROUTER_API_KEY"])
    assert "fixture" not in error.value.message


@pytest.mark.parametrize("env", ['null', '"API_KEY"', '["BAD-NAME"]', '["VAR=VALUE"]', '[6]'])
def test_provider_env_must_declare_variable_names(home, env):
    declare(home, "{}", '{ "providers": { "p": { "env": ' + env + " } } }")
    with pytest.raises(CrewError, match="providers.p.env must be a list of environment variable names"):
        contexts.require_models(home, "default", home.harness)


PROVIDERS = '"providers": { "p": {} }, '


def declare(home, shared: str, context: str) -> None:
    """A harness that declares `lead` as a file and subagents in its config, and a context config."""
    (home.harness / "agents").mkdir()
    (home.harness / "agents" / "lead.md").write_text("")
    (home.harness / "opencode.jsonc").write_text(shared)
    (home.harness / "shipped-contexts" / "default.jsonc").write_text(context)


def context(agents: str) -> str:
    """A context config with the provider `p` and these agents."""
    return "{ " + PROVIDERS + '"agents": ' + agents + " }"


def test_a_context_that_gives_every_agent_a_model_has_none_unpinned(home):
    declare(
        home,
        '{ "agents": { "build": { "disabled": true }, "worker-fast-d": { "mode": "subagent" } } }',
        context('{ "lead": { "model": "p/m" }, "worker-fast-d": { "model": "p/n" }, "title": { "model": "p/o" } }'),
    )
    contexts.require_models(home, "default", home.harness)


def test_an_agent_without_a_model_stops_the_launch(home):
    declare(
        home,
        '{ "agents": { "worker-fast-d": { "mode": "subagent" }, "judge-fast-d": { "mode": "subagent" } } }',
        context('{ "worker-fast-d": { "model": "p/n" } }'),
    )
    with pytest.raises(CrewError) as error:
        contexts.require_models(home, "default", home.harness)
    assert "gives no model to 2 of the harness's agents: judge-fast-d, lead" in error.value.message
    assert str((home.harness / "shipped-contexts" / "default.jsonc")) in error.value.message


def test_a_context_takes_an_agent_out_by_disabling_it(home):
    declare(
        home,
        '{ "agents": { "worker-frontier-m": { "mode": "subagent" } } }',
        context('{ "lead": { "model": "p/m" }, "worker-frontier-m": { "disabled": true } }'),
    )
    contexts.require_models(home, "default", home.harness)


def test_an_agent_that_is_not_disabled_needs_a_model(home):
    declare(home, "{}", context('{ "lead": { "disabled": false } }'))
    with pytest.raises(CrewError, match="gives no model"):
        contexts.require_models(home, "default", home.harness)


@pytest.mark.parametrize(
    "shared, own, broken",
    [
        ("{ broken", "{}", "opencode.jsonc"),
        ("{}", '{ "model": "p/m }', "shipped-contexts/default.jsonc"),
        ("{}", "[]", "shipped-contexts/default.jsonc"),
    ],
)
def test_a_config_that_does_not_parse_stops_the_launch(home, shared, own, broken):
    declare(home, shared, own)
    with pytest.raises(CrewError) as error:
        contexts.require_models(home, "default", home.harness)
    assert f"{home.harness / broken} is broken" in error.value.message


def test_a_broken_context_of_the_package_names_the_stamp(home):
    """The package owns `lyceum.jsonc`, so the stamp restores it."""
    declare(home, "{}", "{}")
    (home.harness / "shipped-contexts" / "lyceum.jsonc").write_text("{ broken")
    with pytest.raises(CrewError) as error:
        contexts.require_models(home, "lyceum", home.harness)
    assert f"delete {home.harness / harness.STAMP}" in error.value.message
    assert "crew --maintain" not in error.value.message


@pytest.mark.parametrize("missing", ["opencode.jsonc", "shipped-contexts/default.jsonc"])
def test_a_missing_config_stops_the_launch(home, missing):
    declare(home, "{}", "{}")
    (home.harness / missing).unlink()
    with pytest.raises(CrewError) as error:
        contexts.require_models(home, "default", home.harness)
    assert "The file is missing." in error.value.message


def test_a_model_may_name_a_variant(home):
    declare(home, "{}", context('{ "lead": { "model": "p/m#high" }, "title": { "model": "p/vendor/m" } }'))
    contexts.require_models(home, "default", home.harness)


@pytest.mark.parametrize(
    "own, problem",
    [
        ('{ "model": 5 }', 'model is not a "provider/model" or "provider/model#variant": 5'),
        ('{ "providers": { "p": {} }, "model": "m" }', 'model is not a "provider/model" or'),
        (context('{ "lead": { "model": 5 } }'), 'agents.lead.model is not a "provider/model" or'),
        (context('{ "lead": { "model": "p/" } }'), 'agents.lead.model is not a "provider/model"'),
        (context('{ "lead": { "model": "p/m#" } }'), 'agents.lead.model is not a "provider/model"'),
        (context('{ "lead": { "model": "p/m#a#b" } }'), 'agents.lead.model is not a "provider/model"'),
        (context('{ "lead": { "model": "p#a/m" } }'), 'agents.lead.model is not a "provider/model"'),
        (context('{ "lead": { "model": "q/m" } }'), 'names the provider "q", which "providers" does not list'),
        (context('{ "lead": { "model": "p/m" }, "title": { "model": ["p/m"] } }'), "agents.title.model is not"),
        (context('{ "lead": { "model": "p/m", "disabled": "yes" } }'), "agents.lead.disabled is neither"),
        (context('{ "lead": "p/m" }'), "agents.lead is not an object."),
        ('{ "agents": [] }', '"agents" is not an object.'),
        ('{ "providers": [] }', '"providers" is not an object.'),
        ('{ "policies": {} }', '"policies" is not a list.'),
    ],
)
def test_a_context_that_does_not_validate_stops_the_launch(home, own, problem):
    declare(home, "{}", own)
    with pytest.raises(CrewError) as error:
        contexts.require_models(home, "default", home.harness)
    assert problem in error.value.message


@pytest.mark.parametrize(
    "statement",
    [
        '"deny"',
        '{ "action": "provider.use", "resource": "*", "effect": "denny" }',
        '{ "action": "provider.us", "resource": "*", "effect": "deny" }',
        '{ "action": "provider.use", "resource": "", "effect": "deny" }',
        '{ "action": "provider.use", "effect": "deny" }',
        '{ "action": ["provider.use"], "resource": "*", "effect": "deny" }',
    ],
)
@pytest.mark.parametrize("where", ["shared", "context"])
def test_a_malformed_policy_statement_stops_the_launch(home, where, statement):
    config = '{ "policies": [ ' + statement + " ] }"
    declare(home, *((config, "{}") if where == "shared" else ("{}", config)))
    with pytest.raises(CrewError) as error:
        contexts.require_models(home, "default", home.harness)
    assert "policies[0] is not a statement" in error.value.message
