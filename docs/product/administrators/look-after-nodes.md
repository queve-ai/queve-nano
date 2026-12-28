# Look after the nodes

What an administrator does with a [node](nodes.md) that is already in the platform. In the examples, `lab-1` is managed
from the platform, and `physics-1` has the engine of its owner.

## The states of a node

A node goes through these states, from the top to the bottom. With `node remove`, it can leave the platform from any of them:

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 400, "rankSpacing": 45, "nodeSpacing": 90, "padding": 12}}}%%
flowchart TB
    waiting["<b>Waiting</b><br>it is created, with node add"]
    ready["<b>Ready</b><br>the machine is connected"]
    use["<b>In use</b><br>users can use its models"]
    paused["<b>Paused</b><br>on purpose"]
    away["<b>Away</b><br>it does not answer"]
    waiting -- "its owner runs the command" --> ready
    ready -- "node approve, or node engine" --> use
    use -- "node pause" --> paused
    paused -- "node resume" --> use
    use -- "it stops answering" --> away
    away -- "it answers again" --> use
```

| State | What `node list` says | What users notice | Who does the next step |
|---|---|---|---|
| **Waiting** | `never connected`, or `machine not connected` if it is managed | Nothing | The owner runs the command on the machine |
| **Ready**, without approval | `ready` and `to approve`, or `without engine` if it is managed | Nothing: its models cannot be used | The administrator approves a model, or chooses the engine |
| **In use** | `ready` and `as` the name for users | They can use the model | Nobody |
| **Away** | `away`, `starting` or `machine not connected` | The other nodes with the model attend. If there are none, `Model is blocked` | Nobody: it comes back by itself |
| **Paused** | `paused`, and the state of the machine | The same as away, but no answer is cut | The administrator resumes it or removes it |

What happens by itself, and what does not:

- **It joins again by itself** after a cut or a restart of the machine, with the same command and
  the same password. Nobody has to approve it again.
- **A pause lasts until somebody ends it**, also if the machine is restarted.
- **A new model in the engine of its owner has to be approved.** If the engine leaves one that was
  approved, users stop seeing it, and the list says `not in the node`.
- **The approval is for a name.** The platform cannot check that an owner has not changed what is behind
  it.
- **The invitation of a managed node ends in one day**, or when its first engine starts. Until then,
  whoever has the command can join in its place.

## Turn off a machine, or use it for something else

```bash
./queve-nano node pause physics-1
```

The node receives nothing new, and the command ends when its last answer has ended. Then the engine
can be stopped. `./queve-nano node resume physics-1` uses it again.

- **With [several models on the machine](nodes.md#several-models-on-one-machine)**, each one is a node: pause all
  of them.
- If the model is in other nodes, users do not notice it. If not, it disappears from the list of
  models and who asks for it receives `Model is blocked`. The [batches](../users/api.md#batches) wait.
- With llama.cpp, it needs the option `--metrics`, which the recipe has. An engine without metrics
  is paused, but the command cannot say when it ends.

If the machine is turned off **without pausing it**, its answers in progress are lost, and some may
arrive cut without an error. In some 20 seconds the platform stops using it, but who was already
waiting for an answer receives the error after up to 50 seconds. When it comes back, it is used again
without doing anything, in some 10 to 40 seconds. The batches wait, and go on.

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

## Its owner goes first

```bash
./queve-nano node owner physics-1
```

It shows a script for the owner of the machine, who [runs their programs with it](../node-owners/README.md#your-programs-go-first).
While one runs, the machine is theirs: the platform waits for the answers in progress, stops the engine that it
manages, and starts it again at the end. The administrator does not have to do anything, and `node list` says it.

- It is for the whole machine, with all its nodes.
- While they use it, `node engine` and `node start` are rejected.
- The script has the password of the node. After `node renew` on a node with the engine of its owner, give them
  another one.
- If the certificate of the platform is not a public one, as in the trial, the script needs `--insecure` after
  `curl`.

`./queve-nano node access physics-1 --first physics-lab` makes the requests of their project go before the ones of
the others on that node, with vLLM and SGLang.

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
the model is on others, but not on those, users receive `Model is blocked`, and the batches wait. The chat
uses the personal project of each user, so a node with `--project` does not serve the chat.

## If an engine hangs

`node engine` and `node stop` wait for the answers in progress, and an engine that hangs never ends them. If the
node still has requests after some minutes, and `node logs` shows nothing new, cut them:

```bash
./queve-nano node stop lab-1 --now
./queve-nano node start lab-1
```

Or choose another engine, instead of starting the same one again.

## Their state and their metrics

They are in [Prometheus](operate.md#administration), without doing anything: a node appears some seconds after
it is added. Each one has its name in the label `node`.

| In [Prometheus](https://prometheus.io) | What it is |
|---|---|
| `nano_node_ready` | 1 if users can use it, and 0 if it is away or paused |
| `nano_node_paused` | 1 if it is not used on purpose: paused, out of its hours, or taken by its owner |
| `up{job="nodes"}` | 1 if its engine gives its metrics |
| `{job="nodes"}` | All that its engine measures, with the names of each engine |
| `nano_batch_requests_waiting` | The requests of batches that wait, for each model |

The engine writes its own metrics, so the owner of the machine could change them.

## Remove a node

1. `./queve-nano node remove physics-1`. It pauses the node and waits for its answers, 10 minutes at
   most. Then its models leave the list, except the ones that other nodes have, its password is no
   longer valid, and the engine of a managed node stops.
2. On the machine, the command that `node remove` shows. If its owner started the engine, they stop it
   as they started it.
3. If the machine will not be used again, delete there the models that a managed node downloaded: the
   volumes `queve-nano-lab-1_*`. With [several models](nodes.md#several-models-on-one-machine), remove first the
   nodes that were added with `--on`.

**If the owner leaves without saying anything**, stopping the container or turning the machine off is
enough for them: the platform stops using it. Remove it later on the platform. If the machine is lost
or stolen, remove the node with `--now`, which does not wait, and restart the tunnel, `docker compose restart tunnel`, which
closes a connection that was already open.

The usage that was charged stays in the projects. A name can be used again, and starts from nothing.

## All the commands

They start with `./queve-nano node`, on the machine of the platform. `--help` shows the options of each
one.

| Command | For | What it does |
|---|---|---|
| `list` | Both | The nodes, their state, and their models |
| `add <name>` | Both | Creates it, and shows the command for its machine |
| `approve <name>` | The engine of its owner | Lets users use one of its models |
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
