"""The command `crew`. SPEC.md §4 lists what each form does."""

import sys
from pathlib import Path

import click

from crew import __version__, contexts, docker, harness, image, jail, project
from crew.errors import CrewError
from crew.state import Home, slug


@click.command(context_settings={"help_option_names": ["-h", "--help"]})
@click.option(
    "--context",
    "requested",
    metavar="NAME",
    help="Bind the project to this context, then start. With --maintain: the context whose keys and models run the "
    "session. With --login: the context the login is for.",
)
@click.option(
    "--maintain", is_flag=True, help="Start without a project, with the harness and the context's memory writable."
)
@click.option("--shell", is_flag=True, help="Start bash in the jail in place of OpenCode.")
@click.option(
    "--login", is_flag=True, help="Sign in to a provider that takes a login. Every jail of the context uses the login."
)
@click.version_option(__version__, prog_name="crew")
@click.argument("directory", required=False, type=click.Path(exists=True, file_okay=False, path_type=Path))
def main(requested: str | None, maintain: bool, shell: bool, login: bool, directory: Path | None) -> None:
    """Start the jail of the project in DIRECTORY, by default the current directory, and OpenCode in it."""
    home = Home.default()
    if login and (maintain or shell):
        raise click.UsageError("--login starts the login alone: it takes neither --maintain nor --shell.")
    if (maintain or login) and directory is not None:
        raise click.UsageError(f"--{'login' if login else 'maintain'} mounts no project: it takes no directory.")
    if not (maintain or login):
        # A directory that cannot be a project stops the launch before anything is written.
        directory = (directory or Path.cwd()).resolve()
        project.require_mountable(home, directory)
        project.require_whole_repository(home, directory)
    done = harness.sync(home)
    if done:
        click.echo(done, err=True)

    if login:
        context = _projectless_context(home, requested, "Context of the login")
        cell = jail.login_jail(home, context)
        occupied = f"A login for {context} already runs as the container {cell.name}."
    elif maintain:
        context = _projectless_context(home, requested, "Context of the maintain session")
        contexts.require_models(home, context)
        cell = jail.maintain_jail(home, context, contexts.key_file(home, context))
        occupied = f"A maintain session already runs as the container {cell.name}."
    else:
        context = _project_context(home, directory, requested)
        contexts.require_models(home, context)
        cell = jail.project_jail(home, directory, context, contexts.key_file(home, context))
        occupied = f"The jail of {directory} already runs as the container {cell.name}."

    if docker.succeeds("container", "inspect", cell.name):
        raise CrewError(occupied)
    command = jail.SIGN_IN if login else jail.SHELL if shell else jail.OPENCODE
    limits = jail.Limits.of(*docker.capacity())
    docker.replace(*cell.run_arguments(image.ensure(), command, tty=sys.stdin.isatty(), limits=limits))


def _project_context(home: Home, project: Path, requested: str | None) -> str:
    """The context of a project: the requested one, the stored one, the only one, or the answer to a question.

    It is stored for the next launch. A binding that holds a name the harness cannot use, or one it no longer
    defines, stops with the instructions of a rebind; `crew --context <name> <project>` performs it.
    """
    name = slug(project)
    problem = None
    try:
        stored = contexts.bound(home, name)
    except CrewError as error:
        # A binding that holds no usable name is as good as none: it is replaced by the rebind below.
        stored, problem = None, error.message
    if requested is not None:
        context = contexts.require(home, requested)
    elif problem is not None:
        raise CrewError(f"{problem}\nBind it to another one: crew --context <name> {project}") from None
    elif stored is None:
        context = _choose(home, f"Context of {project}")
    elif stored in contexts.names(home):
        return stored
    else:
        raise CrewError(
            f'{project} is bound to the context "{stored}", which the harness does not define.\n'
            f"Bind it to another one: crew --context <name> {project}"
        )
    if context != stored:
        contexts.bind(home, name, context)
    return context


def _projectless_context(home: Home, requested: str | None, question: str) -> str:
    """The context of a maintain session or a login: the requested one, the only one, or the answer to `question`."""
    if requested is not None:
        return contexts.require(home, requested)
    return _choose(home, question)


def _choose(home: Home, question: str) -> str:
    """The only context the harness defines, without a question. With several, the one the user names."""
    known = contexts.names(home)
    if not known:
        raise CrewError(f"The harness defines no context. Add one as {home.harness}/contexts/<name>.jsonc.")
    if len(known) == 1:
        return known[0]
    return click.prompt(question, type=click.Choice(known))
