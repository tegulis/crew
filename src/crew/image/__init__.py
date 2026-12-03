"""The image of all jails. The `Dockerfile` next to this module says what it contains."""

import os
from importlib import resources

import click

from crew import __version__, docker
from crew.errors import CrewError


def tag() -> str:
    """The image belongs to one version of Crew: a new version builds a new image."""
    return f"crew:{__version__}"


def ensure() -> str:
    """Returns the tag of the image, after building it when the Docker daemon has none for this version.

    The user `crew` of the image gets the uid and gid of the caller, so that files written in a jail belong to them.
    A Buildx builder with the `docker-container` driver keeps its result in the build cache, where `docker run` does
    not find it: `--load` puts the image into the daemon. The builder without Buildx does not know the flag and
    needs none.
    """
    name = tag()
    if docker.succeeds("image", "inspect", name):
        return name
    click.echo(f"Building the image {name}. This happens once per version of Crew.", err=True)
    with resources.as_file(resources.files(__name__)) as build_context:
        docker.check(
            "build",
            *(["--load"] if docker.succeeds("buildx", "version") else []),
            "--tag", name,
            "--build-arg", f"CREW_UID={os.getuid()}",
            "--build-arg", f"CREW_GID={os.getgid()}",
            str(build_context),
        )
    if not docker.succeeds("image", "inspect", name):
        raise CrewError(f"`docker build` ended without an error, but the Docker daemon has no image {name}.")
    return name
