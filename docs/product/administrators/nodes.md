# Nodes

> [!NOTE]
> In the `main` branch, this page may describe changes that are not released yet. The
> [README](../../../README.md) links to the documentation of the latest release.

**It needs `NODES=yes`** in `.env`: see [the modules](editions.md#the-optional-modules).

A node is another machine that lends its engine to the platform. **It does not open any port**: it
connects to the platform, by HTTPS, and the requests arrive through that connection.

This page is for the administrator. Send its owner the [guide for owners of a
node](../node-owners/README.md), with what they give, how they join and how they leave.

There are two ways to add one:

| | With the engine of its owner | Managed from the platform |
|---|---|---|
| Who chooses the engine and the model | The owner of the machine | The administrator of the platform |
| What its machine needs | Docker, and an engine that is running | Docker with Compose 2.23.1 or later, and for a GPU the [NVIDIA Container Toolkit][toolkit], installed |
| What the platform can do on the machine | Only talk to the engine | Run any program, in containers without access to the files of the machine |

[toolkit]: https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html

## The life of a node

```mermaid
stateDiagram-v2
    direction LR
    [*] --> Waiting: node add
    Waiting --> Ready: the machine runs the command
    Ready --> InUse: node approve, or node engine
    InUse --> Paused: node pause, or node stop
    Paused --> InUse: node resume, or node start
    InUse --> Away: it stops answering
    Away --> InUse: it answers again
    InUse --> [*]: node remove
    Paused --> [*]: node remove
    Away --> [*]: node remove
```

| State | What `node list` says | What people notice | Who does the next step |
|---|---|---|---|
| **Waiting** | `never connected`, or `machine not connected` if it is managed | Nothing | The owner runs the command on the machine |
| **Ready**, without approval | `ready` and `to approve`, or `without engine` if it is managed | Nothing: its models cannot be used | The administrator approves a model, or chooses the engine |
| **In use** | `ready` and `as` the name for people | They can use the model | Nobody |
| **Away** | `away`, `starting` or `machine not connected` | The other nodes with the model attend. If there are none, `Model is blocked` | Nobody: it comes back by itself |
| **Paused** | `paused`, and the state of the machine | The same as away, but no answer is cut | The administrator resumes it or removes it |

What happens by itself, and what does not:

- **It joins again by itself** after a cut or a restart of the machine, with the same command and
  the same password. Nobody has to approve it again.
- **A pause lasts until somebody ends it**, also if the machine is restarted.
- **A new model in the engine of its owner has to be approved.** If the engine leaves one that was
  approved, people stop seeing it, and the list says `not in the node`.
- **The approval is for a name.** The platform cannot check that an owner has not changed what is behind
  it.
- **The invitation of a managed node ends in one day**, or when its first engine starts. Until then,
  whoever has the command can join in its place.

### Add a node: who does what

| Step | The owner of the machine | The administrator |
|---|---|---|
| 1. Agree | Decides if they start the engine or leave it to the platform. Knows [what they give](../node-owners/README.md#what-you-give) | Decides if the machine can see the requests of people |
| 2. Prepare | Installs Docker, and starts the engine if it is theirs | Chooses a name that will not change |
| 3. Create | | `node add`, and sends the command by a private channel: it has a password |
| 4. Join | Runs the command | Sees it in `node list` |
| 5. Publish | | `node approve`, or `node engine` if it is managed |
| 6. Check | | Asks the model something, and looks at `node list` |

### Remove a node

1. `./queve-nano node remove physics-1`. It pauses the node and waits for its answers, 10 minutes at
   most. Then its models leave the list, except the ones that other nodes have, its password is no
   longer valid, and the engine of a managed node stops.
2. On the machine, the command that `node remove` shows. If its owner started the engine, they stop it
   as they started it.
3. If the machine will not be used again, delete there the models that a managed node downloaded: the
   volumes `queve-nano-lab-1_*`. With [several models](#several-models-on-one-machine), remove first the
   nodes that were added with `--on`.

**If the owner leaves without saying anything**, stopping the container or turning the machine off is
enough for them: the platform stops using it. Remove it later on the platform. If the machine is lost
or stolen, remove the node with `--now`, which does not wait, and restart the tunnel, `docker compose restart tunnel`, which
closes a connection that was already open.

The usage that was charged stays in the projects. A name can be used again, and starts from nothing.

## With the engine of its owner

1. On its machine, start any engine with the API of OpenAI, for example with one of the
   [recipes](engines.md#on-another-machine) and `ENGINE_BIND=127.0.0.1`. It has to listen only on
   the machine itself.
2. On the platform, choose a name for the node:

   ```bash
   ./queve-nano node add physics-1 --engine 127.0.0.1:8000 --engine-key
   ```

   `--engine` is the address of the engine, seen from its machine. With `--engine-key` it asks for
   the `ENGINE_API_KEY` of the engine: leave it out if there is none.
3. Run on the machine the command that it shows. It only needs Docker: the container
   has no privileges.
4. In some seconds, `./queve-nano node list` shows the engine and its models:

   ```text
   physics-1  ready  vLLM  qwen3-8b (40960 tokens): to approve
   ```

5. Approve each model, so that people can use it:

   ```bash
   ./queve-nano node approve physics-1 --name qwen3-8b --input-price 0.2 --output-price 0.6
   ```

> [!IMPORTANT]
> The owner of the machine can see the requests that arrive at it. Approve only models of machines
> that you trust with that content.

- The prices are in credits for a million tokens. Without them, they are the ones of the model with
  the same name, or 1 and 2 if there is none. A model of images has `--image-price`, for each image, one of
  speech `--character-price`, for a million characters, one of transcription `--audio-price`, for an hour of audio,
  one of video `--video-price`, for a minute of video, and one of music `--music-price`, for a minute of music.
- **Several nodes can have the same model**: approve it in each one with the same name, and the
  requests are shared among them. Check that it is really the same model.
- `--model` chooses one, if the node has several. `--parallel` is the number of requests that it
  receives at the same time.
- An approved model is one more [model](models.md) of LiteLLM, where you can give access to it or
  change its price.

## Managed from the platform

[Komodo](https://komo.do) starts on the machine the engine that you choose.

> [!WARNING]
> **Whoever administers the platform, or enters in it, can run any program on that machine**, in
> containers. They can use its GPU, its memory, its disk and its network. Use this only with
> machines of your organization, and tell it to their owners. For the others, use the engine of its
> owner.

The agent of Komodo does not reach the Docker of the machine directly.
[Sockguard](https://getsockguard.com), which also runs on the machine, checks each order before, and
rejects:

- containers with privileges, with folders or disks of the machine, or in its network;
- opening ports;
- seeing or touching the containers, the volumes and the networks that the platform has not created.

It is one more barrier, and not a guarantee: a failure in Sockguard, in Docker or in the kernel of
the machine could open it. The list is in
[`managed-node.yaml`](../../../layers/models/nodes/sockguard/managed-node.yaml).

**The owner of the machine runs one command, once.** What it leaves there does not name any model or
engine:

| | Who changes it |
|---|---|
| Models, engines, their versions and their options | You, with `node engine` |
| The agent of Komodo | The platform, some minutes after an upgrade, or `node update` |
| The filter and its rules | Only the owner, with a new command |

The filter is what protects the machine, so the platform cannot change it. A new command would be
needed only for what it rejects today, such as a GPU that is not from NVIDIA, or for a new version of
the filter.

1. Choose `MANAGED_NODES=yes` in `.env`, and run `./queve-nano start`. It adds Komodo, with its own
   database, to the platform.
2. Choose a name, and run on the machine the command that it shows, before a day passes:

   ```bash
   ./queve-nano node add lab-1 --managed
   ```

3. When `./queve-nano node list` says `without engine`, the machine is connected. Choose its engine,
   `vllm`, `vllm-omni`, `sglang` or `llama-cpp`:

   ```bash
   ./queve-nano node engine lab-1 vllm --model Qwen/Qwen3-8B --name qwen3-8b \
     --args "--max-model-len 32768"
   ```

The machine downloads the engine and the model, and people can use it when `node list` says
`ready`. The model is already approved, and its options for the price are the ones of `approve`.

- To **change the engine or the model**, run `node engine` again. The machine downloads the new image
  while the node still serves, and then it waits until the answers in progress end. Until the new
  model is loaded, the node serves nothing.
- For [images or speech](engines.md#images-and-audio), choose `vllm-omni`, with its price.
- `--args` are the options of the engine, as in [its recipe](engines.md#on-another-machine). If it is only one
  option, write `--args=--option`, with an equals sign.
  `--image` uses another image, for the models that need a special one. `--hf-token` asks for a
  token, for the models that need permission.
- `--gpus 0,1` uses only those GPUs of the machine, with the numbers of `nvidia-smi`. Without it, the engine
  takes all of them. To divide a model among several, `--args` also needs the option of [its
  engine](engines.md#on-another-machine).
- `--weights models` uses the models that the machine already has, and downloads nothing. Its owner has to
  [lend them](../node-owners/README.md#models-that-you-already-have) first, with that name. If the engine does not
  find one by its name, `--model` can be its path, below `/root/.cache/huggingface/hub`.
- An image that is only on the machine also works with `--image`: it is not downloaded if it is there.
- `--env NAME=value` gives a variable to the engine, for what does not have an option. It can be repeated.
- `--no-gpu` is for a machine without a GPU, with `llama-cpp`.
- `./queve-nano node stop lab-1` waits for its answers and stops the engine, which frees the GPU.
  `./queve-nano node start lab-1` starts it again.
- The engine does not open any port, not even on the machine itself. Only the tunnel reaches it.
- The machine has to reach the platform at its `BASE_URL`: a trial on `127.0.0.1` cannot have
  managed nodes.

### Several models on one machine

Add another node on the same machine. Its owner does not have to run anything:

```bash
./queve-nano node add lab-1-documents --on lab-1
./queve-nano node engine lab-1-documents llama-cpp --model owner/model-GGUF:Q4_K_M --name documents
```

Each one is stopped, changed and removed alone. If the machine has several GPUs, `--gpus` gives different ones
to each node, and then they do not disturb each other.

On the same GPU, the platform does not share out the memory: you decide it with `--args`.

- In vLLM, `--gpu-memory-utilization` is the part of the **whole** GPU for that engine; in SGLang,
  `--mem-fraction-static`. Set it in all of them, and leave at least a tenth free.
- llama.cpp takes what its context, its requests and its layers need, and does not have a limit.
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

The usual reasons are an option that this version of the engine does not have, or a model that does not
fit in the memory of the GPU. Correct it with another `node engine`.

> [!NOTE]
> The [tested models](tested-models.md) have the options that work on some GPUs. Machines with several GPUs
> are tested too, with a model on two of them and with two nodes on different ones. So is a machine with arm64.

### If it hangs

`node engine` and `node stop` wait for the answers in progress, and an engine that hangs never ends them. If the
node still has requests after some minutes, and `node logs` shows nothing new, cut them:

```bash
./queve-nano node stop lab-1 --now
./queve-nano node start lab-1
```

Or choose another engine, instead of starting the same one again.

## Turn off a machine, or use it for something else

```bash
./queve-nano node pause physics-1
```

The node receives nothing new, and the command ends when its last answer has ended. Then the engine
can be stopped. `./queve-nano node resume physics-1` uses it again.

- **With [several models on the machine](#several-models-on-one-machine)**, each one is a node: pause all
  of them.
- If the model is in other nodes, people do not notice it. If not, it disappears from the list of
  models and who asks for it receives `Model is blocked`. The [batches](../users/api.md#batches) wait.
- With llama.cpp, it needs the option `--metrics`, which the recipe has. An engine without metrics
  is paused, but the command cannot say when it ends.

If the machine is turned off **without pausing it**, its answers in progress are lost, and some may
arrive cut without an error. In some 20 seconds the platform stops using it, but who was already
waiting for an answer receives the error after up to 50 seconds. When it comes back, it is used again
without doing anything, in some 10 to 40 seconds. The batches wait, and go on.

## Its owner goes first

```bash
./queve-nano node owner physics-1
```

It shows a script for the owner of the machine, who [runs their programs with it](../node-owners/README.md#your-programs-go-first).
While one runs, the machine is theirs: the platform waits for the answers in progress, stops the engine that it
manages, and starts it again at the end. You do not have to do anything, and `node list` says it.

- It is for the whole machine, with all its nodes.
- While they use it, `node engine` and `node start` are rejected.
- The script has the password of the node. After `node renew` on a node with the engine of its owner, give them
  another one.
- If the certificate of the platform is not a public one, as in the trial, the script needs `--insecure` after
  `curl`.

`./queve-nano node access physics-1 --first physics-lab` makes the requests of their project go before the ones of
the others on that node, with vLLM and SGLang.

## Hours of a node

For a machine that other people use by day, such as the ones of a classroom:

```bash
./queve-nano node hours classroom-1 "mon-fri 0-8, mon-fri 21-24, sat-sun 0-24"
```

- They are in the time of [`TIMEZONE`](batches.md), and `21-24` ends at midnight. `""` is always.
- **Ten minutes before the end**, the node receives nothing new, so that its answers end. What has not ended
  then is cut, and a batch asks for it again.
- **At the end**, the engine of a managed node stops and leaves the GPU free. When its hours come, it starts again.
  If the machine is off, it starts when it is turned on, and never out of its hours.
- **The engine of an owner** goes on running: the platform only stops sending it requests.

`HOLIDAYS`, in `.env`, has the days that count as a Sunday, also for the batches: `2026-12-25,
2027-08-01/2027-08-31`. Then run `./queve-nano start`.

## Which projects use a node

Whoever controls a machine could read the requests that arrive at it. By default, every project uses every
node. To change it:

```bash
./queve-nano node access physics-1 --project physics-lab
```

- **Only for some projects**, such as the one of its owner: `--project`, that can be repeated.
- **Of trust**: `--trusted`, for the machines whose owner can see sensitive data. A project created with
  `--trusted-nodes` only uses those, and the engines of the platform. To change a project that exists,
  write `trusted_nodes: true` in the metadata of its team.

Each `node access` replaces what the last one said: without options, the node is again for everybody, and
not of trust. It takes some seconds.

The model has the same name for everybody, and each request only goes to the machines of its project. If
the model is on others, but not on those, people receive `Model is blocked`, and the batches wait. The chat
uses the personal project of each person, so a node with `--project` does not serve the chat.

## All the commands

They start with `./queve-nano node`, on the machine of the platform. `--help` shows the options of each
one.

| Command | For | What it does |
|---|---|---|
| `list` | Both | The nodes, their state, and their models |
| `add <name>` | Both | Creates it, and shows the command for its machine |
| `approve <name>` | The engine of its owner | Lets people use one of its models |
| `access <name>` | Both | Chooses which projects can use it |
| `owner <name>` | Both | Shows the script with which its owner takes the machine back |
| `hours <name> <hours>` | Both | Chooses when it can be used |
| `engine <name> <engine>` | Managed | Starts this engine and this model, or changes them |
| `pause <name>` | Both | Sends it nothing new, and waits for its answers |
| `resume <name>` | Both | Uses it again after a pause |
| `stop <name>` | Managed | Pauses it, waits for its answers, and stops its engine. `--now` does not wait |
| `start <name>` | Managed | Starts its engine again |
| `renew <name>` | Both | Changes the password, and shows the new command for the machine. For a managed node that has not joined, a new command for another day |
| `update <name>` | Managed | Replaces the agent of Komodo now, instead of waiting for the platform |
| `remove <name>` | Both | Waits for its answers, and removes the node with its models. `--now` does not wait |

After `renew` or `remove`, a connection that was already open stays until the tunnel starts again:
`docker compose restart tunnel` closes them all, and the other nodes come back in some seconds.

## If it does not connect

Look at `docker logs queve-nano-physics-1` on the machine:

| It says | Why |
|---|---|
| `Authentication failed` | The password is not the last one: `node renew` |
| `bad handshake` | A proxy in the middle does not allow WebSocket |
| `Invalid fingerprint` | It is not talking to this platform, or its `.env` is not the same one |
| `Connected`, and the list says `never connected` | The engine does not answer in the address of `--engine`, or its key is wrong |

## Their state and their metrics

They are in [Prometheus](operate.md#administration), without doing anything: a node appears some seconds after
it is added. Each one has its name in the label `node`.

| In Prometheus | What it is |
|---|---|
| `nano_node_ready` | 1 if people can use it, and 0 if it is away or paused |
| `nano_node_paused` | 1 if it is not used on purpose: paused, out of its hours, or taken by its owner |
| `up{job="nodes"}` | 1 if its engine gives its metrics |
| `{job="nodes"}` | All that its engine measures, with the names of each engine |
| `nano_batch_requests_waiting` | The requests of batches that wait, for each model |

The engine writes its own metrics, so the owner of the machine could change them.
