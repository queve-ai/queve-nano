# Publish the Compose file on Docker Hub

## Why

Deploying needs a clone of the repository, although a deployment only uses the
Compose file, its configuration and the images. Docker Compose can start an
application straight from a registry, so a release can be deployed with two
commands and upgraded by changing a number.

## What Changes

- Every release publishes its Compose file on Docker Hub, as an OCI artifact, next
  to the images. The current `main` is published as `edge`.
- `nano init` creates the configuration in a directory of the machine: it generates
  the secrets and saves the options, such as the base URL. It replaces
  `scripts/init_env.py`.
- Starting, stopping and upgrading read that directory. An upgrade never changes a
  value that already exists.
- A new Compose file, `compose.release.yaml`, is only for publishing. `compose.yaml`
  stays as the development environment.

Requirement: NFR-13. Also NFR-03 and NFR-12.

Without options, the result is a trial on the machine itself, with two test people
and a small model. With the identity provider of the organization there is neither.

Out of scope: a web page to configure the platform, and changing the realm of Keycloak
after the first start.

## Capabilities

### New Capabilities

- `deployment`: how a release is installed, configured and upgraded.

### Modified Capabilities

- `development-environment`: the secrets are generated with `nano init`.

## Impact

- `compose.release.yaml`, the delivery workflow and the installation in the README.
- A second repository on Docker Hub, `queveai/queve-nano-compose`.
- Docker Compose 2.34 or newer on the machines that deploy from Docker Hub.
