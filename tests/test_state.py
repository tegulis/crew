import re
from pathlib import Path

import pytest

from crew.errors import CrewError
from crew.state import Home, slug, validate_context_name


def test_the_default_home_is_dot_crew_in_the_users_home(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("CREW_HOME", raising=False)
    assert Home.default().root == tmp_path / ".crew"


def test_crew_home_names_another_directory(monkeypatch, tmp_path):
    monkeypatch.setenv("CREW_HOME", str(tmp_path / "other"))
    assert Home.default().root == tmp_path / "other"


def test_paths_follow_the_layout_of_the_spec(tmp_path):
    home = Home(tmp_path)
    assert home.harness == tmp_path / "shared/opencode"
    assert home.context_config("default") == tmp_path / "shared/opencode/contexts/default.jsonc"
    assert home.key_file("default") == tmp_path / "keys/default.env"
    assert home.memory("default") == tmp_path / "memory/default"
    assert home.system("default") == tmp_path / "system/default"
    assert home.binding("app-12345678") == tmp_path / "projects/app-12345678"
    assert home.jail_home("default", "app-12345678") == tmp_path / "homes/default/app-12345678"
    assert home.jail_home("default", "maintain") == tmp_path / "homes/default/maintain"
    assert home.database("default") == tmp_path / "db/default"
    assert home.worktrees("app-12345678") == tmp_path / "wt/app-12345678"


def test_a_slug_is_the_directory_name_and_eight_hex_digits():
    assert re.fullmatch(r"shop-[0-9a-f]{8}", slug(Path("/home/me/code/shop")))


def test_same_name_in_two_places_gives_two_slugs():
    assert slug(Path("/work/shop")) != slug(Path("/private/shop"))
    assert slug(Path("/work/shop")) == slug(Path("/work/shop"))


def test_a_slug_fits_a_container_name():
    assert re.fullmatch(r"my-shop--v2--[0-9a-f]{8}", slug(Path("/work/my shop (v2)")))
    assert re.fullmatch(r"root-[0-9a-f]{8}", slug(Path("/")))


def test_a_long_directory_name_is_cut_in_the_slug():
    name = slug(Path("/work/" + "a" * 200))
    assert re.fullmatch(r"a{48}-[0-9a-f]{8}", name)


def test_a_context_name_is_a_file_name():
    assert validate_context_name("default") == "default"
    assert validate_context_name("work.client") == "work.client"
    assert validate_context_name("a-b_c") == "a-b_c"


@pytest.mark.parametrize("name", ["", ".hidden", "-lead", "with space", "a/b", "../escape", "..", "a..b"])
def test_a_context_name_that_is_not_a_file_name_is_refused(name):
    with pytest.raises(CrewError):
        validate_context_name(name)


def test_a_context_name_reaches_no_path(tmp_path):
    home = Home(tmp_path)
    with pytest.raises(CrewError):
        home.key_file("../escape")
    with pytest.raises(CrewError):
        home.memory("a/b")
