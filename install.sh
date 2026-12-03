#!/bin/sh
# Install the `noesis` command and its agent skill.
#
#   curl -LsSf https://raw.githubusercontent.com/p-hzamora/noesis/main/install.sh | sh
#   ./install.sh                 # from a checkout: installs that checkout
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

install() {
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
    say "next steps (full guide: docs/install.md, \"First run\"):"
    say "  1. start Neo4j: NOESIS_NEO4J_PASSWORD=<password> docker compose up -d  (from a checkout)"
    say "  2. noesis config init [--vault-dir <notes folder>]  and add NOESIS_NEO4J_PASSWORD to ~/.config/noesis/.env"
    say "  3. noesis store init && noesis doctor"
    say "  4. optional: noesis import run --verbose   (then --yes)"
    say "  5. optional semantic search: reinstall with NOESIS_EXTRAS=semantic, then noesis index model prepare"
    say "     and run 'noesis index embedder serve' as a background service (docs/commands/index.md)"
}

case "${1:-}" in
    --uninstall) uninstall ;;
    "") install ;;
    -h | --help) sed -n '2,18p' "$0" 2>/dev/null || say "see $REPO_URL" ;;
    *) die "unknown option '$1' (use --uninstall or --help)" ;;
esac
