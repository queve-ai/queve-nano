# Engines of images and speech in the managed nodes

## Why

A batch can ask for images and speech, but no node can make them: vLLM-Omni, the engine that the study of the models used,
does not start with the recipe of vLLM, because it has no priorities. And the price of a node is only by token, so an image
would be free.

## What Changes

- A recipe for vLLM-Omni, and `vllm-omni` in `node engine`.
- `--image-price` and `--character-price` in `node engine` and `node approve`.
- `node remove` says that the downloaded models are still on the machine.

## Impact

- Specs: `engine-recipes`, `nodes`.
- Code: the prices of the nodes, and the list of engines.
