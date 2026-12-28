# Directories of the layers

## Why

Second step of [three layers](../2026-12-28-three-layers/proposal.md): to take a layer to another project, or to leave one out, its files
have to be together. They were by component, in `config`, `engines` and `src`.

## What Changes

- Each file is in the directory of its layer: `models`, with `batches`, `nodes`, `monitoring` and `engines`; `web`;
  `services/chat`; and `install`.
- The own code is in one package for each part, in place of only one: `nano` is the base, and `nano_batches`, `nano_nodes`,
  `nano_web` and `nano_install` use it.

Nothing changes for who installs it: the Compose file of the release is the same as before, except two comments.

Out of scope: a Compose file for each layer, which is the next change. Until then, `nano` still joins all the parts, in
`__main__.py`, `web.py` and `metrics.py`.

## Impact

Almost every path of the repository. A correction of `main` that has to go to the branch 0.7.x has other paths there.
