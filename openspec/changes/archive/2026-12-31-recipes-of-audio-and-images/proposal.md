# Recipes of audio.cpp and stable-diffusion.cpp

## Why

`node engine --from` starts the recipes that somebody publishes, but not the ones of audio.cpp nor of stable-diffusion.cpp. They are the engines for speech, music, transcription and images on old and small GPUs. In the edition 1.0 of the report
that the platform knows, they are 21 of 323.

Besides, a recipe of vLLM can have a second model, the *draft*. Its version was in the recipe, and the engine downloaded the last one: the same address could start something different.

## What Changes

- The recipes of audio.cpp start, if they have the file of options of the engine, in `files`. What the recipe says to write in each request becomes the default.
- The recipes of images of stable-diffusion.cpp start too. The ones of video do not: the engine makes them with an interface of its own, that the platform does not know. They are not in `node recipes`.
- The draft model is always the version of the recipe.

## Decisions

- **The options of the model are read from the file, and the file is not used.** Where it listens, its name and its threads are of the platform. Only the family and the mode are taken, and they are checked: they are written by others.
- **Each engine downloads as it can.** The image of audio.cpp has `curl`. The one of stable-diffusion.cpp has nothing, except its own tool, that also checks the files.
- **What the GPU compiles is kept in the volume of the models**, and not where the recipe says.

## Tested

On an NVIDIA A40, with the files that the platform writes, one after another: a speech in Spanish, its transcription, a song of 20 seconds and an image. The recipes were tested by their authors on other GPUs.
