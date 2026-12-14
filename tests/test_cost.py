import json
import sqlite3
import subprocess
import sys
from importlib import resources

import pytest

SCRIPT = resources.files("crew.harness").joinpath("scripts/cost.py")

LEAD = "ses_lead"


@pytest.fixture
def jail(tmp_path):
    """A jail's environment without OpenCode on the path, and OpenCode's database at its default place."""
    data = tmp_path / "data"
    (data / "opencode").mkdir(parents=True)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    env = {"HOME": str(tmp_path), "XDG_DATA_HOME": str(data), "PATH": str(bin_dir),
           "OPENCODE_SESSION_ID": LEAD}
    return env, data / "opencode" / "opencode.db"


def database(path, *sessions):
    """A database with the columns of OpenCode's `session_v2` that the script reads, one row per (id, cost, tokens)."""
    with sqlite3.connect(path) as connection:
        connection.execute(
            "create table session_v2 (id text primary key, parent_id text, agent text, model text, cost real,"
            " tokens_input integer, tokens_output integer, tokens_reasoning integer, tokens_cache_read integer,"
            " tokens_cache_write integer)")
        connection.executemany(
            "insert into session_v2 (id, parent_id, cost, tokens_input, tokens_output) values (?, ?, ?, ?, ?)",
            [(session, None if session == LEAD else LEAD, cost, tokens, 0) for session, cost, tokens in sessions])
    connection.close()


def cost(env, *args):
    return subprocess.run([sys.executable, "-B", str(SCRIPT), *args], env=env, capture_output=True, text=True)


def test_start_prints_the_cost_of_leads_session_so_far(jail):
    env, path = jail
    database(path, (LEAD, 0.125, 9000))
    done = cost(env, "start")
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout) == 0.125


def test_run_prints_each_session_the_growth_of_leads_and_the_sum(jail):
    env, path = jail
    database(path, (LEAD, 0.2, 9000), ("ses_worker", 0.41, 120000), ("ses_reviewer", 0.12, 30000),
             ("ses_other_run", 3.0, 500000))
    done = cost(env, "run", "--since", "0.15", "ses_worker", "ses_reviewer")
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout) == {"sessions": {"ses_worker": 0.41, "ses_reviewer": 0.12}, "lead": 0.05,
                                       "usd": 0.58}


def test_tokens_at_a_cost_of_zero_are_recorded_as_unpriced_not_as_free(jail):
    env, path = jail
    database(path, (LEAD, 0.0, 9000), ("ses_worker", 0.0, 120000), ("ses_idle", 0.0, 0))
    done = cost(env, "run", "--since", "0", "ses_worker", "ses_idle")
    assert json.loads(done.stdout) == {"sessions": {"ses_worker": None, "ses_idle": 0.0}, "lead": None,
                                       "usd": None}


def test_a_session_the_database_does_not_hold_leaves_the_sum_out(jail):
    env, path = jail
    database(path, (LEAD, 0.2, 9000), ("ses_worker", 0.41, 120000))
    done = cost(env, "run", "--since", "0.15", "ses_worker", "ses_gone")
    assert json.loads(done.stdout) == {"sessions": {"ses_worker": 0.41}, "lead": 0.05, "missing": ["ses_gone"]}


def test_without_the_figure_of_the_start_leads_part_and_the_sum_are_left_out(jail):
    env, path = jail
    database(path, (LEAD, 0.2, 9000), ("ses_worker", 0.41, 120000))
    done = cost(env, "run", "ses_worker")
    assert json.loads(done.stdout) == {"sessions": {"ses_worker": 0.41}}


def test_the_database_is_the_one_opencode_names(jail, tmp_path):
    env, _ = jail
    elsewhere = tmp_path / "elsewhere.db"
    database(elsewhere, (LEAD, 0.3, 9000))
    opencode = tmp_path / "bin" / "opencode"
    opencode.write_text(f"#!/bin/sh\n[ \"$*\" = 'debug paths db' ] && echo '{elsewhere}'\n")
    opencode.chmod(0o755)
    done = cost(env, "start")
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout) == 0.3


def test_a_missing_database_or_session_fails_with_a_message(jail):
    env, path = jail
    done = cost(env, "start")
    assert done.returncode == 1
    assert "Cannot read" in done.stderr
    database(path, ("ses_worker", 0.41, 120000))
    done = cost(env, "start")
    assert done.returncode == 1
    assert f"holds no session {LEAD}" in done.stderr
