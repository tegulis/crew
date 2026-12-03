"""Which directory can be the project of a jail."""

import os
import subprocess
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


def require_whole_repository(home: Home, project: Path) -> None:
    """Stops when `project` is in a Git repository and is not the top of a checkout with the directory `.git`.

    A jail mounts the project alone: Git finds no repository in the jail of a subdirectory, a linked worktree or a
    submodule, and every run fails at `git worktree add`. The jail gets `config` and `hooks` read-only where they lie
    in the directory `.git`, so those of a bare repository, or of a Git directory kept elsewhere in the project,
    would be writable. A directory in no repository passes. `project` is a resolved path.
    """
    found = _git(project, "--is-bare-repository", "--is-inside-git-dir", "--git-dir", "--git-common-dir")
    if found.returncode != 0:
        if "not a git repository (or any" in found.stderr and not (project / ".git").exists():
            return
        raise CrewError(f"Git cannot read the repository of {project}:\n{found.stderr.strip()}")
    bare, inside, *directories = found.stdout.splitlines()
    git_dir, common = ((project / directory).resolve() for directory in directories)
    if inside == "true":
        if bare == "true":
            raise _refusal(home, project, "is a bare repository or lies in one", None)
        checkout = common.parent if common.name == ".git" else None
        raise _refusal(home, project, "is inside the Git directory of a repository", checkout)
    top = project
    if bare == "false":
        answer = _git(project, "--show-toplevel")
        if answer.returncode != 0:
            raise CrewError(f"Git cannot read the repository of {project}:\n{answer.stderr.strip()}")
        top = Path(answer.stdout.removesuffix("\n")).resolve()
    if not _within(common, top):
        if git_dir != common:
            main = common.parent if common.name == ".git" else None
            raise _refusal(home, project, "is in a linked worktree", main)
        above = _git(project, "--show-superproject-working-tree").stdout.removesuffix("\n")
        if above:
            raise _refusal(home, project, "is in a submodule", Path(above))
        raise _refusal(home, project, f"keeps its repository outside, in {common}", None)
    if not _is_dot_git(top / ".git", git_dir, common):
        raise _refusal(home, project, "is in a checkout that keeps its repository elsewhere than in `.git`", None)
    if not _same(top, project):
        raise _refusal(home, project, "is a subdirectory of a repository", top)


def _is_dot_git(dot_git: Path, git_dir: Path, common: Path) -> bool:
    """Whether `dot_git` is a directory, no link, and the one Git keeps the checkout's repository in."""
    return dot_git.is_dir() and not dot_git.is_symlink() and _same(git_dir, dot_git) and _same(common, dot_git)


def _git(project: Path, *queries: str) -> subprocess.CompletedProcess[str]:
    """`git rev-parse` in the project, answering for what lies on disk: no variable of the caller redirects it."""
    redirecting = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_CEILING_DIRECTORIES")
    environment = {name: value for name, value in os.environ.items() if name not in redirecting}
    try:
        return subprocess.run(
            ["git", "-C", str(project), "rev-parse", *queries],
            env={**environment, "LC_ALL": "C"}, capture_output=True, text=True, errors="surrogateescape",
        )
    except FileNotFoundError:
        raise CrewError("`git` is not on the PATH. Crew needs Git on the host.") from None


def _refusal(home: Home, project: Path, problem: str, instead: Path | None) -> CrewError:
    """The refusal of a project for its place in a repository, with the directory to start in when there is one."""
    advice = "A project is the top of a checkout with the directory .git, or a directory in no repository."
    if instead is not None:
        try:
            require_mountable(home, instead)
            advice = f"Start crew in {instead}"
        except CrewError:
            advice = f"Its repository, {instead}, cannot be a project. Make a repository of the directory: git init"
    return CrewError(f"{project} {problem}, so it cannot be a project.\n{advice}")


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
