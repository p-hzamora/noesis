#!/bin/sh
# Install the `noesis` command and its agent skill.
#
#   curl -LsSf https://raw.githubusercontent.com/p-hzamora/noesis/main/install.sh | sh
#   ./install.sh                 # from a checkout: installs that checkout
#   ./install.sh --with-neo4j    # also create the Neo4j database with Docker and set it up
#   curl -LsSf <url>/install.sh | sh -s -- --with-neo4j
#   ./install.sh --uninstall
#
# noesis is installed with uv (https://docs.astral.sh/uv/), which also downloads Python 3.14
# when the system has none. If uv is not on your PATH, this script first downloads a private copy
# into $NOESIS_HOME/uv; your PATH and shell profile are not changed. Then it runs
# `noesis skills install`, which writes the agent skill to ~/.claude/skills/noesis (a skill
# installed by `npx skills add` is a link: the script only reports `noesis skills status`).
# Environment variables:
#   NOESIS_SOURCE        what to install: a git URL or a local path (default: this checkout
#                        when run from one, else the GitHub repository)
#   NOESIS_REF           git branch, tag or commit for a git source (default: main)
#   NOESIS_HOME          where the private uv goes (default: ~/.local/share/noesis)
#   NOESIS_EXTRAS        optional extras, comma-separated (e.g. semantic)
#   NOESIS_NEO4J_PROJECT     --with-neo4j: Docker Compose project name (default: noesis)
#   NOESIS_NEO4J_BOLT_PORT   --with-neo4j: local Bolt port (default: 7687)
#   NOESIS_NEO4J_HTTP_PORT   --with-neo4j: local browser port (default: 7474)
set -eu

REPO_URL="https://github.com/p-hzamora/noesis"
UV_INSTALLER_URL="https://astral.sh/uv/install.sh"
NOESIS_REF="${NOESIS_REF:-main}"
NOESIS_HOME="${NOESIS_HOME:-$HOME/.local/share/noesis}"
PRIVATE_UV_DIR="$NOESIS_HOME/uv"
skill_dir="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/skills/noesis"

say() { printf 'noesis-install: %s\n' "$*"; }
die() { printf 'noesis-install: error: %s\n' "$*" >&2; exit 1; }
has() { command -v "$1" >/dev/null 2>&1; }

env_file="${XDG_CONFIG_HOME:-$HOME/.config}/noesis/.env"
compose_file="$NOESIS_HOME/compose.yaml"
neo4j_project="${NOESIS_NEO4J_PROJECT:-noesis}"
bolt_port="${NOESIS_NEO4J_BOLT_PORT:-7687}"
http_port="${NOESIS_NEO4J_HTTP_PORT:-7474}"

# Default source: the checkout this script sits in, otherwise the repository at NOESIS_REF.
script_dir=$(CDPATH='' cd -- "$(dirname -- "$0")" 2>/dev/null && pwd) || script_dir=""
if [ -z "${NOESIS_SOURCE:-}" ]; then
    if [ -n "$script_dir" ] && grep -qs '^name = "noesis"' "$script_dir/pyproject.toml"; then
        NOESIS_SOURCE="$script_dir"
    else
        NOESIS_SOURCE="$REPO_URL"
    fi
fi

case "$NOESIS_SOURCE" in
    http://* | https://* | git@* | ssh://*) spec="git+${NOESIS_SOURCE}@${NOESIS_REF}" ;;
    *) [ -f "$NOESIS_SOURCE/pyproject.toml" ] || die "no pyproject.toml in $NOESIS_SOURCE"
       spec="$NOESIS_SOURCE" ;;
esac
if [ -n "${NOESIS_EXTRAS:-}" ]; then
    case "$spec" in
        git+*) spec="noesis[$NOESIS_EXTRAS] @ $spec" ;;
        *) spec="noesis[$NOESIS_EXTRAS] @ file://$(CDPATH='' cd -- "$spec" && pwd)" ;;
    esac
fi

# The uv to use: the one on PATH, else the private copy, else nothing.
find_uv() {
    if has uv; then
        command -v uv
    elif [ -x "$PRIVATE_UV_DIR/uv" ]; then
        echo "$PRIVATE_UV_DIR/uv"
    else
        return 1
    fi
}

bootstrap_uv() {
    say "uv is not on your PATH; downloading a private copy into $PRIVATE_UV_DIR"
    say "(from $UV_INSTALLER_URL; your PATH and shell profile are not changed)"
    if has curl; then
        curl -LsSf "$UV_INSTALLER_URL" | env UV_UNMANAGED_INSTALL="$PRIVATE_UV_DIR" sh
    elif has wget; then
        wget -qO- "$UV_INSTALLER_URL" | env UV_UNMANAGED_INSTALL="$PRIVATE_UV_DIR" sh
    else
        die "curl or wget is needed to download uv; or install uv yourself: https://docs.astral.sh/uv/"
    fi
    [ -x "$PRIVATE_UV_DIR/uv" ] || die "uv was not installed into $PRIVATE_UV_DIR"
}

uninstall() {
    uv=$(find_uv) || { say "noesis is not installed (no uv found)"; return 0; }
    bin_dir=$("$uv" tool dir --bin)
    if [ -x "$bin_dir/noesis" ] && [ ! -L "$skill_dir" ]; then
        "$bin_dir/noesis" skills uninstall
    fi
    if "$uv" tool list 2>/dev/null | grep -q '^noesis '; then
        "$uv" tool uninstall noesis
        say "noesis removed (config in ~/.config/noesis and your records are kept)"
    else
        say "noesis is not installed"
    fi
    if [ -d "$PRIVATE_UV_DIR" ]; then
        rm -rf "$PRIVATE_UV_DIR"
        say "private uv removed from $PRIVATE_UV_DIR"
        rmdir "$(dirname "$PRIVATE_UV_DIR")" 2>/dev/null || true
    fi
}

check_docker() {
    has docker || die "--with-neo4j needs Docker: https://docs.docker.com/get-docker/"
    docker compose version >/dev/null 2>&1 || die "--with-neo4j needs the Docker Compose plugin"
    docker info >/dev/null 2>&1 || die "Docker is installed but not running (or you lack permission)"
}

password_configured() { grep -Eqs '^[[:space:]]*NOESIS_NEO4J_PASSWORD=.+' "$env_file"; }

fetch_compose_file() {
    mkdir -p "$NOESIS_HOME"
    if [ -f "$NOESIS_SOURCE/compose.yaml" ]; then
        cp "$NOESIS_SOURCE/compose.yaml" "$compose_file"
    else
        url="https://raw.githubusercontent.com/p-hzamora/noesis/$NOESIS_REF/compose.yaml"
        if has curl; then curl -LsSf "$url" -o "$compose_file"; else wget -qO "$compose_file" "$url"; fi
    fi
}

# Create Neo4j once. A configuration or database that this script did not create is never touched;
# running it again after a partial failure resumes.
setup_neo4j() {
    noesis_bin="$1"
    if password_configured && [ ! -f "$compose_file" ]; then
        say "$env_file already has a Neo4j password; leaving your database as it is"
        return 0
    fi
    if ! password_configured; then
        if docker volume inspect "${neo4j_project}_neo4j-data" >/dev/null 2>&1; then
            die "the Docker volume ${neo4j_project}_neo4j-data already exists but $env_file has no password for it.
Add NOESIS_NEO4J_PASSWORD to that file, or set NOESIS_NEO4J_PROJECT to create a separate database."
        fi
        fetch_compose_file
        [ -f "$env_file" ] || "$noesis_bin" --env-file "$env_file" config init >/dev/null
        password=$(od -An -N24 -tx1 /dev/urandom | tr -d ' \n')
        {
            printf '\n# Added by install.sh --with-neo4j\n'
            printf 'NOESIS_NEO4J_PASSWORD=%s\n' "$password"
            printf 'NOESIS_NEO4J_URI=bolt://127.0.0.1:%s\n' "$bolt_port"
            printf 'NOESIS_NEO4J_BOLT_PORT=%s\n' "$bolt_port"
            printf 'NOESIS_NEO4J_HTTP_PORT=%s\n' "$http_port"
        } >>"$env_file"
        chmod 600 "$env_file"
        say "wrote a generated Neo4j password to $env_file"
    fi
    say "starting Neo4j (the first run downloads the image)"
    docker compose -p "$neo4j_project" --env-file "$env_file" -f "$compose_file" up -d
    say "waiting for Neo4j to accept connections"
    tries=0
    until "$noesis_bin" --env-file "$env_file" store init >/dev/null 2>&1; do
        tries=$((tries + 1))
        if [ "$tries" -ge 60 ]; then
            "$noesis_bin" --env-file "$env_file" store init || true
            die "Neo4j did not become ready; check 'docker compose -p $neo4j_project logs', then run this again"
        fi
        sleep 2
    done
    say "Neo4j is ready and the store is initialised"
    say "stop it:  docker compose -p $neo4j_project --env-file $env_file -f $compose_file down"
}

install() {
    [ -z "$with_neo4j" ] || check_docker
    has git || case "$spec" in git+*) die "git is required to install from $NOESIS_SOURCE" ;; esac
    say "noesis is installed with uv, which also provides Python 3.14 if needed"
    uv=$(find_uv) || { bootstrap_uv; uv="$PRIVATE_UV_DIR/uv"; }
    say "installing $spec with $uv"
    "$uv" tool install --force --python 3.14 "$spec"

    bin_dir=$("$uv" tool dir --bin)
    say "installed $("$bin_dir/noesis" --version)"
    if [ -L "$skill_dir" ]; then
        "$bin_dir/noesis" skills status # installed by `npx skills add`: report, do not overwrite
    else
        "$bin_dir/noesis" skills install
    fi
    if ! has noesis; then
        say "'noesis' is not on your PATH. Add this to your shell profile:"
        say "  export PATH=\"$bin_dir:\$PATH\""
    fi
    if [ -n "$with_neo4j" ]; then
        setup_neo4j "$bin_dir/noesis"
        say "next steps:"
        say "  1. noesis doctor"
        say "  2. noesis integrate claude-code install --yes  (or: noesis integrate codex install --yes)"
        return 0
    fi
    say "next steps (full guide: docs/install.md, \"First run\"):"
    say "  (or run this script again with --with-neo4j to do steps 1 to 3 for you)"
    say "  1. start Neo4j: NOESIS_NEO4J_PASSWORD=<password> docker compose up -d  (from a checkout)"
    say "  2. noesis config init [--vault-dir <notes folder>]  and add NOESIS_NEO4J_PASSWORD to ~/.config/noesis/.env"
    say "  3. noesis store init && noesis doctor"
    say "  4. optional: noesis import run --verbose   (then --yes)"
    say "  5. optional semantic search: reinstall with NOESIS_EXTRAS=semantic, then noesis index model prepare"
    say "     and run 'noesis index embedder serve' as a background service (docs/commands/index.md)"
}

with_neo4j=""
case "${1:-}" in
    --uninstall) uninstall ;;
    --with-neo4j) with_neo4j=1; install ;;
    "") install ;;
    -h | --help) sed -n '2,/^set -eu/p' "$0" 2>/dev/null | grep '^#' || say "see $REPO_URL" ;;
    *) die "unknown option '$1' (use --with-neo4j, --uninstall or --help)" ;;
esac
