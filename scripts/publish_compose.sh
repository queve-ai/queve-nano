#!/usr/bin/env bash
# Publish compose.release.yaml, with the images of a release, in one or more addresses:
#
#   scripts/publish_compose.sh 0.2.0 docker.io/queveai/queve-nano-compose:0.2.0
set -euo pipefail
release=$1
shift

directory=$(mktemp -d)
trap 'rm -r "$directory"' EXIT
"$(dirname "$0")/embed_configs.py" "$release" > "$directory/release.yaml"
# Compose only publishes a valid configuration. Its values are not in what it uploads.
docker run --rm --user "$(id -u):$(id -g)" --volume "$directory:/config" --workdir /config \
  "queveai/queve-nano:$release" init > /dev/null
for address in "$@"; do
  docker compose --env-file "$directory/.env" --file "$directory/release.yaml" \
    publish --yes "$address"
done
