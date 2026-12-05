#!/bin/sh
# Fetch opentensor/bittensor-subnet-template (MIT) at the pinned commit into ./.src. Nothing from it is vendored in this repo.
set -e
cd "$(dirname "$0")"
PIN=539b77c30d60dea236ab1c48a3bde7f495caf516
[ -d .src/.git ] || git clone -q https://github.com/opentensor/bittensor-subnet-template .src
git -C .src fetch -q origin "$PIN" 2>/dev/null || true
git -C .src checkout -q "$PIN"
echo "subnet template at $(git -C .src rev-parse --short HEAD)"
