# How other machines join: the study

An organization has GPUs in several machines, some of them lent. This page keeps what was
compared, what was measured and why each alternative was discarded, so that the decision can be
reviewed. December 2026.

The fixed requirement: **the open ports are in the platform, never in the nodes**. A node only
makes outgoing connections, to port 443 of the platform.

## The decision

| | A. The owner brings the engine | B. The administrator chooses the engine | C. The owner goes first |
|---|---|---|---|
| The owner of the machine | Starts their engine, and one more container | Runs one command | Says when they need the GPU |
| Who chooses the engine and the model | The owner | The administrator, from the platform | As in A or B, which it completes |
| What the platform can do on the machine | Only talk to the engine | Start any container | As in A or B |
| With | A tunnel, [Chisel][chisel] | The same tunnel, and [Komodo][komodo] | To be designed |
| State | [Available](../product/nodes.md) | [Available](../product/nodes.md#managed-from-the-platform), on trial | Later |

- **A comes first** because it works with any engine without touching it, and B needs its tunnel.
- **B is on trial.** The agent of Komodo controls Docker, which is the same as being root on the
  machine. That is acceptable on machines of the organization, and perhaps not on lent ones. If it
  is too much, the first alternative is an agent of our own that only starts a closed list of
  engines.
- **C needs the owner to say it.** An engine reserves almost all the memory of the GPU, so the
  program of the owner would fail before anything could detect it.

## What was compared

| Project | Licence | What it gives | Why not |
|---|---|---|---|
| [GPUStack][gpustack] 2.3.1 | Apache-2.0 | Everything of B, with a web page, labels and schedules | It cannot withdraw a machine without cutting answers, and starts every engine privileged. Tried |
| [LocalAI][localai] 5.3.1, distributed mode | MIT | Almost all of B, without privileges and with a clean withdrawal | It brings its own builds of the engines, and many models need a specific one. Tried |
| [Komodo][komodo] 2 | GPL-3.0 | Starts containers on machines that connect to it | **Chosen for B, on trial.** It knows nothing of models: the tunnel, the withdrawal and the gateway are apart |
| [InferHub][inferhub] | MIT | The closest to what is needed: it even gives the GPU back to its owner | One author, 2 stars and almost a release a day; made around Ollama. Not tried |
| [Tokilake][tokilake] | Apache-2.0 | All of A | It is another gateway, that would replace LiteLLM; 2 stars, and no changes since May 2026. Not tried |
| [Paddler][paddler] | Apache-2.0 | Agents that connect to a balancer | Only its own llama.cpp. Not tried |
| [Mesh LLM][mesh] | Apache-2.0 | GPUs of several people as one | A network of equals with its own engine, without a central administrator. Not tried |
| [llama-swap][swap] | MIT | Changes the model of an engine on demand | It needs access to Docker to start other engines, and llama.cpp already changes its models. Not tried |
| Headscale | BSD-3-Clause | A private network among the machines | The tunnel does the same with one container and less access. Not tried |

## What was measured

Two virtual machines with 8 cores and without a GPU, llama.cpp and small models. The nodes had no
published ports. What was tried with a GPU is [below](#with-a-gpu).

| | GPUStack | LocalAI | An engine and Chisel, behind LiteLLM |
|---|---|---|---|
| Withdraw a node with long answers in progress | They are cut, without an error | 3 of 3 ended, 5 of 5 new ones answered | 3 of 3 ended, 15 of 15 new ones answered |
| Memory of the server | 2.6 to 2.9 GB | 157 MB, and 66 MB of PostgreSQL | 7 MB |
| Memory of the node, without the engine | 1.3 GB | 80 MB | 6 MB |
| Permissions on the node | Docker, and privileged engines | None | None |
| Any image of an engine | Not looked at | No | Yes |

If a node is switched off suddenly, its answers in progress are lost in the three cases. With the
tunnel, the client may receive them as if they were complete.

### Chisel

- Its port can be the one of Caddy, in a path of the platform.
- With `^R:0\.0\.0\.0:20001$` in the list of a node, it can open that port and nothing else:
  another port, and a tunnel to the internal services, are both rejected. **The expression has to
  be anchored**: without `^` and `$` it also accepts other addresses.
- It reads the passwords again when their file changes, but does not cut what is already
  connected.

### Komodo

Version 2.4.0, with its server and its agent on different machines, and llama.cpp without a GPU.

- **Its agent only makes outgoing connections**, to one path of the platform, `/ws/periphery`. The
  rest of Komodo is not published. It joins with a key that expires, and only obeys the server whose
  key it was given.
- An engine was answering 11 s after asking for it, and another model 14 s after changing it.
- With the server stopped, the engine goes on. The agent was back about 5 s after starting it.
- A second machine that said to be one that was already connected was rejected.
- Memory: 58 MB the server and 83 MB its database.
- **The agent is root on the machine.** With its terminals disabled, and without privileges itself,
  it started a privileged container that read `/etc/shadow`. It has no list of what is allowed.
- Whoever administers Komodo can read there the key of the engine and the password of the tunnel.

**Docker inside a container**, for the agent to control only that one, was tried without the agent
and on Ubuntu 24.04:

- With `docker:dind`, it does not see the containers of the machine, and its owner takes everything
  away by removing one container. But it needs `--privileged`, and from inside it could still read
  the disk of the machine: **it avoids accidents, not an attack**.
- `docker:dind-rootless`, which would avoid both, did not start: this version of Ubuntu does not let
  programs without a profile of AppArmor create user namespaces. An administrator has to add the
  profile on each machine, and then it is no longer only one command.
- With a GPU, the image also needs the tools of NVIDIA. Not tried.

Two other ways to limit it, **not tried**:

- Docker without root, installed on the node, so that the agent is only an unprivileged user. On
  Ubuntu it needs the same profile, and Komodo does not document it.
- An agent of our own that only accepts the recipes, with their options. The machine would decide
  what is allowed, and not the platform. It is more own code.

### With a GPU

One NVIDIA GPU of 24 GB, vLLM 0.34.0 with priorities, and Gemma 4 26B in NVFP4. The platform and
the node were on the same machine, joined by the tunnel, so this does not measure a real network.
The chat, tools, JSON schemas, reasoning and streaming worked.

| | The engine | Through the tunnel | Through the whole platform |
|---|---|---|---|
| Tokens a second, with 32 requests at a time | 1415 | 1434 | 1387 |
| An answer of one token, median | 24 ms | 30 ms | 57 ms |

- **Priorities:** with the engine full, and up to 344 requests waiting, the interactive ones took
  from 0.2 to 0.7 s. The flexible one that arrived with that queue took 33 s.
- **Pause:** with 12 answers of 3000 tokens in progress, the 12 ended complete, and the command
  waited for them, 59 s.

Not tried with a GPU: SGLang, llama.cpp, a long batch, and turning the machine off without a
warning.

### LocalAI

It was the best candidate for B until its engines were compared with the ones that a set of real
models needs. Version 5.3.1 has vLLM 0.35.0, or 0.29.0 on arm64, and a llama.cpp of December.

| Model | What it needs | In LocalAI |
|---|---|---|
| Qwen4 with vLLM | A special image, `vllm/vllm-openai:qwen4` | No: vLLM 0.35.0 does not have it |
| Any model with vLLM on a Volta GPU | A fork of vLLM | No: the official one does not support them |
| Gemma 4 NVFP4 with vLLM 0.34 | A recent vLLM | Perhaps, not tried |
| Qwen4 in GGUF | A recent llama.cpp | Perhaps, not tried |

It can also forward to an engine that somebody has started on the node (`cloud-proxy`). It worked
with tools, schemas and the options of the engine, but:

- only for the chat: `/v1/completions`, `/v1/embeddings` and `/v1/responses` failed;
- its count of requests in progress said 1 with three of them, and also with none, so it does not
  say when the engine can be stopped;
- somebody has to start that engine, which is the problem that B solves.

When a node was stopped without withdrawing it first, its 2 answers in progress were cut, and 1 of
5 new requests failed. Its documentation says that it waits; why it did not was not investigated.

### llama.cpp

Without a model at the start, llama.cpp downloads, loads and unloads the ones that it is asked for,
also through the tunnel. For machines that only need GGUF models, that is B without any agent. To
unload a model cuts its answers at once, so it has to be withdrawn from the gateway before.

## Review it if

- the access of Komodo to the machines is not acceptable;
- LocalAI can run any image of an engine;
- InferHub has more people behind it, and engines with the API of OpenAI.

[chisel]: https://github.com/jpillora/chisel
[gpustack]: https://github.com/gpustack/gpustack
[inferhub]: https://github.com/Dev-Art-Solutions/InferHub
[komodo]: https://github.com/moghtech/komodo
[localai]: https://localai.io/docs/features/distributed-mode/
[mesh]: https://github.com/Mesh-LLM/mesh-llm
[paddler]: https://github.com/intentee/paddler
[swap]: https://github.com/mostlygeek/llama-swap
[tokilake]: https://github.com/Tokimorphling/tokilake-ai-gateway
