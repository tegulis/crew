# The one image of all Crew jails. A project that needs another tool gets it added here.
FROM debian:trixie-slim

ARG TARGETARCH
ARG CREW_UID=1000
ARG CREW_GID=1000
ARG OPENCODE_VERSION=2.4.3
ARG TOKENSAVE_VERSION=7.18.0
ARG UV_VERSION=0.13.10

ENV DEBIAN_FRONTEND=noninteractive

# openjdk-25-jdk-headless installs OpenJDK 25 and puts java and javac on the PATH through the alternatives system.
# Its home is `/usr/lib/jvm/java-25-openjdk-<arch>` (amd64 and arm64); the build links it as `/usr/lib/jvm/java-25`
# for JAVA_HOME, because TARGETARCH is not set by a build without BuildKit.
# libpq-dev provides `/usr/bin/pg_config`; the postgresql package brings the server of Debian trixie (17) with the
# pg_trgm extension. postgresql-17-pgvector adds the vector extension; its 17 follows the major of that server.
# Git LFS gets its filter from the system config. It writes neither the project's `.git/config` nor its
# `.git/hooks`, which a jail mounts read-only, and works with or without LFS hooks there.
RUN apt-get update && apt-get install -y --no-install-recommends \
    bash \
    build-essential \
    ca-certificates \
    cmake \
    curl \
    fd-find \
    file \
    gh \
    git \
    git-lfs \
    jq \
    less \
    libpq-dev \
    make \
    nodejs \
    npm \
    openjdk-25-jdk-headless \
    openssh-client \
    pkg-config \
    postgresql \
    postgresql-17-pgvector \
    procps \
    python3 \
    python3-pip \
    python3-venv \
    ripgrep \
    unzip \
    xz-utils \
    && ln -sf /usr/bin/fdfind /usr/local/bin/fd \
    && git lfs install --system --skip-repo \
    && ln -sfn "/usr/lib/jvm/java-25-openjdk-$(dpkg --print-architecture)" /usr/lib/jvm/java-25 \
    && test -x /usr/lib/jvm/java-25/bin/javac \
    && test -f "$(pg_config --sharedir)/extension/vector.control" \
    && test -f "$(pg_config --sharedir)/extension/pg_trgm.control" \
    && rm -rf /var/lib/apt/lists/*

# The harness is written against this version of OpenCode.
RUN set -eux; \
    arch="${TARGETARCH:-$(dpkg --print-architecture)}"; \
    case "${arch}" in \
        amd64) oc_arch="x64" ;; \
        arm64) oc_arch="arm64" ;; \
        *) echo "Unsupported architecture: ${arch}" >&2; exit 1 ;; \
    esac; \
    tmp_dir="$(mktemp -d)"; \
    curl -fsSL "https://registry.npmjs.org/@opencode/cli-linux-${oc_arch}/-/cli-linux-${oc_arch}-${OPENCODE_VERSION}.tgz" \
        -o "${tmp_dir}/opencode.tgz"; \
    tar -xzf "${tmp_dir}/opencode.tgz" -C "${tmp_dir}"; \
    install -D -m 0755 "${tmp_dir}/package/bin/opencode" /usr/local/libexec/opencode; \
    rm -rf "${tmp_dir}"

# `opencode` on the PATH is a wrapper that adds --standalone, so that the command works in a shell of the jail and in
# the bash tool of an agent as it does when the launcher starts it.
COPY opencode /usr/local/bin/opencode
RUN chmod 0755 /usr/local/bin/opencode

# The index of TokenSave stays in the jail's home, so it needs this version. The harness allows its read-only tools
# by name (harness/opencode.jsonc): another version needs that list checked.
RUN set -eux; \
    arch="${TARGETARCH:-$(dpkg --print-architecture)}"; \
    case "${arch}" in \
        amd64) ts_arch="x86_64" ;; \
        arm64) ts_arch="aarch64" ;; \
        *) echo "Unsupported architecture: ${arch}" >&2; exit 1 ;; \
    esac; \
    tmp_dir="$(mktemp -d)"; \
    curl -fsSL "https://github.com/aovestdipaperino/tokensave/releases/download/v${TOKENSAVE_VERSION}/tokensave-v${TOKENSAVE_VERSION}-${ts_arch}-linux.tar.gz" \
        -o "${tmp_dir}/tokensave.tar.gz"; \
    tar -xzf "${tmp_dir}/tokensave.tar.gz" -C "${tmp_dir}"; \
    ts_bin="$(find "${tmp_dir}" -type f -name tokensave | head -n 1)"; \
    test -n "${ts_bin}"; \
    install -m 0755 "${ts_bin}" /usr/local/bin/tokensave; \
    rm -rf "${tmp_dir}"

RUN curl -LsSf "https://astral.sh/uv/${UV_VERSION}/install.sh" \
  | env UV_UNMANAGED_INSTALL=/usr/local/bin sh

# The launcher passes the uid and gid of the host user. Either may already exist in the base image.
RUN set -eux; \
    existing_group="$(getent group "${CREW_GID}" | cut -d: -f1 || true)"; \
    if [ -n "${existing_group}" ] && [ "${existing_group}" != "crew" ]; then \
        groupmod -n crew "${existing_group}"; \
    elif [ -z "${existing_group}" ]; then \
        groupadd --gid "${CREW_GID}" crew; \
    fi; \
    existing_user="$(getent passwd "${CREW_UID}" | cut -d: -f1 || true)"; \
    if [ -n "${existing_user}" ] && [ "${existing_user}" != "crew" ]; then \
        usermod -l crew -d /home/crew -m -s /bin/bash -g "${CREW_GID}" "${existing_user}"; \
    elif [ -z "${existing_user}" ]; then \
        useradd --uid "${CREW_UID}" --gid "${CREW_GID}" --home-dir /home/crew --create-home --shell /bin/bash crew; \
    fi; \
    mkdir -p /home/crew /etc/opencode; \
    chown -R "${CREW_UID}:${CREW_GID}" /home/crew

USER crew
ENV HOME=/home/crew LANG=C.UTF-8
ENV JAVA_HOME=/usr/lib/jvm/java-25
ENV PATH="/home/crew/.local/bin:/usr/local/bin:/usr/bin:/bin"
WORKDIR /home/crew
CMD ["bash"]
