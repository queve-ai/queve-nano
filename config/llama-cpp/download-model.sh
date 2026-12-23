#!/bin/sh
# Download MODEL_URL to MODEL_PATH, unless it is there, and check MODEL_SHA256.
set -eu

check() { echo "$MODEL_SHA256  $1" | sha256sum --check --status; }

if [ -f "$MODEL_PATH" ] && check "$MODEL_PATH"; then
  echo "Model already downloaded."
  exit 0
fi
partial="$MODEL_PATH.partial"
curl --fail --location --silent --show-error --retry 5 --retry-all-errors \
  --output "$partial" "$MODEL_URL"
if ! check "$partial"; then
  rm -f "$partial"
  echo "The checksum of the model does not match." >&2
  exit 1
fi
mv "$partial" "$MODEL_PATH"
echo "Model downloaded."
