#!/bin/sh
# gitleaks over the working tree (staged and unstaged files), run before every commit. Same pinned image as CI.
#   sh scripts/gitleaks_dir.sh
# The held-out folder beside the repo is not scanned here (it holds no secrets and never enters git).
IMAGE=ghcr.io/gitleaks/gitleaks:v8.30.1
top=$(git rev-parse --show-toplevel) || exit 1
MSYS_NO_PATHCONV=1 docker run --rm -v "$top:/repo" "$IMAGE" dir /repo --redact --no-banner --no-color \
  --config /repo/.gitleaks.toml
