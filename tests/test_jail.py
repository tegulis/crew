import os
import subprocess
from pathlib import Path

import pytest

from crew import jail
from crew.jail import Jail, Limits, Mount
from crew.state import slug


@pytest.fixture
def git_config(tmp_path, monkeypatch):
    """A host whose only Git configuration is this file."""
    config = tmp_path / "gitconfig"
    config.write_text("")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    return config


@pytest.fixture
def project(tmp_path, git_config):
    project = tmp_path / "code" / "shop"
    project.mkdir(parents=True)
    subprocess.run(["git", "init", "--quiet", str(project)], check=True)
    return project


def key_file(home) -> Path:
    return home.key_file("default")


def mounts(jail_: Jail) -> dict[str, Mount]:
    return {mount.target: mount for mount in jail_.mounts}


def test_a_mount_argument_names_source_target_and_readonly():
    assert Mount(Path("/a"), "/b").argument() == "type=bind,source=/a,target=/b"
    assert Mount(Path("/a"), "/b", readonly=True).argument() == "type=bind,source=/a,target=/b,readonly"


def test_a_path_with_a_comma_is_quoted_for_docker():
    assert Mount(Path('/a,b "c"'), "/d").argument() == 'type=bind,"source=/a,b ""c""",target=/d'


def test_a_project_jail_mounts_what_the_spec_lists(home, project):
    name = slug(project)
    jail_ = jail.project_jail(home, project, "default", key_file(home))
    assert jail_.name == f"crew-{name}"
    assert jail_.workdir == str(project)
    assert [(str(mount.source), mount.target, mount.readonly) for mount in jail_.mounts] == [
        (str(project), str(project), False),
        (str(project / ".git/config"), str(project / ".git/config"), True),
        (str(project / ".git/hooks"), str(project / ".git/hooks"), True),
        (str(home.worktrees(name)), str(home.worktrees(name)), False),
        (str(home.jail_home(name)), "/home/crew", False),
        (str(home.harness), "/home/crew/.config/opencode", True),
        (str(home.system("default")), "/etc/opencode", True),
        (str(home.memory("default")), "/home/crew/.crew", False),
    ]


def test_every_mount_source_exists_before_docker_would_create_it_as_root(home, project):
    jail_ = jail.project_jail(home, project, "default", key_file(home))
    for mount in jail_.mounts:
        assert mount.source.exists(), mount.source
    jail_home = home.jail_home(slug(project))
    assert (jail_home / ".config/opencode").is_dir()
    assert (jail_home / ".config/tokensave").is_dir()
    assert (jail_home / ".local/state/tokensave").is_dir()
    assert (jail_home / ".crew").is_dir()


def test_a_directory_without_git_gets_no_git_mounts(home, tmp_path, git_config):
    plain = tmp_path / "plain"
    plain.mkdir()
    targets = mounts(jail.project_jail(home, plain, "default", key_file(home)))
    assert not any(".git" in target for target in targets)


def test_the_memory_of_the_context_is_ready(home, project):
    jail.project_jail(home, project, "default", key_file(home))
    memory = home.memory("default")
    assert (memory / "preferences.md").is_file()
    assert (memory / "runs.jsonl").is_file()
    assert (memory / "notes").is_dir()


def test_memory_that_exists_is_kept(home, project):
    memory = home.memory("default")
    memory.mkdir(parents=True)
    (memory / "preferences.md").write_text("Branches are named feat/<task>.\n")
    jail.project_jail(home, project, "default", key_file(home))
    assert (memory / "preferences.md").read_text() == "Branches are named feat/<task>.\n"


SYSTEM_LINKS = {
    "opencode.json": "/home/crew/.config/opencode/opencode.jsonc",
    "opencode.jsonc": "/home/crew/.config/opencode/contexts/default.jsonc",
    "agents": "/home/crew/.config/opencode/agents",
}


def test_the_system_config_is_links_to_harness_context_and_agents(home, project):
    jail.project_jail(home, project, "default", key_file(home))
    directory = home.system("default")
    assert {name: os.readlink(directory / name) for name in os.listdir(directory)} == SYSTEM_LINKS


def test_the_maintain_jail_has_the_same_system_config(home):
    jail.maintain_jail(home, "default", key_file(home))
    directory = home.system("default")
    assert {name: os.readlink(directory / name) for name in os.listdir(directory)} == SYSTEM_LINKS


def test_a_wrong_system_link_is_replaced(home, project):
    directory = home.system("default")
    directory.mkdir(parents=True)
    (directory / "opencode.jsonc").write_text("{}")
    jail.project_jail(home, project, "default", key_file(home))
    assert os.readlink(directory / "opencode.jsonc") == "/home/crew/.config/opencode/contexts/default.jsonc"


def test_the_environment_names_context_agent_and_worktrees(home, project):
    jail_ = jail.project_jail(home, project, "default", key_file(home))
    assert jail_.env == {
        "CREW_CONTEXT": "default",
        "CREW_AGENT": "lead",
        "CREW_WT_DIR": str(home.worktrees(slug(project))),
        "CREW_PROJECT": str(project),
        "OPENCODE_DISABLE_FREE_MODELS": "1",
        "OPENCODE_DISABLE_PROJECT_CONFIG": "1",
        "TOKENSAVE_STATE_DIR": "/home/crew/.local/state/tokensave",
        "TOKENSAVE_USER_CONFIG_DIR": "/home/crew/.config/tokensave",
    }


def test_the_jail_carries_the_labels_of_its_project(home, project):
    jail_ = jail.project_jail(home, project, "default", key_file(home))
    assert jail_.labels == {
        "crew.managed": "true",
        "crew.context": "default",
        "crew.project": slug(project),
    }


def test_a_maintain_jail_carries_the_label_of_its_mode(home):
    jail_ = jail.maintain_jail(home, "default", key_file(home))
    assert jail_.labels == {"crew.managed": "true", "crew.context": "default", "crew.mode": "maintain"}


def test_the_global_git_identity_is_exported(home, project, git_config):
    git_config.write_text("[user]\n\tname = Ada Lovelace\n\temail = ada@example.org\n")
    env = jail.project_jail(home, project, "default", key_file(home)).env
    assert env["GIT_AUTHOR_NAME"] == env["GIT_COMMITTER_NAME"] == "Ada Lovelace"
    assert env["GIT_AUTHOR_EMAIL"] == env["GIT_COMMITTER_EMAIL"] == "ada@example.org"


def test_the_identity_of_the_repository_wins(home, project, git_config):
    git_config.write_text("[user]\n\tname = Ada Lovelace\n\temail = ada@example.org\n")
    subprocess.run(["git", "-C", str(project), "config", "user.email", "ada@company.example"], check=True)
    env = jail.git_identity(project)
    assert env["GIT_AUTHOR_NAME"] == "Ada Lovelace"
    assert env["GIT_AUTHOR_EMAIL"] == "ada@company.example"


def test_half_an_identity_exports_half(project, git_config):
    git_config.write_text("[user]\n\tname = Ada Lovelace\n")
    assert jail.git_identity(project) == {
        "GIT_AUTHOR_NAME": "Ada Lovelace",
        "GIT_COMMITTER_NAME": "Ada Lovelace",
        "GIT_CONFIG_COUNT": "1",
        "GIT_CONFIG_KEY_0": "user.name",
        "GIT_CONFIG_VALUE_0": "Ada Lovelace",
    }


@pytest.mark.parametrize("key, value", [("user.name", "Ada Lovelace"), ("user.email", "ada@example.org")])
def test_git_config_answers_with_the_identity_where_no_config_holds_it(project, git_config, tmp_path, key, value):
    git_config.write_text("[user]\n\tname = Ada Lovelace\n\temail = ada@example.org\n")
    identity = jail.git_identity(project)
    git_config.write_text("")
    asked = subprocess.run(
        ["git", "-C", str(project), "config", key], env={**os.environ, **identity}, capture_output=True, text=True
    )
    assert asked.stdout == value + "\n"


def test_a_host_without_an_identity_exports_none(project):
    assert jail.git_identity(project) == {}


def test_the_maintain_jail_mounts_harness_and_all_memory_writable_and_no_project(home):
    (home.memory("company") / "notes").mkdir(parents=True)
    jail_ = jail.maintain_jail(home, "default", key_file(home))
    assert jail_.name == "crew-maintain"
    assert jail_.workdir == "/home/crew/.crew"
    assert [(str(mount.source), mount.target, mount.readonly) for mount in jail_.mounts] == [
        (str(home.jail_home("maintain")), "/home/crew", False),
        (str(home.harness), "/home/crew/.config/opencode", False),
        (str(home.system("default")), "/etc/opencode", True),
        (str(home.memory_root), "/home/crew/.crew", False),
    ]
    assert jail_.env == {
        "CREW_CONTEXT": "default",
        "CREW_AGENT": "maintain",
        "OPENCODE_DISABLE_FREE_MODELS": "1",
        "OPENCODE_DISABLE_PROJECT_CONFIG": "1",
        "TOKENSAVE_STATE_DIR": "/home/crew/.local/state/tokensave",
        "TOKENSAVE_USER_CONFIG_DIR": "/home/crew/.config/tokensave",
    }


def test_run_arguments_put_keys_in_an_env_file_and_the_command_last(home, project):
    jail_ = Jail(
        "crew-x",
        "/work",
        Path("/keys/default.env"),
        [Mount(Path("/a"), "/b", readonly=True)],
        {"K": "v"},
        {"crew.managed": "true"},
    )
    limits = Limits(cpus=6, memory=32 * 2**30)
    assert jail_.run_arguments("crew:1.0.0", ["opencode", "--standalone"], tty=True, limits=limits) == [
        "run", "--rm", "--init", "--interactive", "--tty",
        "--name", "crew-x",
        "--user", f"{os.getuid()}:{os.getgid()}",
        "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges:true",
        "--cpus", "6",
        "--memory", str(32 * 2**30),
        "--memory-reservation", str(16 * 2**30),
        "--pids-limit", "1024",
        "--label", "crew.managed=true",
        "--workdir", "/work",
        "--env-file", "/keys/default.env",
        "--env", "K=v",
        "--env", "TERM",
        "--env", "COLORTERM",
        "--mount", "type=bind,source=/a,target=/b,readonly",
        "crew:1.0.0", "opencode", "--standalone",
    ]


def test_without_a_terminal_docker_gets_no_tty(home):
    jail_ = Jail("crew-x", "/work", Path("/keys/default.env"), [])
    assert "--tty" not in jail_.run_arguments("crew:1.0.0", ["bash"], tty=False, limits=Limits(1, 2**30))


def test_a_jail_gets_three_eighths_of_the_cpus_and_half_of_the_memory():
    assert Limits.of(16, 64 * 2**30) == Limits(cpus=6, memory=32 * 2**30, processes=1024)


def test_a_small_docker_host_still_gives_one_cpu():
    assert Limits.of(2, 4 * 2**30).cpus == 1
