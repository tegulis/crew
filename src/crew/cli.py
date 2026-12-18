"""The command `crew`. SPEC.md §4 lists what each form does."""

import sys
from pathlib import Path

import click

from crew import __version__, contexts, docker, harness, image, jail, project
from crew.errors import CrewError
from crew.state import Home


@click.command(context_settings={"help_option_names": ["-h", "--help"]})
@click.option(
    "--context",
    "requested",
    metavar="NAME",
    help="Select the context for this launch. Required when more than one exists.",
)
@click.option(
    "--maintain", is_flag=True, help="Start without a project, with the selected context's memory writable."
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
    harness.require_migrated(home)
    with harness.source(home) as source:
        context = contexts.choose(home, requested, source)
        path = contexts.config_path(home, context, source)
        override = path if path.is_relative_to(home.contexts) else None
        config = contexts.require_models(home, context, source, path)
        keys = None if login else contexts.key_file(home, context, contexts.expected_keys(config))

    if login:
        name = jail.container_name(mode=jail.LOGIN, context=context)
        occupied = f"A login for {context} already runs as the container {name}."
    elif maintain:
        name = jail.container_name(mode=jail.MAINTAIN, context=context)
        occupied = f"A maintain session for {context} already runs as the container {name}."
    else:
        name = jail.container_name(project=directory)
        occupied = f"The jail of {directory} already runs as the container {name}."

    if docker.succeeds("container", "inspect", name):
        raise CrewError(occupied)
    if harness.legacy_layout(home) and docker.succeeds("container", "inspect", "crew-maintain"):
        raise CrewError("Stop the old crew-maintain container before upgrading its writable harness.")
    limits = jail.Limits.of(*docker.capacity())
    done = harness.sync(home)
    if done:
        click.echo(done, err=True)
    if login:
        cell = jail.login_jail(home, context, override=override)
    elif maintain:
        assert keys is not None
        cell = jail.maintain_jail(home, context, keys, override=override)
    else:
        assert directory is not None and keys is not None
        cell = jail.project_jail(home, directory, context, keys, override=override)
    command = jail.SIGN_IN if login else jail.SHELL if shell else jail.OPENCODE
    docker.replace(*cell.run_arguments(image.ensure(), command, tty=sys.stdin.isatty(), limits=limits))
