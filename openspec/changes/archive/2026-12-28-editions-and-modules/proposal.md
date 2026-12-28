# Editions and modules

## Why

The three layers are how the code is organized. For whoever installs the platform, *layer* does not say what they get, and each
one was an option of its own: `WEB=yes` and `CHAT=yes`. So it was possible to ask for something that does not exist, such as the
chat without the web.

## What Changes

- The administrator chooses an **edition**, with one option: `models-api`, `web-admin` or `ai-services`. Each one has what the
  previous one has.
- Each edition has **optional modules**: the batches, the nodes and the monitoring, from the first one; and the chat, in the last
  one, that will have other services.
- `WEB` disappears. A module of a larger edition does nothing, so going to a smaller one and back does not lose the choices.
- Deleting all the data also deletes what is kept from the parts that are not chosen at that moment. It said that it had, and the
  conversations stayed.

The names of the editions are of the maintainer (2026-12-28). *Deployment* was discarded, because it already says if it is a trial
or for production. **Layer** is still the word in the code and for developers: see the
[design of the layers](../2026-12-28-three-layers/design.md).

## Impact

The declarations of the layers, the installer, the script and the guides. No version with `WEB` has been published.
