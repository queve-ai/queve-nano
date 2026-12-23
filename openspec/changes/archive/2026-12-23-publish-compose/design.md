# Design

## Context

`docker compose publish` uploads a Compose file to a registry, and
`docker compose --file oci://… up` starts it. This was tried with Compose 5.8:

- a Compose file with bind mounts, or with services that are only built, cannot be
  published;
- a `configs` entry that reads a file is published without any error, but fails to
  start on another machine, because the file is not in the artifact;
- a `configs` entry with inline `content` works, with variables replaced;
- variables are read from the `.env` file of the directory where the command runs.

## Goals / Non-Goals

- Goal: install and upgrade a release with Docker as the only requirement.
- Non-goal: to hide Compose. The configuration is a normal `.env` file, and every
  Compose command works.

## Decisions

- **A Compose file only for publishing, `compose.release.yaml`.** The development one
  builds the image, mounts files of the repository and includes a test model and a
  test identity provider. In a deployment, the last two are only for the trial. One
  file for both would need overrides that make each of them harder to read.
- **The configuration of the services is shared, and embedded when publishing.** The
  realm or the Caddyfile inside the YAML would be hard to read and review.
  `compose.release.yaml` uses `configs` that point to the same files in `config/` as
  development, and a script replaces each one with its content, escaping `$`.
- **The configuration is an `.env` file in a directory that the person chooses.**
  It is what Compose reads by default, it is easy to back up, and it survives
  upgrades. A volume would hide it, and Compose cannot take variables from there.
- **`nano init` runs from the image** (`docker run --volume "$PWD:/config" …`), so
  nothing is installed on the machine. It has options for scripts, and never
  overwrites a value.
- **A local `compose.yaml` that only includes the published one**, so that every
  command is a plain `docker compose …` in that directory. `nano init` writes it, and
  an upgrade changes the version in it. Naming the published file in the variable
  `COMPOSE_FILE` was simpler, but then `docker compose exec` fails.
- **A trial by default.** Somebody who wants to see the platform does not have an
  identity provider at hand. It has test people, so it only listens on the machine.
- **Compose refuses to start without the configuration**, naming the command to run.
- **A separate repository on Docker Hub.** The same tag cannot be an image and a
  Compose file, and people expect `queve-nano:0.2.0` to be the image.
- **The published file names the image of `nano` by its version**, not by `latest`,
  so that the same artifact always starts the same thing.

## Risks / Trade-offs

- A variable given only in the command line of `up` is not saved. The guide says to
  change the `.env` file instead.
- The data created on the first start (the realm, the databases) does not change
  with the `.env` file. The guide lists which options can change later.
- Two Compose files can drift apart. A test checks that the services they share use the
  same images, and the integration tests also start the published one.
- Compose cannot write embedded files in a read-only container, so LiteLLM is not
  read-only in a deployment. It still has no capabilities.
