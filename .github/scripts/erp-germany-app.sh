#!/usr/bin/env bash
# Up to the release v16.64.1-4, the app erp_germany lives in the folder erp_germany of the repository of ERP-Germany,
# which bench get-app cannot fetch. This script copies that folder of a checkout ($1) into a git repository ($2) with one commit per call, so that
# bench get-app installs it from there as from any repository and git pull in apps/erp_germany updates it.
set -euo pipefail
checkout="$1"
target="$2"
mkdir -p "$target"
if [ ! -d "$target/.git" ]; then
  git -C "$target" init --quiet
fi
find "$target" -mindepth 1 -maxdepth 1 ! -name .git -exec rm -rf {} +
cp -r "$checkout/erp_germany/." "$target/"
git -C "$target" add --all
git -C "$target" -c user.name=CI -c user.email=ci@example.invalid commit --quiet --allow-empty \
  -m "erp_germany of $(git -C "$checkout" rev-parse HEAD)"
