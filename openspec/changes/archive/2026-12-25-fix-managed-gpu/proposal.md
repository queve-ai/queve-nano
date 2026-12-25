# Managed nodes on a real GPU

## Why

On a machine with a GPU, a managed node did not start its engine: the recipe asks for the runtime of
NVIDIA, which is not always in the configuration of Docker. Besides, changing the engine left the node
out of service while its machine downloaded the image, and after stopping and starting it, the platform
sent it requests before it was ready.

## What Changes

- The engine of a managed node asks Docker for the GPU, and the filter only allows that device.
- The new engine replaces the old one, that went on and kept the GPU.
- The machine downloads the image before the node is paused.
- The platform forgets the engine that it stops.

Issue: #112.

## Capabilities

### Modified Capabilities

- `nodes`: managed nodes.

## Impact

None for the released versions: they do not have managed nodes.
