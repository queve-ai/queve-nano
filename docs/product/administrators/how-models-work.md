# From a GPU to a model for users

This page explains what an administrator has to do so that users can use a model, and which page has each step.

## Three words

- **A model** is what answers: a set of files, that are usually downloaded from [Hugging Face](https://huggingface.co). It
  has to fit in the memory of the GPU.
- **An engine** is the program that loads a model in a GPU and answers the requests, such as [vLLM](https://vllm.ai). Each
  engine runs one model. You do not need to install it: it runs in a container.
- **A node** is another machine that lends its GPU to the platform. If the only GPU is in the machine of the platform, you do
  not need any.

Users see none of this. They only see the name that the administrator gives to the model, and the platform sends each request to an
engine that has it:

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 700, "rankSpacing": 40, "padding": 10}}}%%
flowchart LR
    user["A user asks for<br><b>qwen3-8b</b>"] --> platform["<b>The platform</b><br>checks the key<br>and the budget"]
    platform --> local["<b>Its own machine</b><br>an engine with qwen3-8b"]
    platform --> node["<b>A node</b><br>another engine with qwen3-8b"]
```

## Where the model runs

There are five ways to have a model, and one platform can use all of them at the same time:

| Where it runs | What the administrator does | When users can use it |
|---|---|---|
| **In the machine of the platform**, with or without a GPU | Writes `ENGINE` and `MODEL` [in `.env`](engines.md#on-the-machine-of-the-platform) | When the engine has loaded it |
| **In another machine of your organization**, that the platform manages | Adds a [managed node](nodes.md#managed-from-the-platform), and chooses its engine and its model with a command | When the engine has loaded it |
| **In the machine of somebody who starts their own engine** | Adds a [node with the engine of its owner](nodes.md#with-the-engine-of-its-owner) | When the administrator approves it |
| **In an engine that the platform reaches by the network, or in an external provider** | [Adds it in LiteLLM](models.md#add-a-model), with its address and its key | At once |
| **In another queve-nano**, such as the one of your organization | [Connects to it](models.md#use-the-models-of-another-platform), with a command and a key | At once |

If you are not sure, use a managed node for each machine with a GPU: everything is done from the platform, and its owner only runs
one command.

## The steps

1. **Choose the model.** [Our report](https://queve-ai.github.io/engines-models/latest/) says which one is best for each use and each GPU. These pages explain how to choose and start it: [Language
   models](language-models.md), [Images, audio and video](images-and-audio.md), and [Models for one task](one-task-models.md).
2. **Start it**, in one of the five ways of the table. For another machine, the page is [Nodes](nodes.md).
3. **Look at its price and its name** in [Manage the models](models.md). There you can also give it an alias, to replace it later without
   anybody noticing.
4. **Decide who can use it**, in the [projects](projects.md), or [in LiteLLM](projects-in-litellm.md) with the Models API
   Edition.

Later, you may also need:

- [Look after the nodes](look-after-nodes.md): pauses, hours, and which projects use each one.
- [Batches](batches.md): when the requests that can wait are attended.
- [Engines](engines.md): which ones there are, all their options, and how to start one by hand.
