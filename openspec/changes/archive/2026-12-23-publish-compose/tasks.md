# Tasks

## 1. Configuration

- [x] 1.1 Write the failing unit tests of `nano init`: generates, saves the options, keeps what exists
- [x] 1.2 Move `scripts/init_env.py` to `nano init`

## 2. Compose file

- [x] 2.1 Write the failing tests: `compose.release.yaml` shares its images with `compose.yaml`, and once embedded has no bind mounts, no builds and no files
- [x] 2.2 Write `compose.release.yaml`, and the script that embeds its `configs`
- [x] 2.3 Write the integration test: publish to a local registry and start from an empty directory

## 3. Delivery

- [x] 3.1 Publish `edge` when merging, and `X.Y.Z` and `latest` with each release

## 4. Documentation

- [x] 4.1 Write the deployment guide. The README takes the installation from it when the release is published
