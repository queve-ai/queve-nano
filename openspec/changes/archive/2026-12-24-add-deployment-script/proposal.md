# A script to deploy and operate, and the chat is optional

## Why

Installing and upgrading take a long `docker run` command and another of Compose, which gets
its file from a registry: nobody can read or adjust it, and it needs a very recent version.
An organization that only wants the API has to run the chat anyway.

## What Changes

- A Bash script, `queve-nano`, installs, starts, stops, upgrades and removes the platform.
- The Compose file is in the directory of the deployment, in one piece. It comes in the image,
  so that both are always of the same version. It is no longer published as an OCI artifact.
- `install --without-chat` leaves the chat out. Without it, the first page is the one of the
  projects.
- Each GitHub release has its script and links to its documentation.

Requirements: NFR-13, OPS-06. Issues: #81, #80, #69.

## Capabilities

### Modified Capabilities

- `deployment`: the script, the Compose file and the optional chat.

## Impact

- 0.2.0 upgrades with the script, and keeps its configuration, its data and the chat.
- Compose 2.24 is enough, instead of 2.34.
