#!/bin/sh
# Pretend deploy. Prints what it would do and does nothing.
set -eu
target="${1:?usage: deploy.sh staging|production}"
echo "would deploy to ${target}"
