import os
import subprocess
from importlib import resources

import pytest

from crew import __version__, image
from crew.errors import CrewError


def test_the_image_is_tagged_with_the_version():
    assert image.tag() == f"crew:{__version__}"


def test_an_existing_image_is_not_built_again(fake_docker):
    assert image.ensure() == image.tag()
    assert fake_docker.calls() == [["image", "inspect", image.tag()]]


def test_a_missing_image_is_built_with_the_uid_and_gid_of_the_caller(fake_docker):
    fake_docker.exit("image inspect", [1, 0])
    assert image.ensure() == image.tag()
    build = fake_docker.call("build")
    assert build[1:8] == [
        "--load",
        "--tag", image.tag(),
        "--build-arg", f"CREW_UID={os.getuid()}",
        "--build-arg", f"CREW_GID={os.getgid()}",
    ]
    assert os.path.isfile(os.path.join(build[8], "Dockerfile"))


def test_the_builder_without_buildx_gets_no_load_flag(fake_docker):
    fake_docker.exit("image inspect", [1, 0])
    fake_docker.exit("buildx version", 1)
    image.ensure()
    assert "--load" not in fake_docker.call("build")


def test_a_failed_build_stops(fake_docker):
    fake_docker.exit("image inspect", 1)
    fake_docker.exit("build ", 1)
    with pytest.raises(CrewError) as error:
        image.ensure()
    assert "`docker build` failed" in error.value.message


def test_a_build_that_leaves_no_image_in_the_daemon_stops(fake_docker):
    fake_docker.exit("image inspect", 1)
    with pytest.raises(CrewError) as error:
        image.ensure()
    assert f"has no image {image.tag()}" in error.value.message


def test_without_docker_the_launcher_says_so(monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(CrewError) as error:
        image.ensure()
    assert "not on the PATH" in error.value.message


def test_the_dockerfile_pins_the_tools_of_the_jail():
    dockerfile = resources.files("crew.image").joinpath("Dockerfile").read_text()
    assert "FROM debian:trixie-slim" in dockerfile
    assert "ARG OPENCODE_VERSION=2." in dockerfile
    assert "ARG TOKENSAVE_VERSION=7." in dockerfile
    assert "ARG UV_VERSION=0.13." in dockerfile
    assert "cli-linux-${oc_arch}-${OPENCODE_VERSION}.tgz" in dockerfile
    assert "tokensave-v${TOKENSAVE_VERSION}-${ts_arch}-linux.tar.gz" in dockerfile
    assert "astral.sh/uv/${UV_VERSION}/install.sh" in dockerfile
    assert "ENV HOME=/home/crew LANG=C.UTF-8" in dockerfile
    assert 'CMD ["bash"]' in dockerfile


def test_the_dockerfile_installs_java_25_and_postgresql_with_pgvector_and_their_paths_set():
    dockerfile = resources.files("crew.image").joinpath("Dockerfile").read_text()
    assert "    openjdk-25-jdk-headless \\\n" in dockerfile
    assert "    libpq-dev \\\n" in dockerfile
    assert "    postgresql \\\n" in dockerfile
    assert "    postgresql-17-pgvector \\\n" in dockerfile
    assert "    default-jdk-headless \\\n" not in dockerfile
    assert '/usr/lib/jvm/java-25-openjdk-$(dpkg --print-architecture)" /usr/lib/jvm/java-25' in dockerfile
    assert "ENV JAVA_HOME=/usr/lib/jvm/java-25\n" in dockerfile
    assert "ENV JAVA_HOME=/usr/lib/jvm/default-java" not in dockerfile


def test_the_dockerfile_installs_git_lfs_with_its_filter_in_the_system_config():
    dockerfile = resources.files("crew.image").joinpath("Dockerfile").read_text()
    assert "    git-lfs \\\n" in dockerfile
    assert "git lfs install --system --skip-repo" in dockerfile


def test_the_dockerfile_installs_the_binaries_of_the_architecture_of_the_build():
    dockerfile = resources.files("crew.image").joinpath("Dockerfile").read_text()
    assert "amd64) oc_arch=\"x64\" ;;" in dockerfile
    assert "arm64) oc_arch=\"arm64\" ;;" in dockerfile
    assert "amd64) ts_arch=\"x86_64\" ;;" in dockerfile
    assert "arm64) ts_arch=\"aarch64\" ;;" in dockerfile


def test_the_dockerfile_gives_the_user_the_host_ids_and_keeps_the_crew_name():
    dockerfile = resources.files("crew.image").joinpath("Dockerfile").read_text()
    assert 'groupadd --gid "${CREW_GID}" crew' in dockerfile
    assert 'useradd --uid "${CREW_UID}" --gid "${CREW_GID}"' in dockerfile
    assert 'groupmod -n crew "${existing_group}"' in dockerfile
    assert 'usermod -l crew -d /home/crew -m' in dockerfile
    assert "USER crew" in dockerfile


WRAPPER = resources.files("crew.image").joinpath("opencode")


@pytest.fixture
def opencode(tmp_path):
    """Runs the wrapper against a fake OpenCode that prints its arguments, one per line."""
    real = tmp_path / "real"
    real.write_text('#!/bin/sh\nprintf "%s\\n" "$@"\n')
    real.chmod(0o755)
    wrapper = tmp_path / "opencode"
    wrapper.write_text(WRAPPER.read_text().replace("/usr/local/libexec/opencode", str(real)))

    def run(*arguments):
        result = subprocess.run(
            ["sh", str(wrapper), *arguments],
            env={"PATH": os.environ["PATH"]},
            capture_output=True, text=True, check=True,
        )
        return result.stdout.splitlines()

    return run


def test_the_dockerfile_puts_the_wrapper_in_front_of_the_binary_of_opencode():
    dockerfile = resources.files("crew.image").joinpath("Dockerfile").read_text()
    assert '"${tmp_dir}/package/bin/opencode" /usr/local/libexec/opencode' in dockerfile
    assert "COPY opencode /usr/local/bin/opencode\nRUN chmod 0755 /usr/local/bin/opencode" in dockerfile
    assert WRAPPER.read_text().startswith("#!/bin/sh\n")
    assert "/usr/local/libexec/opencode" in WRAPPER.read_text()


@pytest.mark.parametrize("arguments, expected", [
    ([], ["--standalone"]),
    (["auth", "login"], ["auth", "login", "--standalone"]),
    (["run", "fix it", "--model", "x"], ["run", "fix it", "--model", "x", "--standalone"]),
    (["run", "--", "-v"], ["run", "--standalone", "--", "-v"]),
    (["run", "-v"], ["run", "-v", "--standalone"]),
])
def test_the_wrapper_adds_standalone(opencode, arguments, expected):
    assert opencode(*arguments) == expected


@pytest.mark.parametrize("arguments", [
    ["--standalone"],
    ["auth", "login", "--standalone"],
    ["--standalone", "auth", "login"],
    ["serve", "--standalone=true"],
    ["--version"],
    ["auth", "--help"],
    ["-h"],
])
def test_the_wrapper_keeps_arguments_that_have_the_flag_or_ask_for_help_or_the_version(opencode, arguments):
    assert opencode(*arguments) == arguments
