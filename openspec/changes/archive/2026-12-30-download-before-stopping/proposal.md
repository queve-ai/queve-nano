# Download the model before stopping the previous one

## Why

To change the model of a node, the platform downloads the image of the new engine while the previous one still answers. But the model was downloaded by the new engine itself, when the previous one had already stopped. With a large model that is most of the cut: almost 8 minutes,
measured on a real node. And if the download failed, the node was left without any model.

## What Changes

- `node engine` also downloads the model before it stops the previous engine.
- **If the download fails, nothing changes**: the previous model goes on, and the command says what happened.

## Decisions

- **With the image of the new engine, that has what it needs to download**, and in the volume of the node. So the engine finds it as if it had downloaded it itself.
- **Only if the node is serving something.** If it is empty there is no cut to avoid, and the engine downloads as always.
- **vLLM, vLLM-Omni, SGLang and llama.cpp.** stable-diffusion.cpp and audio.cpp download in their own way, at the start, as until now.
- **It needs room for both models**, as before: nobody deletes the previous one.

## Discarded

- **Starting the new engine at the same time as the previous one**: both do not fit in the GPU.
- **Going on if the download fails**: the engine would fail too, with the previous one already stopped. To force it, stop the node first.
