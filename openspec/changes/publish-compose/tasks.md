# Tasks

## 1. Configuration

- [ ] 1.1 Write the failing unit tests of `nano init`: generates, saves the options, keeps what exists
- [ ] 1.2 Move `scripts/init_env.py` to `nano init`

## 2. Compose file

- [ ] 2.1 Write the failing test that the publishable file has no bind mounts, no builds and no files
- [ ] 2.2 Replace the bind mounts with `configs`, and write the script that embeds them
- [ ] 2.3 Write the integration test: publish to a local registry and start from an empty directory

## 3. Delivery

- [ ] 3.1 Publish `edge` when merging, and `X.Y.Z` and `latest` with each release

## 4. Documentation

- [ ] 4.1 Rewrite the installation and the upgrade in the README
