# Start an engine from a published recipe

## Why

To start a model well on a GPU, an administrator copies a long command: the image, the options, the quantization. Finding the right ones takes days, and others have already done it. There is a report of engines and models, that publishes each
thing that it has tested as a file, `queve-recipe/1`. It is not of any platform.

## What Changes

```bash
./queve-nano node recipes lab-1
./queve-nano node engine lab-1 --from https://recipes.example.org/1.0/recipes/a-gpu/a-model/a-recipe.json
```

- `node recipes` shows the ones for the GPU of that machine, the recommended ones first.
- `--from` takes the engine, the image, the model and its options from a recipe. It shows them, and asks before starting. The name, the price and any other option can still be written, and win.
- It warns, and does not forbid, if the site is not the known one, if the GPU is not the one of the recipe, or if the model brings code of its own.
- `RECIPES_URL`, in `.env`, changes the known site.

## Decisions

- **Any address with HTTPS.** Whoever administers the platform can already start any image. What they need is to know what they start and who publishes it. *Known* only means that there is no warning.
- **Always the same thing.** The image is by digest, and the model by revision. A recipe without them is rejected.
- **What the platform decides is not taken from the recipe**: the name of the model, the key of the engine, the port and the priorities. A recipe could leave the engine without a key.
- **The GPU is asked to the machine**, with `nvidia-smi` in a container of the image that its agent already has. Nothing else in the platform knows it.
- **Similar GPUs**: if there is no recipe for that one, the ones of the same generation (compute capability) that fit in its memory.
- **The files for llama.cpp are downloaded before it starts**, with `curl`, that its image has. Its own option for a repository cannot choose a revision, and a model can have more files: to see images, or to go faster. If the recipe has the sum of a file, it is checked.

- **Nothing is added to the options of the recipe.** For llama.cpp the platform asks for 8 requests at the same time, which divide the length of the conversations: with a recipe that does not say how many, each one would be 8 times shorter than what was tested.

It also corrects that the longest conversation of a model of a managed node was empty for the users: the model was published before its engine had loaded it, and nobody asked again.

## Not yet

- The recipes for stable-diffusion.cpp and audio.cpp: here each one starts in its own way.
- Saying that there is a newer recipe than the one that is running.

## Discarded

- **A list of trusted sites that has to be written first**: it only adds a step, because the administrator that writes it is the same one.
- **Forbidding another GPU**: it can be almost the same one.
