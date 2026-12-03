"""The error the launcher stops with."""

import click


class CrewError(click.ClickException):
    """A condition the user has to resolve before a jail can start. Click prints the message and exits with 1."""
