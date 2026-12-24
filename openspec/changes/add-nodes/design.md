# Design

## GPUStack is not used

It was tried first (#88). It joins machines with only outbound connections, chooses them by
labels and has schedules. But:

- it cannot withdraw a machine without cutting answers, which is what matters most here;
- it starts every engine privileged and in the network of the host, where the engine listens on
  all the interfaces: whoever lends a machine gives control of it;
- its server uses between 2.6 and 2.9 GB of memory, in a platform that needs about 4 GB.

What is lost is its web page and the automatic choice of a machine for each model. Here the
administrator says which model runs on each node.

## How a node joins

```text
node:      engine (recipe) <- tunnel client  ---- HTTPS 443 --->  Caddy -> tunnel server
platform:  LiteLLM -> tunnel server, a port for each node -> engine
```

- The tunnel is [Chisel](https://github.com/jpillora/chisel) (MIT). Its server only listens on
  the internal network of Compose. Each node has its own password and can open only its own port.
- `./queve-nano node add <name>` creates the node and writes the command for the machine.
- The machine needs Docker and the same script: `./queve-nano node join` asks for the engine and
  the model, writes its `.env`, and starts the engine and the tunnel, both without privileges.
- Headscale (NOD-08) is not needed: this already has neither privileges nor open ports. An engine
  in a network that the platform can reach is still added by hand.

## Who decides

`nano` keeps the nodes, and a loop in the service `batch` compares every few seconds what each
one should be with what it is:

| State | When | In LiteLLM |
|---|---|---|
| `offline` | The engine does not answer | No deployment |
| `ready` | It answers, and it is inside its hours | One deployment |
| `closing` | Withdrawn, or near the end of its hours | No deployment; its answers end |
| `closed` | Without answers in progress, or the maximum wait has passed | No deployment |

LiteLLM stays as the source of truth of the models: `nano` only touches the deployments that it
has created, which have the name of the node.

The answers in progress are the ones that the engine says in its metrics, through the tunnel.

## Who turns the machine off

The machine, not the platform, which has no access to it. `./queve-nano node leave` asks for the
withdrawal, waits for `closed`, and stops the engine. The owner can put it in the shutdown of the
machine or in a timer. For the hours, the client of the node asks for its state and stops or starts
the engine. The containers do not start by themselves with the machine (NOD-06).

## Trust

A node is trusted or not. The models of one that is not have a suffix in their name (`-shared` by
default). Nobody can use them until an administrator allows a project to. The chat does not show
them. A person therefore knows, from the name, where their text goes.

## Batches

A batch waits if any of these is true, and the page of the batch says which one:

- it is a peak hour (`BATCH_HOURS`);
- the engine has more than a part of its places in use (`BATCH_MAX_LOAD`), which is what protects
  the interactive requests in llama.cpp, that has no priorities;
- fewer nodes than `BATCH_MIN_NODES` have the model;
- the only nodes with the model are about to close.

## Limits

- If a machine is switched off suddenly, its answers in progress are lost, and the client may
  receive them as if they were complete. The new requests go to the others.
- All the traffic of the nodes goes through the platform.
- It cannot be tried with GPUs in continuous integration: the tests use llama.cpp on the CPU.
