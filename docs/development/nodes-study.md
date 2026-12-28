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
| What the platform can do on the machine | Only talk to the engine | Start any container without privileges | As in A or B |
| With | A tunnel, [Chisel][chisel] | The same tunnel, [Komodo][komodo], and [Sockguard][sockguard] | To be designed |
| State | [Available](../product/administrators/nodes.md) | [Available](../product/administrators/nodes.md#managed-from-the-platform) | Later |

- **A comes first** because it works with any engine without touching it, and B needs its tunnel.
- **B gives more power to the platform.** The agent of Komodo controls Docker, which by itself is the same as being root
  on the machine. [A filter](#a-filter-before-docker) limits it to containers without privileges.
  That is acceptable on machines of the organization, and perhaps not on lent ones: their owner can
  choose A. An agent of our own, that only starts a closed list of engines, was discarded: it would be
  more code to maintain.
- **C needs the owner to say it.** An engine reserves almost all the memory of the GPU, so the
  program of the owner would fail before anything could detect it.

## What was compared

| Project | Licence | What it gives | Why not |
|---|---|---|---|
| [GPUStack][gpustack] 2.3.1 | Apache-2.0 | Everything of B, with a web page, labels and schedules | It cannot withdraw a machine without cutting answers, and starts every engine privileged. Tried |
| [LocalAI][localai] 5.3.1, distributed mode | MIT | Almost all of B, without privileges and with a clean withdrawal | It brings its own builds of the engines, and many models need a specific one. Tried |
| [Komodo][komodo] 2 | GPL-3.0 | Starts containers on machines that connect to it | **Chosen for B.** It knows nothing of models: the tunnel, the withdrawal and the gateway are apart |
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
- **Without a filter, the agent is root on the machine.** With its terminals disabled, and without privileges itself,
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
- Without `--privileged`, Docker has no other mode for this. With only `SYS_ADMIN` and `NET_ADMIN`,
  and without seccomp or AppArmor, `docker:dind` did not start: it cannot write in the control groups.
  And `SYS_ADMIN` is already almost root.
- [Sysbox][sysbox] is made for this, without `--privileged`, but it is installed on each machine. One
  provider [says][sysbox-gpu] that with a GPU it fails since Docker 29.2, and without one since 29.5.
  Not tried.
- With a GPU, the image also needs the tools of NVIDIA. Not tried.

#### A filter before Docker

**Chosen**: [Sockguard][sockguard] 3.5.13 runs on the node, between the agent and Docker, and looks
inside each order. So the machine decides what is allowed, and not the platform. Its rules come from
its own preset for Komodo, with less: no folder, no port, and every container without capabilities.

- It rejected privileges, folders and devices of the machine, its network and its processes, and a
  volume that was really the folder `/`.
- It also rejected mounting a volume of the owner, joining a network of theirs, and stopping, removing
  or reading their containers. The agent does not even see them.
- Our recipe worked without changes, except its port. The tunnel had to leave the network of the
  machine and join the one of the engine.
- **What it does not avoid:** running any program in a container, with the network, the GPU and all the
  memory and the disk that it wants. And it trusts Docker and the kernel: a failure in them is still a
  way out.
- **Its risk:** it is from March of 2026, with 22 stars, and almost all of it is from one person. Its
  version is fixed by its digest, and `test_managed_nodes.py` tries to go around it, as whoever
  controls the agent would do. With a new version, that test decides.
- **The platform can replace the agent through it**, so the owner of the machine runs only one
  command. The agent and its volumes have the label of the filter, and a container that is used once
  changes it from outside, because an agent that replaces itself stops before it ends. The engine did
  not notice. The filter does not have the label, and nobody can change it but its owner.
- **Between versions of Komodo:** its notes say that an agent of 2.3 still connects to a server of 2.4,
  which is what an upgrade needs. They do not promise it for all of them, and from 1 to 2 both had to
  change at once. Going back does not work: 2.3 could not read the key of 2.4. An upgrade between two
  real versions is not tried, because 2.4.0 is the first one that can invite nodes as here.
- Other filters, such as the ones of Tecnativa and LinuxServer, only look at the path of the order,
  and the one of wollomatic, besides, at the folders. A container with privileges would pass.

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

**On two machines**, with the same GPU and model, joined by a real network and with the node behind a
firewall. It could not reach the platform on 443, so it went through SSH, which adds another tunnel.
Reaching the platform took 15 ms.

| | The engine | Through the tunnel | Through the whole platform |
|---|---|---|---|
| Tokens a second, with 32 requests at a time | 1487 | 1497 | 1303 |
| An answer of one token, median | 23 ms | 80 ms | 99 ms |

- **Priorities:** with 420 flexible requests in progress, the interactive ones took from 0.3 to 1.8 s.
- **A machine that is turned off without a warning**, with its containers frozen: the platform stopped
  using it after 21 s. Who was already waiting received an error after 47 s, when the tunnel noticed
  it. When it came back, it attended again after some 9 s.
- **If only the tunnel dies**, the answers in progress that were being written end as if they were
  complete, with fewer words, and the others receive an error.
- **A batch of 3000 requests** ended with 3000 answers, none repeated, with that interruption of one
  minute and a restart of the worker in the middle.
- **llama.cpp**, with Qwen3 8B in Q4: chat, tools, JSON schemas, reasoning and streaming worked, with
  586 tokens a second and 16 requests at a time.

**A managed node**, on the same machine with a GPU, also through SSH. It ran the command, and
everything else was done from the platform, with Qwen3 4B:

| | vLLM 0.35.0 | SGLang 1.0.1 |
|---|---|---|
| From the order until it serves, with the image and the model already there | 60 s | 85 s |
| Tokens a second through the platform, with 1, 8 and 16 requests at a time | 58, 446, 824 | 66, 479, 862 |
| Interactive requests, with 400 flexible ones in progress | 0.8 to 4.1 s | 0.6 to 4.0 s |

- The machine joined in 19 s, with the images of the agent and the filter included.
- Chat, tools, JSON schemas, reasoning and streaming worked with both.
- **The filter allows the GPU of NVIDIA and nothing else.** On that machine it rejected again the
  privileges, folders, devices, ports, and the network and the containers of the owner. One limit: it
  does not look at the extra options in the request of a GPU.
- **Stop** and **change of engine** waited for the answer in progress, and freed the GPU.
- **Four failures** only appeared there, and are corrected: the recipe asked for a runtime that Docker
  did not have in its configuration; the engine that was replaced went on and kept the GPU; the node was
  paused during the download of the new image, more than four minutes for the 18 GB of SGLang; and after
  a start it received requests before it was ready.
- The options of an engine change with its version. SGLang 1.0 no longer accepts
  `--tool-call-parser qwen25`, and the engine ended. The platform only said `without engine`, and
  the reason was in Komodo: since then, `node logs` shows it.

**Two models on that GPU at the same time**, chosen from the platform, without running anything else on
the machine. Qwen3 4B in vLLM with half of the memory, and Qwen3 1.7B in vLLM with 30 % of it, or in
llama.cpp in Q4. Tokens a second, with 8 requests at a time in each one:

| | Alone | With the other one working |
|---|---|---|
| 4B in vLLM, next to vLLM | 415 | 296 |
| 1.7B in vLLM | 815 | 426 |
| 4B in vLLM, next to llama.cpp | 449 | 301 |
| 1.7B in llama.cpp | 833 | 301 |

- While the engine of the second one was changed and the agent of the machine was replaced, the first one
  answered 211 requests, all of them well, and the slowest took 1.2 s. The same when the second one was
  removed.
- The memory is shared out by hand. The engines do not know about each other, so they have to start one
  at a time.
- It fits, but it is not free: each one loses from a quarter to two thirds of its speed when both work.

Not tried: several GPUs, and big models together.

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

- the access of Komodo to the machines is not acceptable, or Sockguard is abandoned;
- LocalAI can run any image of an engine;
- InferHub has more people behind it, and engines with the API of OpenAI.

[chisel]: https://github.com/jpillora/chisel
[gpustack]: https://github.com/gpustack/gpustack
[inferhub]: https://github.com/Dev-Art-Solutions/InferHub
[komodo]: https://github.com/moghtech/komodo
[localai]: https://localai.io/docs/features/distributed-mode/
[mesh]: https://github.com/Mesh-LLM/mesh-llm
[paddler]: https://github.com/intentee/paddler
[sockguard]: https://github.com/CodesWhat/sockguard
[sysbox]: https://github.com/nestybox/sysbox
[sysbox-gpu]: https://docs.lium.io/providers/nodes/sysbox
[swap]: https://github.com/mostlygeek/llama-swap
[tokilake]: https://github.com/Tokimorphling/tokilake-ai-gateway
