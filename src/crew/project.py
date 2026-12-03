"""Which directory can be the project of a jail."""

from pathlib import Path

from crew.errors import CrewError
from crew.state import Home


def require_mountable(home: Home, project: Path) -> None:
    """Stops when mounting `project` read-write would hand its jail the user's files or Crew's state.

    Crew's state holds the keys and the memory of every context, and the harness. `project` is a resolved path.
    """
    user_home = Path.home().resolve()
    state = home.root.resolve()
    if project == Path(project.anchor):
        problem = "is the root of the file system"
    elif _within(user_home, project):
        problem = f"is or holds the home directory {user_home}"
    elif _within(state, project):
        problem = f"is or holds Crew's state in {state}"
    elif _within(project, state):
        problem = f"is inside Crew's state in {state}"
    else:
        return
    raise CrewError(
        f"{project} cannot be a project: it {problem}. A jail mounts its project read-write.\n"
        "Start crew in the directory of one project."
    )


def _within(path: Path, directory: Path) -> bool:
    """Whether `path` is `directory` or lies below it.

    The files are compared too: a file system that ignores case has several spellings of one directory.
    """
    return path.is_relative_to(directory) or any(_same(candidate, directory) for candidate in (path, *path.parents))


def _same(one: Path, other: Path) -> bool:
    try:
        return one.samefile(other)
    except OSError:
        return False
