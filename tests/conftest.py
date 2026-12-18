import json
import sys

import pytest

from crew.state import Home


@pytest.fixture(autouse=True)
def no_git_settings_from_the_environment(monkeypatch):
    """A project jail sets `GIT_CONFIG_*`, which outranks the Git configuration a test writes.

    Without the count, Git ignores the keys and the values.
    """
    monkeypatch.delenv("GIT_CONFIG_COUNT", raising=False)


@pytest.fixture
def home(tmp_path):
    """A Crew home with one context, `default`, that expects OPENROUTER_API_KEY."""
    home = Home(tmp_path / "crew-home")
    contexts = home.harness / "shipped-contexts"
    contexts.mkdir(parents=True)
    (contexts / "default.jsonc").write_text(
        """{
          // The key comes from keys/default.env.
          "providers": { "openrouter": { "env": ["OPENROUTER_API_KEY"], }, },
        }"""
    )
    return home


FAKE_DOCKER = """#!{python}
import json, os, sys
from pathlib import Path

state = Path(os.environ["FAKE_DOCKER_STATE"])
args = sys.argv[1:]
with open(state / "calls.jsonl", "a") as log:
    log.write(json.dumps(args) + "\\n")
outputs = json.loads((state / "outputs.json").read_text())
sys.stdout.write(next((text for prefix, text in outputs.items() if " ".join(args).startswith(prefix)), ""))
exits = json.loads((state / "exits.json").read_text())
prefix = max((prefix for prefix in exits if " ".join(args).startswith(prefix)),
             key=len, default=None)
code = exits.get(prefix, 0)
if isinstance(code, list):
    code, rest = code[0], code[1:]
    exits[prefix] = rest or code
    (state / "exits.json").write_text(json.dumps(exits))
sys.exit(code)
"""


class FakeDocker:
    """A `docker` on the PATH that records its arguments, and prints and exits as told.

    Its host has 16 CPUs and 64 GiB of memory.
    """

    def __init__(self, state):
        self.state = state
        self.exits = {}
        self.outputs = {"info": f"16 {64 * 2**30}\n"}
        self._write()

    def _write(self):
        (self.state / "exits.json").write_text(json.dumps(self.exits))
        (self.state / "outputs.json").write_text(json.dumps(self.outputs))

    def print(self, prefix: str, text: str) -> None:
        """Makes every call whose arguments start with `prefix` print `text`."""
        self.outputs[prefix] = text
        self._write()

    def exit(self, prefix: str, code: int | list[int]) -> None:
        """Makes every call whose arguments start with `prefix` exit with `code`.

        A list gives the codes of successive calls, and the last one stays.
        """
        self.exits[prefix] = code
        self._write()

    def calls(self) -> list[list[str]]:
        log = self.state / "calls.jsonl"
        return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []

    def call(self, *prefix: str) -> list[str]:
        """The one recorded call that starts with `prefix`."""
        [found] = [call for call in self.calls() if call[: len(prefix)] == list(prefix)]
        return found


@pytest.fixture
def fake_docker(tmp_path, monkeypatch):
    state = tmp_path / "fake-docker"
    bin = state / "bin"
    bin.mkdir(parents=True)
    script = bin / "docker"
    script.write_text(FAKE_DOCKER.format(python=sys.executable))
    script.chmod(0o755)
    monkeypatch.setenv("FAKE_DOCKER_STATE", str(state))
    monkeypatch.setenv("PATH", f"{bin}:/usr/bin:/bin")
    return FakeDocker(state)
