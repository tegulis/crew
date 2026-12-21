import json
import os
import subprocess
import sys
from importlib import resources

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

    def crew(self, *arguments) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, "-m", "crew", *map(str, arguments)],
            env=self.env, input="", capture_output=True, text=True,
        )

    def add_keys(self, context: str = "default") -> None:
        path = self.home.key_file(context)
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        path.write_text("" if context == "codex" else f"{KEYS.get(context, 'OPENROUTER_API_KEY')}=secret\n")
        path.chmod(0o600)

    def add_context(self, context: str) -> None:
        """A context of the user's: a copy of the shipped one under another name, with its key file."""
        path = self.home.context_config(context)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(resources.files(harness).joinpath(harness.SHIPPED, "default.jsonc").read_text())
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


def test_a_project_with_keys_starts_opencode_in_its_jail(host):
    host.add_keys()
    result = host.crew("--context", "default", host.project)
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


def test_the_tui_settings_of_a_context_reach_the_next_jail_of_another_project(host, tmp_path):
    host.add_keys()
    packaged = json.loads(resources.files(harness).joinpath("cli.json").read_text())
    assert host.crew("--context", "default", host.project).returncode == 0
    assert "OPENCODE_CONFIG_DIR=/home/crew/.config/opencode-settings" in option(host.run_call(), "--env")
    own = host.home.jail_home("default", host.slug) / ".config/opencode-settings/cli.json"
    assert json.loads((host.home.settings("default") / "cli.json").read_text()) == packaged
    assert json.loads(own.read_text()) == packaged
    own.write_text(json.dumps({**packaged, "session": {"sidebar": "hide"}}))
    blog = tmp_path / "code" / "blog"
    blog.mkdir()
    assert host.crew("--context", "default", blog).returncode == 0
    theirs = host.home.jail_home("default", slug(blog)) / ".config/opencode-settings/cli.json"
    assert json.loads(theirs.read_text())["session"] == {"sidebar": "hide"}


def test_a_project_using_the_lyceum_context_starts_with_its_own_key_file(host):
    host.add_keys("lyceum")
    result = host.crew("--context", "lyceum", host.project)
    assert result.returncode == 0, result.stderr
    run = host.run_call()
    assert option(run, "--env-file") == [str(host.home.key_file("lyceum"))]
    assert "CREW_CONTEXT=lyceum" in option(run, "--env")
    assert "crew.context=lyceum" in option(run, "--label")


def test_a_project_using_codex_starts_with_its_empty_key_file(host):
    host.add_keys("codex")
    result = host.crew("--context", "codex", host.project)
    assert result.returncode == 0, result.stderr
    run = host.run_call()
    assert option(run, "--env-file") == [str(host.home.key_file("codex"))]
    assert "CREW_CONTEXT=codex" in option(run, "--env")
    assert "crew.context=codex" in option(run, "--label")


def test_the_jail_runs_with_the_user_and_the_labels_of_the_design(host):
    host.add_keys()
    host.crew("--context", "default", host.project)
    run = host.run_call()
    assert option(run, "--user") == [f"{os.getuid()}:{os.getgid()}"]
    labels = option(run, "--label")
    assert "crew.managed=true" in labels
    assert "crew.context=default" in labels
    assert f"crew.project={host.slug}" in labels


def test_the_jail_keeps_the_index_and_the_free_models_out(host):
    host.add_keys()
    host.crew("--context", "default", host.project)
    environment = option(host.run_call(), "--env")
    assert "OPENCODE_DISABLE_FREE_MODELS=1" in environment
    assert "OPENCODE_DISABLE_PROJECT_CONFIG=1" in environment
    assert f"CREW_PROJECT={host.project}" in environment
    assert "TOKENSAVE_STATE_DIR=/home/crew/.local/state/tokensave" in environment
    assert "TOKENSAVE_USER_CONFIG_DIR=/home/crew/.config/tokensave" in environment


def test_the_directory_defaults_to_the_current_one(host):
    host.add_keys()
    result = subprocess.run([sys.executable, "-m", "crew", "--context", "default"], env=host.env, cwd=host.project, capture_output=True)
    assert result.returncode == 0
    assert option(host.run_call(), "--workdir") == [str(host.project)]


def test_a_symlink_to_the_project_is_the_same_project(host, tmp_path):
    host.add_keys()
    link = tmp_path / "link"
    link.symlink_to(host.project)
    assert host.crew("--context", "default", link).returncode == 0
    assert option(host.run_call(), "--name") == [f"crew-{host.slug}"]


def test_shell_starts_bash_in_the_same_jail(host):
    host.add_keys()
    assert host.crew("--shell", "--context", "default", host.project).returncode == 0
    run = host.run_call()
    assert run[-2:] == [f"crew:{__version__}", "bash"]
    assert option(run, "--name") == [f"crew-{host.slug}"]


def test_a_missing_image_is_built_before_the_jail_starts(host):
    host.add_keys()
    host.docker.exit("image inspect", [1, 0])
    assert host.crew("--context", "default", host.project).returncode == 0
    commands = [call[0] for call in host.docker.calls()]
    assert commands == ["container", "info", "image", "buildx", "build", "image", "run"]


def test_a_second_launch_for_a_running_jail_is_refused(host):
    host.add_context("company")
    harness.sync(host.home)
    stamp = host.home.harness / harness.STAMP
    stamp.write_text("3.0.0 stale\n")
    host.docker.exit("container inspect", 0)
    result = host.crew("--context", "company", host.project)
    assert result.returncode == 1
    assert f"already runs as the container crew-{host.slug}" in result.stderr
    assert [call[0] for call in host.docker.calls()] == ["container"]
    assert stamp.read_text() == "3.0.0 stale\n"
    assert not host.home.jail_home("company", host.slug).exists()
    assert not host.home.worktrees(host.slug).exists()


def test_explicit_context_selects_the_project_keys_and_memory(host):
    host.add_context("company")
    result = host.crew("--context", "company", host.project)
    assert result.returncode == 0, result.stderr
    assert not (host.home.root / "projects").exists()
    run = host.run_call()
    assert option(run, "--env-file") == [str(host.home.key_file("company"))]
    assert "CREW_CONTEXT=company" in option(run, "--env")
    assert f"type=bind,source={host.home.memory('company')},target=/home/crew/.crew" in option(run, "--mount")


def test_a_project_uses_the_home_of_each_selected_context(host):
    host.add_keys()
    host.add_context("company")
    assert host.crew("--context", "default", host.project).returncode == 0
    assert host.crew("--context", "company", host.project).returncode == 0
    homes = [option(call, "--mount") for call in host.docker.calls() if call[0] == "run"]
    assert f"type=bind,source={host.home.jail_home('default', host.slug)},target=/home/crew" in homes[0]
    assert f"type=bind,source={host.home.jail_home('company', host.slug)},target=/home/crew" in homes[1]


def test_an_unknown_context_is_refused(host):
    result = host.crew("--context", "company", host.project)
    assert result.returncode == 1
    assert 'no context "company"' in result.stderr


def test_a_context_name_that_is_not_a_file_name_is_refused(host):
    result = host.crew("--context", "../escape", host.project)
    assert result.returncode == 1
    assert "not a usable context name" in result.stderr


def test_maintain_mounts_no_project_and_has_read_only_config(host):
    host.add_keys()
    result = host.crew("--maintain", "--context", "default")
    assert result.returncode == 0, result.stderr
    run = host.run_call()
    assert option(run, "--name") == ["crew-maintain-default"]
    assert option(run, "--workdir") == ["/home/crew/.crew"]
    assert "CREW_AGENT=maintain" in option(run, "--env")
    assert "crew.mode=maintain" in option(run, "--label")
    mounts = option(run, "--mount")
    assert f"type=bind,source={host.home.harness},target=/home/crew/.config/opencode,readonly" in mounts
    assert f"type=bind,source={host.home.memory('default')},target=/home/crew/.crew/default" in mounts
    assert not any(f"source={host.home.memory_root}," in mount for mount in mounts)
    assert not any(str(host.project) in mount for mount in mounts)


def test_maintain_with_a_context_does_not_ask(host):
    host.add_keys()
    host.add_context("company")
    assert host.crew("--maintain", "--context", "default").returncode == 0
    run = host.run_call()
    assert "CREW_CONTEXT=default" in option(run, "--env")
    assert f"type=bind,source={host.home.jail_home('default', 'maintain')},target=/home/crew" in option(run, "--mount")


def test_a_refused_maintain_launch_leaves_the_mount_point_of_the_running_session(host):
    host.add_keys()
    host.add_context("company")
    assert host.crew("--maintain", "--context", "company").returncode == 0
    running = host.home.jail_home("company", "maintain") / ".crew" / "company"
    host.docker.exit("container inspect crew-maintain-company", 0)
    stamp = host.home.harness / harness.STAMP
    stamp.write_text("3.0.0 stale\n")
    refused = host.crew("--maintain", "--context", "company")
    assert refused.returncode == 1
    assert "A maintain session for company already runs as the container crew-maintain-company." in refused.stderr
    assert stamp.read_text() == "3.0.0 stale\n"
    result = host.crew("--maintain", "--context", "default")
    assert result.returncode == 0, result.stderr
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
    host.add_keys()
    host.docker.print("info", "")
    host.docker.exit("info", 1)
    result = host.crew("--context", "default", host.project)
    assert result.returncode == 1
    assert "does not answer `docker info`" in result.stderr
    assert [call[0] for call in host.docker.calls()] == ["container", "info"]
    assert not host.home.harness.exists()
    assert not host.home.worktrees(host.slug).exists()


def test_a_launch_after_another_version_replaces_the_harness_and_keeps_the_users_context(host):
    host.add_context("company")
    harness.sync(host.home)
    (host.home.harness / ".stamp").write_text("0.5.0 0123456789abcdef\n")
    (host.home.harness / "agents" / "judge.md").write_text("gone from the package\n")
    result = host.crew("--context", "company", host.project)
    assert result.returncode == 0, result.stderr
    assert "(from Crew 0.5.0)" in result.stderr
    assert not (host.home.harness / "agents" / "judge.md").exists()
    assert "CREW_CONTEXT=company" in option(host.run_call(), "--env")


def test_a_context_written_for_other_agents_stops_the_launch(host):
    host.add_context("company")
    host.home.context_config("company").write_text(
        '{ "providers": { "p": {} }, "agents": { "lead": { "model": "p/m" }, "dev-a": { "model": "p/n" } } }'
    )
    result = host.crew("--context", "company", host.project)
    assert result.returncode == 1
    assert 'The context "company" gives no model to 25 of the harness\'s agents' in result.stderr
    assert host.docker.calls() == []


def test_a_context_that_does_not_parse_starts_nothing(host):
    host.add_context("company")
    path = host.home.context_config("company")
    path.write_text(path.read_text().replace('"openrouter/z-ai/glm-5.3",', '"openrouter/z-ai/glm-5.3,', 1))
    for mode in ([host.project], ["--maintain"], ["--login"]):
        result = host.crew("--context", "company", *mode)
        assert result.returncode == 1
        assert f"{path} is broken" in result.stderr
    assert host.docker.calls() == []


def test_a_broken_context_of_the_package_names_the_stamp(host):
    harness.sync(host.home)
    path = host.home.harness / harness.SHIPPED / "lyceum.jsonc"
    path.write_text("{ broken")
    result = host.crew("--context", "lyceum", host.project)
    assert result.returncode == 1
    assert f"{path} is broken" in result.stderr
    assert f"delete {host.home.harness / harness.STAMP}" in result.stderr
    assert "crew --maintain" not in result.stderr
    assert host.docker.calls() == []


def test_crew_home_keeps_two_installations_apart(host, tmp_path):
    host.env["CREW_HOME"] = str(tmp_path / "other")
    result = host.crew("--login", "--context", "codex")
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
        f"type=bind,source={host.home.system('codex') / 'shipped'},target=/etc/opencode,readonly",
        f"type=bind,source={host.home.database('codex')},target=/var/lib/opencode",
    ]


def test_the_login_lands_in_the_database_of_the_contexts_jails(host):
    host.add_keys("codex")
    assert host.crew("--login", "--context", "codex").returncode == 0
    assert host.crew("--context", "codex", host.project).returncode == 0
    assert host.crew("--maintain", "--context", "codex").returncode == 0
    host.add_keys("default")
    assert host.crew("--maintain", "--context", "default").returncode == 0
    database = f"type=bind,source={host.home.database('codex')},target=/var/lib/opencode"
    *codex, default = [call for call in host.docker.calls() if call[0] == "run"]
    assert [option(run, "--name")[0] for run in codex] == ["crew-login-codex", f"crew-{host.slug}", "crew-maintain-codex"]
    assert all(database in option(run, "--mount") for run in codex)
    assert database not in option(default, "--mount")


def test_a_second_login_for_a_context_is_refused(host):
    host.docker.exit("container inspect", 0)
    result = host.crew("--login", "--context", "codex")
    assert result.returncode == 1
    assert "A login for codex already runs as the container crew-login-codex." in result.stderr
    assert not host.home.root.exists()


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


@pytest.mark.parametrize("mode", [(), ("--maintain",), ("--login",)])
def test_context_selection_never_prompts_or_uses_an_old_binding(host, mode):
    binding = host.home.root / "projects" / host.slug
    binding.parent.mkdir(parents=True)
    binding.write_text("default\n")
    result = host.crew(*mode, *(() if mode else (host.project,)))
    assert result.returncode == 1
    assert result.stdout == ""
    assert "Choose a context with --context NAME. Available: codex, default, lyceum." in result.stderr
    assert binding.read_text() == "default\n"
    assert host.docker.calls() == []
    assert not host.home.harness.exists()


@pytest.mark.parametrize("context,key", [("default", "OPENROUTER_API_KEY"), ("lyceum", "LYCEUM_API_KEY"), ("codex", None)])
def test_missing_keys_on_first_launch_do_not_sync_the_harness(host, context, key):
    result = host.crew("--context", context, host.project)
    assert result.returncode == 1
    assert str(host.home.key_file(context)) in result.stderr
    assert (f"It must define {key}." if key else "the file may stay empty") in result.stderr
    assert not host.home.root.exists()
    assert host.docker.calls() == []


@pytest.mark.parametrize(
    "contents, error",
    [("OPENROUTER_API_KEY\n", "Bare host imports are not allowed"), ("#" + "x" * 65535, "Docker's env-file limit")],
)
def test_invalid_keys_stop_before_replacing_a_harness_or_preparing_mounts(host, contents, error):
    harness.sync(host.home)
    stamp = host.home.harness / harness.STAMP
    stamp.write_text("3.0.0 stale\n")
    host.add_keys()
    host.home.key_file("default").write_text(contents)
    result = host.crew("--context", "default", host.project)
    assert result.returncode == 1
    assert error in result.stderr
    assert stamp.read_text() == "3.0.0 stale\n"
    assert not host.home.worktrees(host.slug).exists()
    assert host.docker.calls() == []


def legacy_copy(host, context="default"):
    legacy = host.home.harness / "contexts"
    legacy.mkdir(parents=True, exist_ok=True)
    (host.home.harness / harness.STAMP).write_text("2.0.18 old\n")
    (host.home.harness / ".contexts").write_text("codex\ndefault\nlyceum\n")
    path = legacy / f"{context}.jsonc"
    path.write_bytes(resources.files(harness).joinpath(harness.SHIPPED, path.name).read_bytes())
    return path


def test_unchanged_legacy_shipped_contexts_upgrade_without_a_move(host):
    for context in ("default", "lyceum", "codex"):
        legacy_copy(host, context)
    result = host.crew("--context", "codex", "--login")
    assert result.returncode == 0, result.stderr
    assert not (host.home.harness / ".contexts").exists()
    assert not (host.home.harness / "contexts").exists()
    assert not host.home.contexts.exists()


def test_legacy_maintain_with_a_writable_mount_blocks_upgrade(host):
    legacy = legacy_copy(host, "codex")
    host.docker.exit("container inspect crew-maintain", 0)
    result = host.crew("--context", "codex", "--login")
    assert result.returncode == 1
    assert "Stop the old crew-maintain container" in result.stderr
    assert legacy.exists()
    assert not host.home.database("codex").exists()


def test_moving_a_legacy_shipped_name_override_preserves_identity_and_data(host):
    old = legacy_copy(host, "default")
    # A legacy edit under a shipped name may use a different credential even if .contexts names it.
    old.write_text(old.read_text().replace("OPENROUTER_API_KEY", "COMPANY_API_KEY"))
    expected = old.read_bytes()
    host.add_keys()
    host.home.key_file("default").write_text("COMPANY_API_KEY=placeholder\n")
    data = [
        host.home.memory("default") / "preferences.md",
        host.home.database("default") / "opencode.db",
        host.home.jail_home("default", host.slug) / "existing",
    ]
    for path in data:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("retained")
    new = host.home.context_config("default")
    result = host.crew("--context", "default", host.project)
    assert result.returncode == 1
    assert str(old) in result.stderr and str(new) in result.stderr
    assert old.read_bytes() == expected
    assert not new.exists()
    assert host.docker.calls() == []
    new.parent.mkdir(parents=True)
    old.rename(new)
    result = host.crew("--context", "default", host.project)
    assert result.returncode == 0, result.stderr
    assert new.read_bytes() == expected
    assert all(path.read_text() == "retained" for path in data)
    run = host.run_call()
    assert option(run, "--env-file") == [str(host.home.key_file("default"))]
    assert f"type=bind,source={new.parent},target=/etc/crew-context,readonly" in option(run, "--mount")


def test_byte_identical_custom_legacy_override_is_not_treated_as_shipped(host):
    path = legacy_copy(host, "default")
    (host.home.harness / ".contexts").write_text("codex\nlyceum\n")
    result = host.crew("--context", "default", "--login")
    assert result.returncode == 1
    assert str(path) in result.stderr
    assert path.is_file()
    assert host.docker.calls() == []


def test_maintain_mounts_only_the_selected_override_directory(host):
    host.add_context("company")
    host.add_context("other")
    result = host.crew("--context", "company", "--maintain")
    assert result.returncode == 0, result.stderr
    mounts = option(host.run_call(), "--mount")
    selected = host.home.context_config("company").parent
    assert f"type=bind,source={selected},target=/etc/crew-context,readonly" in mounts
    assert not any(str(host.home.context_config("other").parent) in item for item in mounts)
    assert not any(f"source={host.home.contexts}," in item for item in mounts)
    assert os.readlink(host.home.system("company") / "user" / "opencode.jsonc") == "/etc/crew-context/opencode.jsonc"


@pytest.mark.parametrize("mode", [(), ("--maintain",), ("--login",)])
def test_user_config_link_to_a_host_file_stops_before_writing_state(host, mode):
    host.add_context("default")
    path = host.home.context_config("default")
    outside = host.user_home / "provider.jsonc"
    path.rename(outside)
    path.symlink_to(os.path.relpath(outside, path.parent))
    result = host.crew("--context", "default", *mode, *(() if mode else (host.project,)))
    assert result.returncode == 1
    assert str(path) in result.stderr
    assert "must be a regular file, not a symbolic link" in result.stderr
    assert host.docker.calls() == []
    assert not host.home.harness.exists()
    assert not host.home.system("default").exists()
    assert not host.home.database("default").exists()


def test_dangling_user_override_does_not_fall_back_to_shipped_config(host):
    path = host.home.context_config("codex")
    path.parent.mkdir(parents=True)
    path.symlink_to("missing.jsonc")
    result = host.crew("--context", "codex", "--login")
    assert result.returncode == 1
    assert "must be a regular file, not a symbolic link" in result.stderr
    assert host.docker.calls() == []
