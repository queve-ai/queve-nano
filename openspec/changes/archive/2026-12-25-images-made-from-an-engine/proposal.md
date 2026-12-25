## Why

Some GPUs need an image that somebody makes from the one of an engine: for an old GPU, or for a
model that the engine does not have yet. Two things failed with them on real machines. An image
that starts in its own way did not receive the model. And with an image that declares a volume,
the second change of options was rejected by the filter of the node, because Docker makes that
volume without the label of the platform. In both cases the list of nodes only said that there was no
engine, and the reason was in Komodo.

## What Changes

- The recipe of vLLM says how to start it.
- A deployment does not use again the volumes that the image declares. What an engine keeps
  between deployments is in the volumes of the recipe.

- `node engine --env` gives variables to the engine: some of those images change with them.
- The engines can lock memory. Without it, an engine that keeps a part of the model in the memory of the
  machine read it from the disk, and was several times slower.
- `node logs` shows what the engine of a managed node says, and the list says `starting` when an
  engine has been chosen and does not answer yet. It no longer shows the models of the previous one.

## Impact

- Specs: `nodes`.
- Code: `engines/vllm/compose.yaml` and one option of the deployment. About 40 lines for
  `node logs` and `--env`: Komodo already has the messages.
