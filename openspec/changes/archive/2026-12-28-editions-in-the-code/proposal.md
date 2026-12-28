# Editions in the code too

## Why

The documentation, the installer and `.env` speak of editions: Models API, Web admin and AI services. The code called the same thing layers, so whoever read it, or made a fork, had to
translate one word into the other. This code is meant to be read and adapted by administrators.

Issue: #232.

## What Changes

- `layers/models`, `layers/web` and `layers/services` are `editions/models-api`, `editions/web-admin` and `editions/ai-services`, the names that `EDITION` already had.
- What is inside an edition is a module, as in the documentation: `layer.json` is `module.json`.
- In an installation, the directory `layers` is `editions`. An upgrade from 0.8 writes the new one, and removes from the old one only what the platform had written.
- The script restores the copies of 0.8, that have `layers`. The test of the upgrade now also goes back to the previous release.
- The place where a module adds its own hook to LiteLLM, `layer.py`, is `extension.py`.

Discarded: keeping `layers` only in the installations. It would save the clean-up, and leave the old word in what an administrator sees most.

## Impact

Who made a fork, or a `compose.override.yaml` that names a file of `layers`, has to change its paths. The names of the services, the options and the data do not change.
