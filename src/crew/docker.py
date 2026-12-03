"""Calls the `docker` command of the host."""

import os
import subprocess
import sys
from typing import NoReturn

from crew.errors import CrewError


def _run(args: tuple[str, ...], quiet: bool) -> int:
    try:
        return subprocess.run(["docker", *args], capture_output=quiet).returncode
    except FileNotFoundError:
        raise CrewError("`docker` is not on the PATH. Crew starts its jails with Docker.") from None


def succeeds(*args: str) -> bool:
    """Runs a Docker command without showing its output, and says whether it exited with 0."""
    return _run(args, quiet=True) == 0


def check(*args: str) -> None:
    """Runs a Docker command with its output on the terminal, and stops when it fails."""
    if _run(args, quiet=False) != 0:
        raise CrewError(f"`docker {args[0]}` failed. Its output is above.")


def capacity() -> tuple[int, int]:
    """The CPUs and the bytes of memory of the Docker host, which is a virtual machine with Docker Desktop."""
    try:
        result = subprocess.run(
            ["docker", "info", "--format", "{{.NCPU}} {{.MemTotal}}"], capture_output=True, text=True
        )
    except FileNotFoundError:
        raise CrewError("`docker` is not on the PATH. Crew starts its jails with Docker.") from None
    try:
        cpus, memory = map(int, result.stdout.split())
    except ValueError:
        raise CrewError(f"The Docker daemon does not answer `docker info`:\n{result.stderr.strip()}") from None
    return cpus, memory


def replace(*args: str) -> NoReturn:
    """Turns this process into the Docker command, so that the terminal and the signals are Docker's."""
    sys.stdout.flush()
    sys.stderr.flush()
    try:
        os.execvp("docker", ["docker", *args])
    except FileNotFoundError:
        raise CrewError("`docker` is not on the PATH. Crew starts its jails with Docker.") from None
