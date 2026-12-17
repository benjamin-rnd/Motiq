#!/bin/sh
set -eu

cd "$(dirname "$0")/.."

if ! command -v uv >/dev/null 2>&1; then
    echo "warning: `uv` command not found - See https://docs.astral.sh/uv/getting-started/installation/ for installation instructions."
    exit 1
fi

git config core.hooksPath config/hooks
chmod +x config/hooks/pre-push

(cd api && uv sync --locked)

echo "Setup finished."

