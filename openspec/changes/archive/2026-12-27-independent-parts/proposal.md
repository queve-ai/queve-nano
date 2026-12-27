# Independent parts

## Why

Who only wants to serve models does not need single sign-on, but the batches and the nodes could not work without it: the
client of LiteLLM was in the same file as the one of Keycloak, and the worker of the batches also checked the people and the
nodes.

This is the first step of [three layers](https://github.com/queve-ai/queve-nano/issues/218): models, web and services, one
on top of the other. The maintainer chose one repository with a directory for each layer. Discarded:

- **Only more options**, as `CHAT=no`: what runs is less, but whoever makes a fork has to keep everything.
- **Three products or three repositories**: the installation, the copies and the upgrades would be written three times.

## What Changes

- The client of LiteLLM has its own module, and the worker does not know what else is checked in its process.
- A test says which part each module is of, and rejects an import between parts.

Out of scope: what the platform does, its services and its installation do not change. They come in the next steps.

## Impact

`src/nano`, and where Renovate looks for the version of llama.cpp.
