# Upgrade without interruptions

## Why

An upgrade from 0.5.0 to 0.6.0 left the chat, the pages, the sign-in and the API without an answer for 81 to 101
seconds, and cut the answers in progress.

## What Changes

- `./queve-nano upgrade` and `start` replace LiteLLM, Keycloak, `nano` and the chat one by one: the new container
  starts next to the old one, which finishes its answers and leaves. If the new one does not work, the old one stays.
- The administration of LiteLLM and Keycloak goes through Caddy, in the same addresses and only on the machine
  itself, because two containers cannot publish the same port.
- Caddy and the chat are only created again when their own configuration changes.
- The chat keeps its streams in Redis, so that both containers can read them. It cuts the answers that it is writing
  when it stops, so the script waits for a moment without any, 5 minutes at most. Caddy opens a connection for each
  request to it, some 1 ms more: with an old one, a message would reach the chat that is leaving.
- Keycloak does not accept connections until it is ready.
- The logs in one place have the name of the service, and not the one of the container, which changes in each upgrade.
- The upgrade test uses the platform during the upgrade.

Issue: #190. Requirement: OPS-04.

## Alternatives

- docker-rollout: another program to install, for what Compose does with `--scale`.
- A second machine, with the entry and the databases in both: no interruption at all, but much more to maintain. This
  change is also its first step.

## Capabilities

### Modified Capabilities

- `deployment`: the upgrade.

## Impact

An upgrade needs 1 GB of memory more while it lasts. A change in the database of `nano` has to work with the previous
version too.
