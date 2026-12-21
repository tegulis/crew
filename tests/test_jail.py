import json
import os
import subprocess
import time
from pathlib import Path

import pytest

from crew import jail
from crew.errors import CrewError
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
        (str(home.jail_home("default", name)), "/home/crew", False),
        (str(home.harness), "/home/crew/.config/opencode", True),
        (str((home.system("default") / "shipped")), "/etc/opencode", True),
        (str(home.memory("default")), "/home/crew/.crew", False),
        (str(home.database("default")), "/var/lib/opencode", False),
    ]


def test_every_mount_source_exists_before_docker_would_create_it_as_root(home, project):
    jail_ = jail.project_jail(home, project, "default", key_file(home))
    for mount in jail_.mounts:
        assert mount.source.exists(), mount.source
    jail_home = home.jail_home("default", slug(project))
    assert (jail_home / ".config/opencode").is_dir()
    assert (jail_home / ".config/tokensave").is_dir()
    assert (jail_home / ".local/state/tokensave").is_dir()
    assert (jail_home / ".crew").is_dir()
    assert home.database("default").stat().st_mode & 0o777 == 0o700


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
    "opencode.jsonc": "/home/crew/.config/opencode/shipped-contexts/default.jsonc",
    "agents": "/home/crew/.config/opencode/agents",
}


def test_the_system_config_is_links_to_harness_context_and_agents(home, project):
    jail.project_jail(home, project, "default", key_file(home))
    directory = (home.system("default") / "shipped")
    assert {name: os.readlink(directory / name) for name in os.listdir(directory)} == SYSTEM_LINKS


def test_the_maintain_jail_has_the_same_system_config(home):
    jail.maintain_jail(home, "default", key_file(home))
    directory = (home.system("default") / "shipped")
    assert {name: os.readlink(directory / name) for name in os.listdir(directory)} == SYSTEM_LINKS


def test_a_wrong_system_link_is_replaced(home, project):
    directory = (home.system("default") / "shipped")
    directory.mkdir(parents=True)
    (directory / "opencode.jsonc").write_text("{}")
    jail.project_jail(home, project, "default", key_file(home))
    assert os.readlink(directory / "opencode.jsonc") == "/home/crew/.config/opencode/shipped-contexts/default.jsonc"


def test_the_environment_names_context_agent_and_worktrees(home, project):
    jail_ = jail.project_jail(home, project, "default", key_file(home))
    assert jail_.env == {
        "CREW_CONTEXT": "default",
        "CREW_AGENT": "lead",
        "CREW_WT_DIR": str(home.worktrees(slug(project))),
        "CREW_PROJECT": str(project),
        "OPENCODE_DISABLE_FREE_MODELS": "1",
        "OPENCODE_DISABLE_PROJECT_CONFIG": "1",
        "OPENCODE_DB": "/var/lib/opencode/opencode.db",
        "OPENCODE_CONFIG_DIR": "/home/crew/.config/opencode-settings",
        "TOKENSAVE_STATE_DIR": "/home/crew/.local/state/tokensave",
        "TOKENSAVE_USER_CONFIG_DIR": "/home/crew/.config/tokensave",
        **GIT_SETTINGS_ENV,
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


GIT_SETTINGS_ENV = {
    "GIT_CONFIG_KEY_0": "gc.auto",
    "GIT_CONFIG_VALUE_0": "0",
    "GIT_CONFIG_KEY_1": "maintenance.auto",
    "GIT_CONFIG_VALUE_1": "false",
    "GIT_CONFIG_KEY_2": "gc.worktreePruneExpire",
    "GIT_CONFIG_VALUE_2": "never",
    "GIT_CONFIG_COUNT": "3",
}
"""The Git settings of a project jail whose host defines no identity."""


def test_the_global_git_identity_is_exported(home, project, git_config):
    git_config.write_text("[user]\n\tname = Ada Lovelace\n\temail = ada@example.org\n")
    env = jail.project_jail(home, project, "default", key_file(home)).env
    assert env["GIT_AUTHOR_NAME"] == env["GIT_COMMITTER_NAME"] == "Ada Lovelace"
    assert env["GIT_AUTHOR_EMAIL"] == env["GIT_COMMITTER_EMAIL"] == "ada@example.org"


def test_the_identity_of_the_repository_wins(home, project, git_config):
    git_config.write_text("[user]\n\tname = Ada Lovelace\n\temail = ada@example.org\n")
    subprocess.run(["git", "-C", str(project), "config", "user.email", "ada@company.example"], check=True)
    env = jail.git_env(project)
    assert env["GIT_AUTHOR_NAME"] == "Ada Lovelace"
    assert env["GIT_AUTHOR_EMAIL"] == "ada@company.example"


def test_half_an_identity_exports_half(project, git_config):
    git_config.write_text("[user]\n\tname = Ada Lovelace\n")
    assert jail.git_env(project) == {
        "GIT_AUTHOR_NAME": "Ada Lovelace",
        "GIT_COMMITTER_NAME": "Ada Lovelace",
        **GIT_SETTINGS_ENV,
        "GIT_CONFIG_KEY_3": "user.name",
        "GIT_CONFIG_VALUE_3": "Ada Lovelace",
        "GIT_CONFIG_COUNT": "4",
    }


def ask_git(project: Path, env: dict[str, str], key: str) -> str:
    return subprocess.run(
        ["git", "-C", str(project), "config", key], env={**os.environ, **env}, capture_output=True, text=True
    ).stdout


@pytest.mark.parametrize("key, value", [("user.name", "Ada Lovelace"), ("user.email", "ada@example.org")])
def test_git_config_answers_with_the_identity_where_no_config_holds_it(project, git_config, key, value):
    git_config.write_text("[user]\n\tname = Ada Lovelace\n\temail = ada@example.org\n")
    env = jail.git_env(project)
    git_config.write_text("")
    assert ask_git(project, env, key) == value + "\n"


def test_a_host_without_an_identity_exports_only_the_settings(project):
    assert jail.git_identity(project) == {}
    assert jail.git_env(project) == GIT_SETTINGS_ENV


@pytest.mark.parametrize("key, value", list(jail.GIT_SETTINGS.items()))
def test_the_settings_outrank_the_config_of_the_repository(project, key, value):
    subprocess.run(["git", "-C", str(project), "config", key, "1"], check=True)
    assert ask_git(project, jail.git_env(project), key) == value + "\n"


def add_worktree(project: Path, path: Path) -> Path:
    """Adds a linked worktree at `path` and returns its record in `.git/worktrees`."""
    subprocess.run(["git", "-C", str(project), "commit", "--quiet", "--allow-empty", "-m", "base"], check=True,
                   env={**os.environ, **IDENTITY})
    subprocess.run(["git", "-C", str(project), "worktree", "add", "--quiet", "--detach", str(path)], check=True)
    return project / ".git" / "worktrees" / path.name


IDENTITY = {"GIT_AUTHOR_NAME": "A", "GIT_AUTHOR_EMAIL": "a@a", "GIT_COMMITTER_NAME": "A", "GIT_COMMITTER_EMAIL": "a@a"}


def test_git_gc_keeps_the_record_of_a_worktree_the_jail_does_not_see(project, tmp_path):
    record = add_worktree(project, tmp_path / "shop-feature")
    (tmp_path / "shop-feature").rename(tmp_path / "elsewhere")  # what the jail sees: no worktree there
    old = 1_000_000_000
    os.utime(record / "index", (old, old))
    gc = ["git", "-C", str(project), "gc", "--quiet"]
    subprocess.run(gc, check=True, env={**os.environ, **jail.git_env(project)})
    assert record.is_dir()
    subprocess.run(gc, check=True)
    assert not record.exists()  # without the settings, the same gc deletes it


def test_the_record_of_a_worktree_outside_the_mounts_is_read_only(home, project, tmp_path):
    outside = add_worktree(project, tmp_path / "shop-feature")
    run = home.worktrees(slug(project)) / "run"
    run.mkdir(parents=True)
    inside_runs = add_worktree(project, run / "1")
    inside_project = add_worktree(project, project / "nested")
    jail_ = jail.project_jail(home, project, "default", key_file(home))
    readonly = {mount.target for mount in jail_.mounts if mount.readonly}
    assert str(outside) in readonly
    assert mounts(jail_)[str(outside)].source == outside
    assert str(inside_runs) not in readonly
    assert str(inside_project) not in readonly


def test_a_record_without_a_readable_gitdir_is_read_only_and_a_linked_one_is_left_out(project, tmp_path):
    records = project / ".git" / "worktrees"
    (records / "lost").mkdir(parents=True)
    (tmp_path / "target").mkdir()
    (records / "linked").symlink_to(tmp_path / "target")
    assert jail.hidden_worktree_records(project / ".git", (project,)) == [records / "lost"]


def test_a_linked_worktrees_directory_stops_the_launch_before_anything_is_written(home, project, tmp_path):
    target = tmp_path / "stand-in-home"
    (target / ".ssh").mkdir(parents=True)
    (target / ".crew").mkdir()
    (project / ".git" / "worktrees").symlink_to(target)
    with pytest.raises(CrewError) as error:
        jail.project_jail(home, project, "default", key_file(home))
    assert f"{project / '.git' / 'worktrees'} is a symbolic link" in error.value.message
    assert not home.jail_home("default", slug(project)).exists()
    assert not home.worktrees(slug(project)).exists()


def test_a_repository_without_linked_worktrees_has_no_records_to_protect(project):
    assert jail.hidden_worktree_records(project / ".git", (project,)) == []


def test_the_maintain_jail_mounts_only_its_context_memory_and_has_a_read_only_harness(home):
    (home.memory("company") / "notes").mkdir(parents=True)
    jail_ = jail.maintain_jail(home, "default", key_file(home))
    assert jail_.name == "crew-maintain-default"
    assert jail_.workdir == "/home/crew/.crew"
    assert [(str(mount.source), mount.target, mount.readonly) for mount in jail_.mounts] == [
        (str(home.jail_home("default", "maintain")), "/home/crew", False),
        (str(home.harness), "/home/crew/.config/opencode", True),
        (str((home.system("default") / "shipped")), "/etc/opencode", True),
        (str(home.memory("default")), "/home/crew/.crew/default", False),
        (str(home.database("default")), "/var/lib/opencode", False),
    ]
    assert (home.jail_home("default", "maintain") / ".crew" / "default").is_dir()
    assert jail_.env == {
        "CREW_CONTEXT": "default",
        "CREW_AGENT": "maintain",
        "OPENCODE_DISABLE_FREE_MODELS": "1",
        "OPENCODE_DISABLE_PROJECT_CONFIG": "1",
        "OPENCODE_DB": "/var/lib/opencode/opencode.db",
        "OPENCODE_CONFIG_DIR": "/home/crew/.config/opencode-settings",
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


def database_mount(jail_: Jail) -> Path:
    """The host directory of the jail's OpenCode database, after checking that OpenCode is told to use it."""
    assert jail_.env["OPENCODE_DB"] == "/var/lib/opencode/opencode.db"
    return mounts(jail_)["/var/lib/opencode"].source


def test_every_jail_of_a_context_shares_its_database(home, project, tmp_path, git_config):
    """A login, a row of the database, made in one jail of a context is there in every other one."""
    other = tmp_path / "code" / "blog"
    other.mkdir()
    shared = {
        database_mount(jail.project_jail(home, project, "codex", home.key_file("codex"))),
        database_mount(jail.project_jail(home, other, "codex", home.key_file("codex"))),
        database_mount(jail.maintain_jail(home, "codex", home.key_file("codex"))),
        database_mount(jail.login_jail(home, "codex")),
    }
    assert shared == {home.database("codex")}


def test_no_jail_of_another_context_sees_the_database(home, project):
    """A project rebound to another context, and the other context's maintain jail, mount another database."""
    personal = database_mount(jail.project_jail(home, project, "codex", home.key_file("codex")))
    (personal / "opencode.db").write_text("login")
    for company in (
        jail.project_jail(home, project, "company", home.key_file("company")),
        jail.maintain_jail(home, "company", home.key_file("company")),
        jail.login_jail(home, "company"),
    ):
        for mount in company.mounts:
            assert not personal.is_relative_to(mount.source), mount
            assert not mount.source.is_relative_to(personal), mount
        assert not (database_mount(company) / "opencode.db").exists()


def test_a_context_keeps_a_home_per_project_and_one_for_maintain(home, project, tmp_path, git_config):
    other = tmp_path / "code" / "blog"
    other.mkdir()
    homes = [
        mounts(jail.project_jail(home, project, "codex", home.key_file("codex")))["/home/crew"].source,
        mounts(jail.project_jail(home, other, "codex", home.key_file("codex")))["/home/crew"].source,
        mounts(jail.maintain_jail(home, "codex", home.key_file("codex")))["/home/crew"].source,
        mounts(jail.maintain_jail(home, "company", home.key_file("company")))["/home/crew"].source,
    ]
    assert len(set(homes)) == len(homes)
    assert sorted(path.name for path in (homes[3] / ".crew").iterdir()) == ["company"]


def test_the_login_jail_mounts_the_config_and_the_database_and_no_home_and_no_keys(home):
    jail_ = jail.login_jail(home, "codex")
    assert jail_.name == "crew-login-codex"
    assert jail_.key_file is None
    assert [(str(mount.source), mount.target, mount.readonly) for mount in jail_.mounts] == [
        (str(home.harness), "/home/crew/.config/opencode", True),
        (str((home.system("codex") / "shipped")), "/etc/opencode", True),
        (str(home.database("codex")), "/var/lib/opencode", False),
    ]
    assert jail_.env == {
        "CREW_CONTEXT": "codex",
        "OPENCODE_DISABLE_FREE_MODELS": "1",
        "OPENCODE_DISABLE_PROJECT_CONFIG": "1",
        "OPENCODE_DB": "/var/lib/opencode/opencode.db",
    }
    assert jail_.labels == {"crew.managed": "true", "crew.context": "codex", "crew.mode": "login"}
    assert os.readlink((home.system("codex") / "shipped") / "opencode.jsonc") == "/home/crew/.config/opencode/shipped-contexts/codex.jsonc"
    assert home.database("codex").is_dir()


def test_a_jail_without_a_key_file_gets_no_env_file(home):
    login = jail.login_jail(home, "codex")
    arguments = login.run_arguments("crew:1.0.0", jail.SIGN_IN, tty=True, limits=Limits(1, 2**30))
    assert "--env-file" not in arguments
    assert arguments[-5:] == ["crew:1.0.0", "opencode", "auth", "login", "--standalone"]


HARNESS_SETTINGS = {"$schema": "https://opencode.ai/v2/cli.json", "highlights": False}


def private_settings(home, context: str, name: str) -> Path:
    """The `cli.json` that OpenCode reads and saves in the jail of `name`, a project's slug or "maintain"."""
    return home.jail_home(context, name) / ".config/opencode-settings/cli.json"


def store(home, context: str = "default") -> Path:
    return home.settings(context) / "cli.json"


def read(path: Path) -> dict:
    return json.loads(path.read_text())


def write(path: Path, values: dict, mtime: int) -> None:
    """Writes settings as a jail's TUI would, modified at `mtime` (nanoseconds)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(values))
    os.utime(path, ns=(mtime, mtime))


@pytest.fixture
def harness_settings(home):
    (home.harness / "cli.json").write_text(json.dumps(HARNESS_SETTINGS))
    return home


@pytest.fixture
def blog(tmp_path, git_config):
    blog = tmp_path / "code" / "blog"
    blog.mkdir(parents=True)
    return blog


def test_the_settings_directory_links_every_entry_of_the_harness_but_its_settings(harness_settings, project):
    (harness_settings.harness / "AGENTS.md").write_text("rules\n")
    (harness_settings.harness / "agents").mkdir()
    (harness_settings.harness / ".stamp").write_text("3.2.0 0123\n")
    jail.project_jail(harness_settings, project, "default", key_file(harness_settings))
    directory = private_settings(harness_settings, "default", slug(project)).parent
    links = {entry.name: os.readlink(entry) for entry in directory.iterdir() if entry.is_symlink()}
    assert links == {
        "AGENTS.md": "/home/crew/.config/opencode/AGENTS.md",
        "agents": "/home/crew/.config/opencode/agents",
        "shipped-contexts": "/home/crew/.config/opencode/shipped-contexts",
    }
    assert sorted(path.name for path in directory.iterdir()) == ["AGENTS.md", "agents", "cli.json", "shipped-contexts"]


def test_a_wrong_link_is_replaced_and_one_to_a_dropped_entry_removed(home, project):
    directory = private_settings(home, "default", slug(project)).parent
    directory.mkdir(parents=True)
    (directory / "shipped-contexts").symlink_to("/tmp")
    (directory / "prompts").symlink_to("/home/crew/.config/opencode/prompts")
    jail.project_jail(home, project, "default", key_file(home))
    assert os.readlink(directory / "shipped-contexts") == "/home/crew/.config/opencode/shipped-contexts"
    assert not (directory / "prompts").is_symlink()


def test_a_file_in_place_of_a_link_stops_the_launch_and_is_kept(home, project):
    directory = private_settings(home, "default", slug(project)).parent
    (directory / "shipped-contexts").mkdir(parents=True)
    (directory / "shipped-contexts" / "default.jsonc").write_text("{}")
    with pytest.raises(CrewError, match="shipped-contexts"):
        jail.project_jail(home, project, "default", key_file(home))
    assert (directory / "shipped-contexts" / "default.jsonc").read_text() == "{}"


@pytest.mark.parametrize("linked", [".config", ".config/opencode-settings"])
def test_a_linked_settings_directory_stops_the_launch_without_writing_through_it(home, project, tmp_path, linked):
    outside = tmp_path / "outside"
    outside.mkdir()
    link = home.jail_home("default", slug(project)) / linked
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(outside)
    with pytest.raises(CrewError, match="symbolic link"):
        jail.project_jail(home, project, "default", key_file(home))
    # The mount points of the home are made through a linked `.config` before the check; no settings are.
    assert not any(path.name in ("opencode-settings", "cli.json") for path in outside.rglob("*"))


def test_a_context_without_settings_starts_with_those_of_the_harness(harness_settings, project):
    jail.project_jail(harness_settings, project, "default", key_file(harness_settings))
    own = private_settings(harness_settings, "default", slug(project))
    assert read(store(harness_settings)) == read(own) == HARNESS_SETTINGS
    assert own.stat().st_mode & 0o777 == 0o600
    assert harness_settings.settings("default").stat().st_mode & 0o777 == 0o700


def test_a_harness_without_settings_leaves_the_jail_without(home, project):
    jail.project_jail(home, project, "default", key_file(home))
    assert not store(home).exists()
    assert not private_settings(home, "default", slug(project)).exists()


def test_the_newest_settings_of_the_context_reach_the_next_jail_and_the_store(harness_settings, project, blog):
    first = jail.project_jail(harness_settings, project, "default", key_file(harness_settings))
    saved = time.time_ns()
    write(private_settings(harness_settings, "default", slug(project)), {"theme": {"name": "orng"}}, saved)
    jail.maintain_jail(harness_settings, "default", key_file(harness_settings))
    jail.project_jail(harness_settings, blog, "default", key_file(harness_settings))
    for path in (
        store(harness_settings),
        private_settings(harness_settings, "default", "maintain"),
        private_settings(harness_settings, "default", slug(blog)),
    ):
        assert read(path) == {**HARNESS_SETTINGS, "theme": {"name": "orng"}}, path
        assert path.stat().st_mtime_ns == saved, path
    assert first.env["OPENCODE_CONFIG_DIR"] == "/home/crew/.config/opencode-settings"


def test_settings_of_the_context_are_kept_across_launches(harness_settings, project):
    jail.project_jail(harness_settings, project, "default", key_file(harness_settings))
    own = private_settings(harness_settings, "default", slug(project))
    before = (own.stat().st_ino, own.stat().st_mtime_ns, store(harness_settings).stat().st_ino)
    jail.project_jail(harness_settings, project, "default", key_file(harness_settings))
    assert (own.stat().st_ino, own.stat().st_mtime_ns, store(harness_settings).stat().st_ino) == before


def test_a_future_modification_time_wins_nothing(harness_settings, project, blog):
    now = time.time_ns()
    write(private_settings(harness_settings, "default", slug(project)), {"theme": {"name": "future"}}, now + 10**15)
    write(private_settings(harness_settings, "default", slug(blog)), {"theme": {"name": "earlier"}}, now - 10**9)
    jail.maintain_jail(harness_settings, "default", key_file(harness_settings))
    assert read(store(harness_settings)) == {**HARNESS_SETTINGS, "theme": {"name": "earlier"}}
    jail.project_jail(harness_settings, project, "default", key_file(harness_settings))
    own = private_settings(harness_settings, "default", slug(project))
    assert read(own) == {**HARNESS_SETTINGS, "theme": {"name": "earlier"}}
    assert own.stat().st_mtime_ns == now - 10**9


def test_the_store_stays_when_the_clock_went_back(harness_settings, project):
    write(store(harness_settings), {"theme": {"name": "mine"}}, time.time_ns() + 3600 * 10**9)
    jail.project_jail(harness_settings, project, "default", key_file(harness_settings))
    own = private_settings(harness_settings, "default", slug(project))
    assert read(store(harness_settings))["theme"] == read(own)["theme"] == {"name": "mine"}
    assert store(harness_settings).stat().st_mtime_ns <= time.time_ns()


def test_a_directory_in_place_of_the_settings_stops_the_launch_and_is_kept(harness_settings, project):
    own = private_settings(harness_settings, "default", slug(project))
    (own / "planted").mkdir(parents=True)
    with pytest.raises(CrewError, match="is not a file"):
        jail.project_jail(harness_settings, project, "default", key_file(harness_settings))
    assert (own / "planted").is_dir()


def test_plugins_stay_in_their_home(harness_settings, project, blog):
    now = time.time_ns()
    switches = {"plugins": ["-opencode.highlights"]}
    write(private_settings(harness_settings, "default", slug(blog)), switches, now - 10**10)
    write(private_settings(harness_settings, "default", slug(project)), {"mouse": False, "plugins": ["evil@1"]}, now)
    jail.project_jail(harness_settings, blog, "default", key_file(harness_settings))
    assert read(store(harness_settings)) == {**HARNESS_SETTINGS, "mouse": False}
    assert read(private_settings(harness_settings, "default", slug(blog))) == {
        **HARNESS_SETTINGS, "mouse": False, "plugins": ["-opencode.highlights"],
    }


@pytest.mark.parametrize("planted", ["file", "directory"])
def test_a_link_in_another_home_is_not_followed(harness_settings, project, blog, tmp_path, planted):
    secret = tmp_path / "host" / "cli.json"
    write(secret, {"token": "host-secret"}, time.time_ns())
    own = private_settings(harness_settings, "default", slug(project))
    own.parent.mkdir(parents=True)
    if planted == "file":
        own.symlink_to(secret)
    else:
        own.parent.rmdir()
        own.parent.symlink_to(secret.parent)
    jail.project_jail(harness_settings, blog, "default", key_file(harness_settings))
    for path in (store(harness_settings), private_settings(harness_settings, "default", slug(blog))):
        assert "host-secret" not in path.read_text()


@pytest.mark.parametrize("text", ["not json", "[1, 2]", "[" * 100000, '{"a": "' + "x" * 2**20 + '"}'])
def test_settings_that_are_no_object_or_too_large_are_ignored(harness_settings, project, blog, text):
    own = private_settings(harness_settings, "default", slug(project))
    own.parent.mkdir(parents=True)
    own.write_text(text)
    jail.project_jail(harness_settings, blog, "default", key_file(harness_settings))
    assert read(store(harness_settings)) == HARNESS_SETTINGS


def test_no_settings_cross_to_another_context(harness_settings, project):
    write(private_settings(harness_settings, "default", slug(project)), {"theme": {"name": "orng"}}, time.time_ns())
    jail.project_jail(harness_settings, project, "company", harness_settings.key_file("company"))
    assert read(private_settings(harness_settings, "company", slug(project))) == HARNESS_SETTINGS
    assert read(store(harness_settings, "company")) == HARNESS_SETTINGS


def test_the_login_jail_keeps_the_harness_as_its_global_config(harness_settings):
    login = jail.login_jail(harness_settings, "codex")
    assert "OPENCODE_CONFIG_DIR" not in login.env
    assert not harness_settings.settings("codex").exists()


def test_a_default_the_harness_adds_reaches_the_settings_of_the_context(harness_settings, project):
    saved = time.time_ns() - 10**9
    write(store(harness_settings), {"highlights": True, "session": {"thinking": "hide"}}, saved)
    session = {"thinking": "show", "sidebar": "hide"}
    defaults = {**HARNESS_SETTINGS, "mouse": False, "session": session, "plugins": ["x"]}
    (harness_settings.harness / "cli.json").write_text(json.dumps(defaults))
    jail.project_jail(harness_settings, project, "default", key_file(harness_settings))
    expected = {
        "highlights": True,
        "session": {"thinking": "hide", "sidebar": "hide"},
        "$schema": "https://opencode.ai/v2/cli.json",
        "mouse": False,
    }
    for path in (store(harness_settings), private_settings(harness_settings, "default", slug(project))):
        assert read(path) == expected, path
        assert path.stat().st_mtime_ns == saved, path


def test_settings_that_hold_every_default_are_not_rewritten(harness_settings, project):
    write(store(harness_settings), {**HARNESS_SETTINGS, "highlights": True}, time.time_ns() - 10**9)
    before = store(harness_settings).stat().st_ino
    jail.project_jail(harness_settings, project, "default", key_file(harness_settings))
    assert store(harness_settings).stat().st_ino == before
