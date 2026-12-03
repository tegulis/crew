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
