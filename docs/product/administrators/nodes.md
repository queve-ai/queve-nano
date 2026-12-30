# Nodes

A node is another machine, with Linux, that lends its GPU to the platform. **It does not open any port**: it
connects to the platform, by HTTPS, and the requests arrive through that connection.

This page is for the administrator, who adds the node together with **the owner of the machine**: the person who lends it, and who
can run commands on it. The owner has their own page, [Lend your GPU](../users/lend-your-gpu.md), with what they give,
how they join and how they leave. When the node works, go on with [Look after the nodes](look-after-nodes.md).

There are two ways to add one:

| | [Managed from the platform](#managed-from-the-platform) | [With the engine of its owner](#with-the-engine-of-its-owner) |
|---|---|---|
| Who chooses the engine and the model | The administrator of the platform | The owner of the machine |
| What its machine needs | Linux, Docker with Compose 2.23.1 or later, and for a GPU the [NVIDIA Container Toolkit][toolkit], installed | Linux, Docker, and an engine that is running |
| What the platform can do on the machine | Run any program, in containers without access to the files of the machine | Only talk to the engine |

## Who does what

These are the steps for the two ways. Below, each way has the same ones, with their commands:

| Step | The owner of the machine | The administrator |
|---|---|---|
| 1. Agree | Reads [what they give](../users/lend-your-gpu.md#what-you-give), and decides if they start the engine or leave it to the platform | Sends them that page, and decides if the machine can see the requests of users |
| 2. Prepare | Installs [what the machine needs](../users/lend-your-gpu.md#before-you-start), which a script checks, and starts the engine if it is theirs | Chooses a name that will not change |
| 3. Create | | `node add`, and sends the command by a private channel: it has a password |
| 4. Join | Runs the command | Sees it in `node list` |
| 5. Publish | | `node approve`, or `node engine` if it is managed |
| 6. Check | | Asks the model something, and looks at `node list` |

## Managed from the platform

[Komodo](https://komo.do) starts on the machine the engine that an administrator chooses.

> [!WARNING]
> **Whoever administers the platform, or enters in it, can run any program on that machine**, in
> containers. They can use its GPU, its memory, its disk and its network. Use this only with
> machines of your organization, and tell it to their owners. For the others, use the engine of its
> owner.

The owner of the machine runs one command, once. The administrator does everything else, in the directory of the platform:

1. **Agree: both.** The administrator sends the owner the page [Lend your GPU](../users/lend-your-gpu.md). Its part [If you leave
    it to the platform](../users/lend-your-gpu.md#if-you-leave-it-to-the-platform) says what can be done on their machine.

2. **Prepare: the owner, on their machine.** They install Docker and, for a GPU, the NVIDIA Container Toolkit, as in [Before you
    start](../users/lend-your-gpu.md#before-you-start).

3. **Create: the administrator, on the platform.** Choose a name for the node, here `lab-1`:

    ```bash
    ./queve-nano node add lab-1 --managed
    ```

    It does not change anything on the machine yet. It shows a long command, that starts with `docker compose`. Send it complete to the
    owner, by a private channel, because it has a password.

4. **Join: the owner, on their machine.** They run the command that they have received, **before a day passes**, and tell the
    administrator. They have finished.

5. **Publish: the administrator, on the platform.** Look at whether the machine has joined:

    ```bash
    ./queve-nano node list
    ```

    ```text
    lab-1  without engine  -
    ```

    If it says `machine not connected`, the owner has not run the command yet, or it could not connect. With `without engine`, choose [an
    engine](engines.md) and a model. This one starts [vLLM](https://vllm.ai), with a language model:

    ```bash
    ./queve-nano node engine lab-1 vllm --model Qwen/Qwen3-8B --name qwen3-8b \
      --args "--max-model-len 32768"
    ```

    The machine downloads the engine and the model, which can take a while. Nobody has to approve it. To choose what users pay for
    it, add [its price](#the-price-of-a-model).

6. **Check: the administrator, on the platform.** When `./queve-nano node list` says `ready`, users can use the model:

    ```text
    lab-1  ready  vLLM  qwen3-8b (32768 tokens): as qwen3-8b
    ```

### Options, and changes

- To **change the engine or the model**, run `node engine` again: see [Update a model](#update-a-model).
- The models of [images, audio and video](images-and-audio.md) need another engine, or another price.
- `--args` are [the options of the engine](engines.md#the-options-of-each-engine), as its authors document them. If it is only one
  option, write `--args=--option`, with an equals sign.
  `--image` uses another image, for the models that need a special one. `--hf-token` asks for a
  token, for the models that need permission.
- `--gpus 0,1` uses only those GPUs of the machine, with the numbers of `nvidia-smi`. Without it, the engine
  takes all of them. To divide a model among several, `--args` also needs the option of [its
  engine](engines.md#options-for-the-size-of-the-gpu).
- `--weights models` uses the models that the machine already has, and downloads nothing. Its owner has to
  [lend them](../users/lend-your-gpu.md#models-that-you-already-have) first, with that name. If the engine does not
  find one by its name, `--model` can be its path, below `/root/.cache/huggingface/hub`. Use the path also if the engine starts again and again with
  `IncompleteSnapshotError`, because the machine does not have all the files of the model, only the ones that the engine needs:
  `--model /root/.cache/huggingface/hub/models--ORGANIZATION--NAME/snapshots/REVISION`.
- An image that is only on the machine also works with `--image`: it is not downloaded if it is there.
- `--env NAME=value` gives a variable to the engine, for what does not have an option. It can be repeated.
- `--no-gpu` is for a machine without a GPU, with `llama-cpp`.
- `./queve-nano node stop lab-1` waits for its answers and stops the engine, which frees the GPU.
  `./queve-nano node start lab-1` starts it again.
- The engine does not open any port, not even on the machine itself. Only the tunnel reaches it.
- The machine has to reach the platform at its `BASE_URL`: a trial on `127.0.0.1` cannot have
  managed nodes.

### Start it from a recipe

Finding the options with which a model works well on a GPU takes time. Others publish the ones that they have tested, as *recipes*: files that say the engine, its image, the model and its options. In place of copying a long command, give the address of one:

```bash
./queve-nano node engine lab-1 --from https://recipes.example.org/1.0/recipes/a-gpu/a-model/a-recipe.json
```

It shows what it is going to start, and asks. **Read it: it is a program of others that is going to run on that machine.** It warns you:

| If | Because |
|---|---|
| You do not have that site as the known one | Nobody has checked who publishes it. The recipe only says a name |
| The GPU is not the one of the recipe | It may not fit, or not start. If it is almost the same one, it can work |
| The model brings code of its own | That code runs on the machine |

To see the ones for the GPU of a machine, the recommended ones first:

```bash
./queve-nano node recipes lab-1
```

- **The name, the price and the rest are yours**: add `--name`, [`--input-price`](#the-price-of-a-model) or any other option to the command, and it wins over the recipe.
- With `--args`, you add options to the ones of the recipe. The last one wins.
- `--yes` does not ask, for a script.
- The same address always starts the same thing: the image and the model never change.
- The known site is `https://queve-ai.github.io/engines-models/`. To have another one, write its address in `.env`, in `RECIPES_URL`, and run `./queve-nano start`.
- There can be recipes for vLLM, vLLM-Omni, SGLang and llama.cpp. For the other engines, use the commands of [images, audio and video](images-and-audio.md).

### Update a model

To update a model, or its engine, is to stop one and start another. It needs two things on the disk of the machine: the **image**, that is the program, and the **weights**, that are the model.

**If you have another free GPU, nobody notices it.** Start the new one in another node, and then change the alias: see [Replace a model](models.md#replace-and-retire-a-model).

**If you only have that GPU, there is a cut.** Run `node engine` again, with the new model or the new image. This is what happens:

| Step | Does the previous model answer? |
|---|---|
| 1. The machine downloads the image, if it does not have it | ✅ |
| 2. It downloads the weights, if it does not have them | ✅ |
| 3. The answers in progress end, 10 minutes at most | ✅ those ones, and no new requests |
| 4. The previous engine stops, and the new one starts | ❌ |
| 5. It loads the weights in the GPU | ❌ |

The cut is from some seconds, with a small model, to several minutes, with a large one. Do it when few people use it.

**If a download fails, nothing changes**: the previous model goes on, and the command says why. To cancel it, press Ctrl+C: closing the terminal does not stop it, and the change is made when the download ends. The machine needs room on its disk for both.

**Only one command at a time changes a node.** Another one ends at once and says it, also if the terminal of the first one was closed. To cancel that one: `docker compose restart nodes`. The engines go on.

With stable-diffusion.cpp and audio.cpp, the weights are downloaded in step 4, so the cut is longer the first time. `./queve-nano node list` says `starting` until it ends.

**To go back**, repeat the command of before. It downloads nothing, because the previous image and weights stay on the disk. So write down the command that works, with its version of the image.

**If the new model has another name, whoever asks for the previous one receives a 400**, as soon as the previous engine stops. To avoid it, ask always for [an alias](models.md#aliases-by-use), and change where it points.

**Nobody deletes what is no longer used.** On the machine, with the image of its engine, this shows what each model takes in the node `lab-1`, with vLLM, vLLM-Omni or SGLang:

```bash
image=$(docker ps --filter name=queve-nano-lab-1- --format '{{.Image}}' | grep -v chisel)
docker run --rm -v queve-nano-lab-1_models:/root/.cache/huggingface --entrypoint hf "$image" cache ls
```

And this deletes one that you are not going to use:

```bash
docker run --rm -v queve-nano-lab-1_models:/root/.cache/huggingface --entrypoint hf "$image" cache rm model/OWNER/NAME --yes
```

With llama.cpp, look for its files and delete the ones that you do not want:

```bash
docker run --rm -v queve-nano-lab-1_models:/models alpine find /models -name '*.gguf' -exec ls -lhL {} +
```

The images are deleted with `docker images` and `docker rmi`.

### Several models on one machine

Add another node on the same machine. Its owner does not have to run anything:

```bash
./queve-nano node add lab-1-documents --on lab-1
./queve-nano node engine lab-1-documents llama-cpp --model owner/model-GGUF:Q4_K_M --name documents
```

Each one is stopped, changed and removed alone. If the machine has several GPUs, `--gpus` gives different ones
to each node, and then they do not disturb each other.

On the same GPU, the platform does not share out the memory: you decide it with `--args`.

- In vLLM, `--gpu-memory-utilization` is the part of the **whole** GPU for that engine; in [SGLang](https://www.sglang.io),
  `--mem-fraction-static`. Set it in all of them, and leave at least a tenth free.
- [llama.cpp](https://github.com/ggml-org/llama.cpp) takes what its context, its requests and its layers need, and does not have a limit.
  Start it first.
- Start them one at a time, and wait until each one is `ready`. If two start together, each one counts
  as free the memory that the other is about to take.
- They also share the speed of the GPU: each one is slower while the others work.

### If it does not start

The list says `starting` for too long. Look at what the engine says:

```bash
./queve-nano node logs lab-1
```

A large model can take ten minutes, and more if the machine has to download it: while it loads, the
messages change. If the same ones appear again and again, the engine ends and starts again.

The usual reasons are [an option](engines.md#the-options-of-each-engine) that this version of the engine does not have, or a model that does not
fit in the memory of the GPU. Correct it with another `node engine`.

> [!NOTE]
> The [language models](language-models.md) and the ones of [images, audio and video](images-and-audio.md) that are tested have the options that work on some GPUs. Machines with several GPUs
> are tested too, with a model on two of them and with two nodes on different ones. So is a machine with arm64.

### What protects the machine

The agent of Komodo does not reach the Docker of the machine directly.
[Sockguard](https://getsockguard.com), which also runs on the machine, checks each order before, and
rejects:

- containers with privileges, with folders or disks of the machine, or in its network;
- opening ports;
- seeing or touching the containers, the volumes and the networks that the platform has not created.

It is one more barrier, and not a guarantee: a failure in Sockguard, in Docker or in the kernel of
the machine could open it. The list is in
[`managed-node.yaml`](https://github.com/queve-ai/queve-nano/blob/main/editions/models-api/nodes/sockguard/managed-node.yaml).

What the command of the owner leaves on the machine does not name any model or
engine:

| | Who changes it |
|---|---|
| Models, engines, their versions and their options | An administrator, with `node engine` |
| The agent of Komodo | The platform, some minutes after an upgrade, or `node update` |
| The filter and its rules | Only the owner, with a new command |

The filter is what protects the machine, so the platform cannot change it. A new command would be
needed only for what it rejects today, such as a GPU that is not from NVIDIA, or for a new version of
the filter.

## With the engine of its owner

The owner chooses the model and looks after its engine. The administrator only decides if users can use it:

1. **Agree: both.** The administrator sends the owner the page [Lend your GPU](../users/lend-your-gpu.md), and asks them for the
    address and the key of their engine.

2. **Prepare: the owner, on their machine.** They install Docker and start any engine with the API of OpenAI, for example with one of the
    [recipes](engines.md#on-another-machine) and `ENGINE_BIND=127.0.0.1`. It has to listen only on the machine itself.

3. **Create: the administrator, on the platform.** Choose a name for the node, here `physics-1`:

    ```bash
    ./queve-nano node add physics-1 --engine 127.0.0.1:8000 --engine-key
    ```

    `--engine` is the address of the engine, seen from its machine. With `--engine-key` it asks for
    the `ENGINE_API_KEY` of the engine: leave it out if there is none.

    It shows a command, that starts with `docker run`. Send it complete to the owner, by a private channel, because it has a password.

4. **Join: the owner, on their machine.** They run the command that they have received, and tell the administrator. It starts a container
    without privileges, that connects their engine.

5. **Publish: the administrator, on the platform.** In some seconds, `./queve-nano node list` shows the engine and its models:

    ```text
    physics-1  ready  vLLM  qwen3-8b (40960 tokens): to approve
    ```

    Approve each model, so that users can use it:

    ```bash
    ./queve-nano node approve physics-1 --name qwen3-8b --input-price 0.2 --output-price 0.6
    ```

6. **Check: the administrator, on the platform.** `./queve-nano node list` now says `as qwen3-8b`, which is the name for users.

> [!IMPORTANT]
> The owner of the machine can see the requests that arrive at it. Approve only models of machines
> that you trust with that content.

- **Several nodes can have the same model**: approve it in each one with the same name, and the
  requests are shared among them. Check that it is really the same model.
- `--model` chooses one, if the node has several. `--parallel` is the number of requests that it
  receives at the same time.
- An approved model is one more [model](models.md) of [LiteLLM](https://www.litellm.ai), where you can give access to it or
  change its price.

## The price of a model

It is what each request takes from the budget of a user or of a project, in credits. The administrator chooses it when the model is
published, with the same options in `node engine` and in `node approve`:

- `--input-price`: a million tokens that the model reads, which are the ones of the question.
- `--output-price`: a million tokens that the model writes, which are the ones of the answer.

If you do not write them, the platform chooses the price:

| Is there already a model with that name in the platform? | Its price |
|---|---|
| Yes, for example in another node | The same as that one, so that users pay the same wherever it runs |
| No | 1 credit for a million tokens that it reads, and 2 for a million that it writes |

The models of images, audio and video have [other options](images-and-audio.md), because they are not paid by token. To change the price
later, do it in [LiteLLM](models.md).

## If it does not connect

For a node with the engine of its owner, ask the owner for what `docker logs queve-nano-physics-1` says on their machine:

| It says | Why |
|---|---|
| `Authentication failed` | The password is not the last one: `node renew` |
| `bad handshake` | A proxy in the middle does not allow WebSocket |
| `Invalid fingerprint` | It is not talking to this platform, or its `.env` is not the same one |
| `Connected`, and the list says `never connected` | The engine does not answer in the address of `--engine`, or its key is wrong |

[toolkit]: https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html
