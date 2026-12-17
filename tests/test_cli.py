import os
import subprocess
import sys

import pytest

from crew import __version__, harness
from crew.state import Home, slug

KEYS = {"default": "OPENROUTER_API_KEY", "lyceum": "LYCEUM_API_KEY"}
"""The variable a shipped context takes its key from. `codex` declares none and keeps an empty key file."""


class Host:
    """A host with its own home directory, a project, and the recording `docker`."""

    def __init__(self, tmp_path, fake_docker):
        self.docker = fake_docker
        self.user_home = tmp_path / "user"
        self.user_home.mkdir()
        self.home = Home(self.user_home / ".crew")
        self.project = tmp_path / "code" / "shop"
        self.project.mkdir(parents=True)
        self.slug = slug(self.project)
        gitconfig = tmp_path / "gitconfig"
        gitconfig.write_text("[user]\n\tname = Ada Lovelace\n\temail = ada@example.org\n")
        self.env = {
            **os.environ,
            "HOME": str(self.user_home),
            "GIT_CONFIG_GLOBAL": str(gitconfig),
            "GIT_CONFIG_NOSYSTEM": "1",
        }

    def crew(self, *arguments, answer: str = "default\n") -> subprocess.CompletedProcess:
        """Runs `crew`, and answers the question of the context with `default` unless the test says otherwise."""
        return subprocess.run(
            [sys.executable, "-m", "crew", *map(str, arguments)],
            env=self.env, input=answer, capture_output=True, text=True,
        )

    def add_keys(self, context: str = "default") -> None:
        path = self.home.key_file(context)
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        path.write_text("" if context == "codex" else f"{KEYS.get(context, 'OPENROUTER_API_KEY')}=secret\n")
        path.chmod(0o600)

    def add_context(self, context: str) -> None:
        """A context of the user's: a copy of the shipped one under another name, with its key file."""
        contexts = self.home.harness / "contexts"
        (contexts / f"{context}.jsonc").write_text((contexts / "default.jsonc").read_text())
        self.add_keys(context)

    def run_call(self) -> list[str]:
        return self.docker.call("run")


@pytest.fixture
def host(tmp_path, fake_docker):
    fake_docker.exit("container inspect", 1)
    return Host(tmp_path, fake_docker)


def option(call: list[str], name: str) -> list[str]:
    """The values of every occurrence of an option in a recorded call."""
    return [call[index + 1] for index, argument in enumerate(call) if argument == name]


def test_the_first_run_seeds_the_harness_binds_the_chosen_context_and_stops_for_the_key_file(host):
    result = host.crew(host.project)
    assert result.returncode == 1
    assert (host.home.harness / "agents" / "lead.md").is_file()
    assert "Copied the default harness" in result.stderr
    assert f"Context of {host.project} (codex, default, lyceum)" in result.stdout
    assert host.home.binding(host.slug).read_text() == "default\n"
    assert f"install -m 600 /dev/null {host.home.key_file('default')}" in result.stderr
    assert "It must define OPENROUTER_API_KEY." in result.stderr
    assert host.docker.calls() == []


def test_the_first_run_can_bind_the_lyceum_context_and_names_its_key(host):
    result = host.crew(host.project, answer="lyceum\n")
    assert result.returncode == 1
    assert host.home.binding(host.slug).read_text() == "lyceum\n"
    assert f"install -m 600 /dev/null {host.home.key_file('lyceum')}" in result.stderr
    assert "It must define LYCEUM_API_KEY." in result.stderr
    assert host.docker.calls() == []


def test_the_first_run_can_bind_codex_and_names_its_empty_key_file(host):
    result = host.crew(host.project, answer="codex\n")
    assert result.returncode == 1
    assert host.home.binding(host.slug).read_text() == "codex\n"
    assert f"install -m 600 /dev/null {host.home.key_file('codex')}" in result.stderr
    assert "the file may stay empty" in result.stderr
    assert "crew --login --context codex" in result.stderr
    assert "It must define" not in result.stderr
    assert host.docker.calls() == []


def test_with_several_contexts_the_first_run_asks_and_stores_the_answer(host):
    host.crew(host.project)
    host.home.binding(host.slug).unlink()
    host.add_context("company")
    result = host.crew(host.project, answer="company\n")
    assert result.returncode == 0, result.stderr
    assert f"Context of {host.project} (codex, company, default, lyceum)" in result.stdout
    assert host.home.binding(host.slug).read_text() == "company\n"


def test_a_bound_project_with_keys_starts_opencode_in_its_jail(host):
    host.crew(host.project)
    host.add_keys()
    result = host.crew(host.project)
    assert result.returncode == 0, result.stderr
    assert "Context of" not in result.stdout
    name = f"crew-{host.slug}"
    assert host.docker.calls()[:3] == [
        ["container", "inspect", name],
        ["info", "--format", "{{.NCPU}} {{.MemTotal}}"],
        ["image", "inspect", f"crew:{__version__}"],
    ]
    run = host.run_call()
    assert run[:4] == ["run", "--rm", "--init", "--interactive"]
    assert "--tty" not in run
    assert option(run, "--name") == [name]
    assert option(run, "--cap-drop") == ["ALL"]
    assert option(run, "--security-opt") == ["no-new-privileges:true"]
    assert option(run, "--cpus") == ["6"]
    assert option(run, "--memory") == [str(32 * 2**30)]
    assert option(run, "--pids-limit") == ["1024"]
    assert option(run, "--workdir") == [str(host.project)]
    assert option(run, "--env-file") == [str(host.home.key_file("default"))]
    assert "CREW_AGENT=lead" in option(run, "--env")
    assert "GIT_AUTHOR_EMAIL=ada@example.org" in option(run, "--env")
    assert f"type=bind,source={host.home.harness},target=/home/crew/.config/opencode,readonly" in option(run, "--mount")
    assert run[-3:] == [f"crew:{__version__}", "opencode", "--standalone"]
    assert "secret" not in " ".join(run)


def test_a_project_bound_to_the_lyceum_context_starts_with_its_own_key_file(host):
    host.crew(host.project, answer="lyceum\n")
    host.add_keys("lyceum")
    result = host.crew(host.project)
    assert result.returncode == 0, result.stderr
    run = host.run_call()
    assert option(run, "--env-file") == [str(host.home.key_file("lyceum"))]
    assert "CREW_CONTEXT=lyceum" in option(run, "--env")
    assert "crew.context=lyceum" in option(run, "--label")


def test_a_project_bound_to_codex_starts_with_its_empty_key_file(host):
    host.crew(host.project, answer="codex\n")
    host.add_keys("codex")
    result = host.crew(host.project)
    assert result.returncode == 0, result.stderr
    run = host.run_call()
    assert option(run, "--env-file") == [str(host.home.key_file("codex"))]
    assert "CREW_CONTEXT=codex" in option(run, "--env")
    assert "crew.context=codex" in option(run, "--label")


def test_the_jail_runs_with_the_user_and_the_labels_of_the_design(host):
    host.crew(host.project)
    host.add_keys()
    host.crew(host.project)
    run = host.run_call()
    assert option(run, "--user") == [f"{os.getuid()}:{os.getgid()}"]
    labels = option(run, "--label")
    assert "crew.managed=true" in labels
    assert "crew.context=default" in labels
    assert f"crew.project={host.slug}" in labels


def test_the_jail_keeps_the_index_and_the_free_models_out(host):
    host.crew(host.project)
    host.add_keys()
    host.crew(host.project)
    environment = option(host.run_call(), "--env")
    assert "OPENCODE_DISABLE_FREE_MODELS=1" in environment
    assert "OPENCODE_DISABLE_PROJECT_CONFIG=1" in environment
    assert f"CREW_PROJECT={host.project}" in environment
    assert "TOKENSAVE_STATE_DIR=/home/crew/.local/state/tokensave" in environment
    assert "TOKENSAVE_USER_CONFIG_DIR=/home/crew/.config/tokensave" in environment


def test_the_directory_defaults_to_the_current_one(host):
    host.crew(host.project)
    host.add_keys()
    result = subprocess.run([sys.executable, "-m", "crew"], env=host.env, cwd=host.project, capture_output=True)
    assert result.returncode == 0
    assert option(host.run_call(), "--workdir") == [str(host.project)]


def test_a_symlink_to_the_project_is_the_same_project(host, tmp_path):
    host.crew(host.project)
    host.add_keys()
    link = tmp_path / "link"
    link.symlink_to(host.project)
    assert host.crew(link).returncode == 0
    assert option(host.run_call(), "--name") == [f"crew-{host.slug}"]


def test_shell_starts_bash_in_the_same_jail(host):
    host.crew(host.project)
    host.add_keys()
    assert host.crew("--shell", host.project).returncode == 0
    run = host.run_call()
    assert run[-2:] == [f"crew:{__version__}", "bash"]
    assert option(run, "--name") == [f"crew-{host.slug}"]


def test_a_missing_image_is_built_before_the_jail_starts(host):
    host.crew(host.project)
    host.add_keys()
    host.docker.exit("image inspect", [1, 0])
    assert host.crew(host.project).returncode == 0
    commands = [call[0] for call in host.docker.calls()]
    assert commands == ["container", "info", "image", "buildx", "build", "image", "run"]


def test_a_second_launch_for_a_running_jail_is_refused(host):
    host.crew(host.project)
    host.add_keys()
    host.docker.exit("container inspect", 0)
    result = host.crew(host.project)
    assert result.returncode == 1
    assert f"already runs as the container crew-{host.slug}" in result.stderr
    assert [call[0] for call in host.docker.calls()] == ["container"]


def test_context_rebinds_the_project_and_starts(host):
    host.crew(host.project)
    host.add_context("company")
    result = host.crew("--context", "company", host.project)
    assert result.returncode == 0, result.stderr
    assert host.home.binding(host.slug).read_text() == "company\n"
    run = host.run_call()
    assert option(run, "--env-file") == [str(host.home.key_file("company"))]
    assert "CREW_CONTEXT=company" in option(run, "--env")
    assert f"type=bind,source={host.home.memory('company')},target=/home/crew/.crew" in option(run, "--mount")


def test_a_rebound_project_starts_in_the_home_of_its_new_context(host):
    host.crew(host.project)
    host.add_keys()
    host.add_context("company")
    assert host.crew(host.project).returncode == 0
    assert host.crew("--context", "company", host.project).returncode == 0
    homes = [option(call, "--mount") for call in host.docker.calls() if call[0] == "run"]
    assert f"type=bind,source={host.home.jail_home('default', host.slug)},target=/home/crew" in homes[0]
    assert f"type=bind,source={host.home.jail_home('company', host.slug)},target=/home/crew" in homes[1]


def test_an_unknown_context_is_refused_and_the_binding_stays(host):
    host.crew(host.project)
    result = host.crew("--context", "company", host.project)
    assert result.returncode == 1
    assert 'no context "company"' in result.stderr
    assert host.home.binding(host.slug).read_text() == "default\n"


def test_a_context_name_that_is_not_a_file_name_is_refused(host):
    host.crew(host.project)
    result = host.crew("--context", "../escape", host.project)
    assert result.returncode == 1
    assert "not a usable context name" in result.stderr


def test_a_binding_to_a_context_that_is_gone_asks_for_a_rebind(host):
    host.crew(host.project)
    host.add_context("company")
    host.crew("--context", "company", host.project)
    (host.home.harness / "contexts" / "company.jsonc").unlink()
    result = host.crew(host.project)
    assert result.returncode == 1
    assert 'bound to the context "company"' in result.stderr
    assert f"crew --context <name> {host.project}" in result.stderr


def test_a_binding_to_a_name_that_is_not_a_file_name_asks_for_a_rebind(host):
    host.crew(host.project)
    host.home.binding(host.slug).write_text("../escape\n")
    result = host.crew(host.project)
    assert result.returncode == 1
    assert "not a usable context name" in result.stderr
    assert f"crew --context <name> {host.project}" in result.stderr


def test_a_rebind_frees_a_binding_that_is_not_a_file_name(host):
    host.crew(host.project)
    host.add_keys()
    host.home.binding(host.slug).write_text("../escape\n")
    result = host.crew("--context", "default", host.project)
    assert result.returncode == 0, result.stderr
    assert host.home.binding(host.slug).read_text() == "default\n"
    assert host.docker.call("run")[-3] == f"crew:{__version__}"


def test_several_contexts_and_no_answer_start_nothing(host):
    host.crew(host.project)
    host.home.binding(host.slug).unlink()
    host.add_context("company")
    result = host.crew(host.project, answer="")
    assert result.returncode == 1
    assert not host.home.binding(host.slug).exists()
    assert host.docker.calls() == []


def test_maintain_asks_for_the_context_and_mounts_no_project(host):
    host.crew(host.project)
    host.add_keys()
    result = host.crew("--maintain", answer="default\n")
    assert result.returncode == 0, result.stderr
    assert "Context of the maintain session (codex, default, lyceum)" in result.stdout
    run = host.run_call()
    assert option(run, "--name") == ["crew-maintain"]
    assert option(run, "--workdir") == ["/home/crew/.crew"]
    assert "CREW_AGENT=maintain" in option(run, "--env")
    assert "crew.mode=maintain" in option(run, "--label")
    mounts = option(run, "--mount")
    assert f"type=bind,source={host.home.harness},target=/home/crew/.config/opencode" in mounts
    assert f"type=bind,source={host.home.memory('default')},target=/home/crew/.crew/default" in mounts
    assert not any(f"source={host.home.memory_root}," in mount for mount in mounts)
    assert not any(str(host.project) in mount for mount in mounts)


def test_maintain_asks_when_there_are_several_contexts(host):
    host.crew(host.project)
    host.add_keys()
    host.add_context("company")
    result = host.crew("--maintain", answer="company\n")
    assert result.returncode == 0, result.stderr
    assert "Context of the maintain session" in result.stdout
    assert "CREW_CONTEXT=company" in option(host.run_call(), "--env")


def test_maintain_with_a_context_does_not_ask(host):
    host.crew(host.project)
    host.add_keys()
    host.add_context("company")
    assert host.crew("--maintain", "--context", "default").returncode == 0
    run = host.run_call()
    assert "CREW_CONTEXT=default" in option(run, "--env")
    assert f"type=bind,source={host.home.jail_home('default', 'maintain')},target=/home/crew" in option(run, "--mount")


def test_a_refused_maintain_launch_leaves_the_mount_point_of_the_running_session(host):
    host.crew(host.project)
    host.add_keys()
    host.add_context("company")
    assert host.crew("--maintain", "--context", "company").returncode == 0
    running = host.home.jail_home("company", "maintain") / ".crew" / "company"
    host.docker.exit("container inspect", 0)
    result = host.crew("--maintain", "--context", "default")
    assert result.returncode == 1
    assert "A maintain session already runs as the container crew-maintain." in result.stderr
    assert running.is_dir()


def test_maintain_takes_no_directory(host):
    result = host.crew("--maintain", host.project)
    assert result.returncode == 2
    assert "takes no directory" in result.stderr


def test_a_directory_that_does_not_exist_is_a_usage_error(host, tmp_path):
    assert host.crew(tmp_path / "nowhere").returncode == 2


@pytest.mark.parametrize("refused", ["/", "the home directory", "above the home directory"])
def test_a_directory_that_holds_the_users_files_starts_nothing(host, refused):
    directory = {"/": "/", "the home directory": host.user_home, "above the home directory": host.user_home.parent}
    result = host.crew(directory[refused])
    assert result.returncode == 1
    assert "cannot be a project" in result.stderr
    assert not host.home.root.exists()
    assert host.docker.calls() == []


def test_the_current_directory_is_checked_too(host):
    result = subprocess.run([sys.executable, "-m", "crew"], env=host.env, cwd=host.user_home, capture_output=True)
    assert result.returncode == 1
    assert b"cannot be a project" in result.stderr
    assert not host.home.root.exists()


@pytest.mark.parametrize("place", ["above", "inside"])
def test_a_project_around_or_inside_crew_home_starts_nothing(host, tmp_path, place):
    state = tmp_path / "state"
    state.mkdir()
    host.env["CREW_HOME"] = str(host.project / "state" if place == "above" else state)
    inside = state / "wt"
    inside.mkdir()
    result = host.crew(host.project if place == "above" else inside)
    assert result.returncode == 1
    assert "Crew's state" in result.stderr
    assert host.docker.calls() == []


def test_a_subdirectory_of_a_repository_starts_nothing(host):
    subprocess.run(["git", "init", "--quiet", str(host.project)], env=host.env, check=True)
    (host.project / "service").mkdir()
    result = host.crew(host.project / "service")
    assert result.returncode == 1
    assert f"Start crew in {host.project}" in result.stderr
    assert not host.home.root.exists()
    assert host.docker.calls() == []


def test_version(host):
    assert host.crew("--version").stdout.strip() == f"crew, version {__version__}"


def test_a_docker_daemon_that_does_not_answer_stops_the_launch(host):
    host.crew(host.project)
    host.add_keys()
    host.docker.print("info", "")
    host.docker.exit("info", 1)
    result = host.crew(host.project)
    assert result.returncode == 1
    assert "does not answer `docker info`" in result.stderr
    assert [call[0] for call in host.docker.calls()] == ["container", "info"]


def test_a_launch_after_another_version_replaces_the_harness_and_keeps_the_users_context(host):
    host.crew(host.project)
    host.add_context("company")
    (host.home.harness / ".stamp").write_text("0.5.0 0123456789abcdef\n")
    (host.home.harness / "agents" / "judge.md").write_text("gone from the package\n")
    result = host.crew("--context", "company", host.project)
    assert result.returncode == 0, result.stderr
    assert "(from Crew 0.5.0)" in result.stderr
    assert "Kept your contexts: company." in result.stderr
    assert not (host.home.harness / "agents" / "judge.md").exists()
    assert "CREW_CONTEXT=company" in option(host.run_call(), "--env")


def test_a_context_written_for_other_agents_stops_the_launch(host):
    host.crew(host.project)
    host.add_context("company")
    (host.home.harness / "contexts" / "company.jsonc").write_text(
        '{ "providers": { "p": {} }, "agents": { "lead": { "model": "p/m" }, "dev-a": { "model": "p/n" } } }'
    )
    result = host.crew("--context", "company", host.project)
    assert result.returncode == 1
    assert 'The context "company" gives no model to 25 of the harness\'s agents' in result.stderr
    assert host.docker.calls() == []


def test_a_context_that_does_not_parse_starts_nothing(host):
    host.crew(host.project)
    host.add_context("company")
    path = host.home.harness / "contexts" / "company.jsonc"
    path.write_text(path.read_text().replace('"openrouter/z-ai/glm-5.3",', '"openrouter/z-ai/glm-5.3,', 1))
    for arguments in (["--context", "company", host.project], ["--maintain", "--context", "company"]):
        result = host.crew(*arguments)
        assert result.returncode == 1
        assert f"{path} is broken" in result.stderr
    assert host.docker.calls() == []


def test_a_broken_context_of_the_package_names_the_stamp(host):
    host.crew(host.project)
    path = host.home.harness / "contexts" / "lyceum.jsonc"
    path.write_text("{ broken")
    result = host.crew("--context", "lyceum", host.project)
    assert result.returncode == 1
    assert f"{path} is broken" in result.stderr
    assert f"delete {host.home.harness / harness.STAMP}" in result.stderr
    assert "crew --maintain" not in result.stderr
    assert host.docker.calls() == []


def test_crew_home_keeps_two_installations_apart(host, tmp_path):
    host.env["CREW_HOME"] = str(tmp_path / "other")
    result = host.crew(host.project)
    assert f"Copied the default harness to {tmp_path / 'other' / 'shared' / 'opencode'}." in result.stderr
    assert not host.home.root.exists()


LOGIN = ["opencode", "auth", "login", "--standalone"]


def test_login_signs_in_with_a_private_opencode_server_in_a_jail_of_the_context(host):
    result = host.crew("--login", "--context", "codex")
    assert result.returncode == 0, result.stderr
    run = host.run_call()
    assert run[-5:] == [f"crew:{__version__}", *LOGIN]
    assert option(run, "--name") == ["crew-login-codex"]
    assert option(run, "--workdir") == ["/home/crew"]
    assert option(run, "--env-file") == []
    assert option(run, "--cap-drop") == ["ALL"]
    assert "crew.mode=login" in option(run, "--label")
    assert "crew.context=codex" in option(run, "--label")
    env = option(run, "--env")
    assert "CREW_CONTEXT=codex" in env
    assert "OPENCODE_DB=/var/lib/opencode/opencode.db" in env
    assert option(run, "--mount") == [
        f"type=bind,source={host.home.harness},target=/home/crew/.config/opencode,readonly",
        f"type=bind,source={host.home.system('codex')},target=/etc/opencode,readonly",
        f"type=bind,source={host.home.database('codex')},target=/var/lib/opencode",
    ]


def test_the_login_lands_in_the_database_of_the_contexts_jails(host):
    host.crew(host.project, answer="codex\n")
    host.add_keys("codex")
    assert host.crew("--login", "--context", "codex").returncode == 0
    assert host.crew(host.project).returncode == 0
    assert host.crew("--maintain", "--context", "codex").returncode == 0
    host.add_keys("default")
    assert host.crew("--maintain", "--context", "default").returncode == 0
    database = f"type=bind,source={host.home.database('codex')},target=/var/lib/opencode"
    *codex, default = [call for call in host.docker.calls() if call[0] == "run"]
    assert [option(run, "--name")[0] for run in codex] == ["crew-login-codex", f"crew-{host.slug}", "crew-maintain"]
    assert all(database in option(run, "--mount") for run in codex)
    assert database not in option(default, "--mount")


def test_login_asks_for_the_context_when_there_are_several(host):
    result = host.crew("--login", answer="lyceum\n")
    assert result.returncode == 0, result.stderr
    assert "Context of the login (codex, default, lyceum)" in result.stdout
    assert option(host.run_call(), "--name") == ["crew-login-lyceum"]


def test_a_second_login_for_a_context_is_refused(host):
    host.docker.exit("container inspect", 0)
    result = host.crew("--login", "--context", "codex")
    assert result.returncode == 1
    assert "A login for codex already runs as the container crew-login-codex." in result.stderr


@pytest.mark.parametrize("extra", [["--maintain"], ["--shell"]])
def test_login_takes_neither_maintain_nor_shell(host, extra):
    result = host.crew("--login", *extra, "--context", "codex")
    assert result.returncode == 2
    assert "--login starts the login alone" in result.stderr
    assert host.docker.calls() == []


def test_login_takes_no_directory(host):
    result = host.crew("--login", host.project)
    assert result.returncode == 2
    assert "--login mounts no project" in result.stderr
