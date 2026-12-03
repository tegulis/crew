import os
import subprocess
from pathlib import Path

import pytest

from crew import project
from crew.errors import CrewError
from crew.state import Home


@pytest.fixture
def user_home(tmp_path, monkeypatch) -> Path:
    directory = tmp_path / "users" / "ada"
    (directory / ".crew" / "keys").mkdir(parents=True)
    (directory / "code").mkdir()
    monkeypatch.setenv("HOME", str(directory))
    return directory


@pytest.fixture
def home(user_home) -> Home:
    return Home(user_home / ".crew")


def refusal(home: Home, directory: Path) -> str:
    with pytest.raises(CrewError) as error:
        project.require_mountable(home, directory)
    return error.value.message


def test_a_directory_of_its_own_can_be_a_project(home, user_home, tmp_path):
    project.require_mountable(home, user_home / "code")
    project.require_mountable(home, tmp_path / "elsewhere")
    project.require_mountable(home, user_home / ".crew-notes")


def test_the_root_of_the_file_system_is_no_project(home):
    assert "is the root of the file system" in refusal(home, Path("/"))


def test_the_home_directory_and_what_holds_it_are_no_project(home, user_home):
    assert "is or holds the home directory" in refusal(home, user_home)
    assert "is or holds the home directory" in refusal(home, user_home.parent)


def test_a_home_directory_reached_by_a_link_is_no_project(home, user_home, tmp_path, monkeypatch):
    link = tmp_path / "link"
    link.symlink_to(user_home)
    monkeypatch.setenv("HOME", str(link))
    assert "is or holds the home directory" in refusal(home, user_home)


def test_crews_state_and_what_lies_in_it_are_no_project(home):
    assert "is or holds Crew's state" in refusal(home, home.root)
    assert "is inside Crew's state" in refusal(home, home.root / "keys")


def test_a_directory_that_holds_another_crew_home_is_no_project(user_home, tmp_path):
    other = Home(tmp_path / "srv" / "crew")
    assert "is or holds Crew's state" in refusal(other, tmp_path / "srv")
    assert "is inside Crew's state" in refusal(other, other.root / "wt" / "shop")


def test_a_crew_home_reached_by_a_link_is_protected(user_home, tmp_path):
    (tmp_path / "state").mkdir()
    link = tmp_path / "link"
    link.symlink_to(tmp_path / "state")
    assert "is or holds Crew's state" in refusal(Home(link), tmp_path / "state")


def git(*arguments) -> None:
    identity = ["-c", "user.name=Ada", "-c", "user.email=ada@example.org", "-c", "protocol.file.allow=always"]
    subprocess.run(["git", *identity, *map(str, arguments)], check=True, capture_output=True)


@pytest.fixture
def repository(tmp_path, monkeypatch) -> Path:
    """A repository with a commit and a subdirectory, on a host without a Git configuration."""
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    directory = tmp_path / "code" / "shop"
    (directory / "service").mkdir(parents=True)
    git("init", "--quiet", directory)
    git("-C", directory, "commit", "--quiet", "--allow-empty", "-m", "Start")
    return directory


def refused(home: Home, directory: Path) -> str:
    with pytest.raises(CrewError) as error:
        project.require_whole_repository(home, directory)
    return error.value.message


def test_the_top_of_a_checkout_passes(home, repository):
    project.require_whole_repository(home, repository)


def test_a_directory_in_no_repository_passes(home, tmp_path, repository):
    plain = tmp_path / "plain"
    plain.mkdir()
    project.require_whole_repository(home, plain)


def test_a_bare_repository_and_what_lies_in_it_are_refused(home, tmp_path, repository):
    bare = tmp_path / "shop.git"
    git("clone", "--quiet", "--bare", repository, bare)
    for directory in (bare, bare / "refs"):
        assert "is a bare repository or lies in one" in refused(home, directory)


def test_a_linked_worktree_of_a_bare_repository_is_refused_without_another_directory(home, tmp_path, repository):
    git("clone", "--quiet", "--bare", repository, tmp_path / "shop.git")
    git("-C", tmp_path / "shop.git", "worktree", "add", "--quiet", tmp_path / "linked", "-b", "work")
    message = refused(home, tmp_path / "linked")
    assert "is in a linked worktree" in message
    assert "Start crew in" not in message


def test_a_git_file_that_points_inside_the_project_is_refused(home, tmp_path, repository):
    holder = tmp_path / "holder"
    git("clone", "--quiet", "--bare", repository, holder / ".bare")
    (holder / ".git").write_text("gitdir: .bare\n")
    assert "elsewhere than in `.git`" in refused(home, holder)
    separate = tmp_path / "separate"
    (separate / "service").mkdir(parents=True)
    git("init", "--quiet", f"--separate-git-dir={separate / '.repository'}", separate)
    for directory in (separate, separate / "service"):
        message = refused(home, directory)
        assert "elsewhere than in `.git`" in message
        assert "Start crew in" not in message


def test_a_link_as_git_directory_is_refused(home, repository):
    (repository / ".git").rename(repository / ".repository")
    (repository / ".git").symlink_to(".repository")
    assert "elsewhere than in `.git`" in refused(home, repository)


def test_a_subdirectory_is_refused_with_the_top(home, repository):
    message = refused(home, repository / "service")
    assert "is a subdirectory of a repository" in message
    assert message.endswith(f"Start crew in {repository}")


def test_a_directory_inside_the_git_directory_is_refused(home, repository):
    for directory in (repository / ".git", repository / ".git" / "hooks"):
        assert refused(home, directory).endswith(f"Start crew in {repository}")


def test_a_linked_worktree_and_its_subdirectory_are_refused_with_the_main_checkout(home, tmp_path, repository):
    linked = tmp_path / "linked"
    git("-C", repository, "worktree", "add", "--quiet", linked)
    (linked / "service").mkdir()
    for directory in (linked, linked / "service"):
        message = refused(home, directory)
        assert "is in a linked worktree" in message
        assert message.endswith(f"Start crew in {repository}")


def test_a_worktree_inside_the_main_checkout_is_refused_too(home, repository):
    git("-C", repository, "worktree", "add", "--quiet", repository / "inner")
    assert "is in a linked worktree" in refused(home, repository / "inner")


def test_a_submodule_is_refused_with_the_project_above_it(home, tmp_path, repository):
    library = tmp_path / "library"
    git("init", "--quiet", library)
    git("-C", library, "commit", "--quiet", "--allow-empty", "-m", "Start")
    git("-C", repository, "submodule", "--quiet", "add", library, "library")
    message = refused(home, repository / "library")
    assert "is in a submodule" in message
    assert message.endswith(f"Start crew in {repository}")


def test_a_git_directory_outside_the_project_is_refused(home, tmp_path, repository):
    separate = tmp_path / "separate"
    git("init", "--quiet", f"--separate-git-dir={tmp_path / 'elsewhere.git'}", separate)
    assert f"keeps its repository outside, in {tmp_path / 'elsewhere.git'}" in refused(home, separate)
    linked = tmp_path / "link-to-git"
    linked.mkdir()
    (linked / ".git").symlink_to(repository / ".git")
    assert "keeps its repository outside" in refused(home, linked)


def test_a_repository_git_cannot_read_is_refused(home, tmp_path, repository):
    dangling = tmp_path / "dangling"
    dangling.mkdir()
    (dangling / ".git").write_text("gitdir: /nowhere\n")
    assert "Git cannot read the repository" in refused(home, dangling)


def test_the_variables_of_the_caller_do_not_redirect_the_check(home, repository, monkeypatch):
    monkeypatch.setenv("GIT_DIR", str(repository / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(repository / "service"))
    assert "is a subdirectory" in refused(home, repository / "service")


def test_a_repository_that_holds_the_home_directory_is_not_suggested(home, user_home, repository):
    git("init", "--quiet", user_home)
    message = refused(home, user_home / "code")
    assert "cannot be a project" in message
    assert message.endswith("git init")
