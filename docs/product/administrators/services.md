# The services

> [!NOTE]
> In the `main` branch, this page may describe changes that are not released yet. The
> [README](https://github.com/queve-ai/queve-nano#documentation) links to the documentation of the
> latest release.

queve-nano is a set of open-source services that Docker Compose starts together. This is what each one is
for, with its name in `./queve-nano status` and in `./queve-nano logs <name>`.

```mermaid
flowchart LR
    people([People and programs]) --> caddy
    caddy --> chat[LibreChat] --> litellm
    caddy --> litellm[LiteLLM]
    caddy --> web[web: projects and keys] --> litellm
    caddy --> batches[batches] --> litellm
    caddy --> keycloak[Keycloak]
    litellm --> engine[Engine on this machine]
    litellm --> provider[Another machine or a provider]
    litellm --> tunnel[Chisel]
    node([Nodes]) -- connect to --> caddy --> tunnel
```

Each [edition](editions.md) has the ones of the previous one, and some more. All of them run, except the ones that you have
[turned off](configuration.md#turn-off-what-you-do-not-use).

## Models API

The gateway, which is in every edition:

| Service | What it is | What it is used for |
|---|---|---|
| `caddy` | [Caddy](https://caddyserver.com), a web server | The only entry: HTTPS, its certificate, and which paths are public |
| `litellm` | [LiteLLM](https://docs.litellm.ai), a gateway of models | The API. It checks the keys, applies budgets and limits, sends each request to an engine, and records the spend |
| `postgres` | [PostgreSQL](https://www.postgresql.org), a database | The data of LiteLLM, and of the rest except the chat: projects, keys, spend, people and batches |
| `redis` | [Redis](https://redis.io), a database in memory | The counters of LiteLLM, what is spent and how many requests there are at this moment, and the answers that the chat is writing |

The batches:

| Service | What it is | What it is used for |
|---|---|---|
| `batches` | Own code of queve-nano | The files and the batches: it receives them, and sends their requests to the gateway |

The [nodes](nodes.md):

| Service | What it is | What it is used for |
|---|---|---|
| `nodes` | Own code of queve-nano | It looks after the [nodes](nodes.md): which ones answer, their hours and their models |
| `tunnel` | [Chisel](https://github.com/jpillora/chisel), a tunnel | Their connections, so that they do not open any port |
| `komodo` | [Komodo](https://komo.do), which manages Docker on many machines | It starts on each node the engine that you choose |
| `komodo-ferretdb`, `komodo-database` | FerretDB and its PostgreSQL | The data of Komodo, which also needs MongoDB. They are not those of the chat, that is only in *AI services* |

On the machine of each node that is managed from the platform there are also the agent of Komodo, [Sockguard](https://getsockguard.com), which
filters what the agent asks Docker for, and Chisel, next to the engine.

The monitoring:

| Service | What it is | What it is used for |
|---|---|---|
| `prometheus` | [Prometheus](https://prometheus.io), a store of metrics | How loaded the gateway and the engines are, for 30 days |
| `grafana` | [Grafana](https://grafana.com/oss/grafana/), which draws metrics | The [dashboards](dashboards.md), and the [alerts](alerts.md), with what `prometheus` has. It keeps nothing |
| `probes` | [blackbox_exporter](https://github.com/prometheus/blackbox_exporter), which asks for pages | If the services answer, and when the certificate expires |
| `machine` | [node_exporter](https://github.com/prometheus/node_exporter), which measures a machine | How much disk is free. It does not see the files of the machine |
| `logs` | [VictoriaLogs](https://docs.victoriametrics.com/victorialogs/), a store of logs | To [search in the logs](logs.md) of every service |

## Web admin

The ones of *Models API*, and:

| Service | What it is | What it is used for |
|---|---|---|
| `keycloak` | [Keycloak](https://www.keycloak.org), a sign-in server | It signs people in, with the provider of your organization or with accounts of its own |
| `web` | Own code of queve-nano | The page of projects and keys, the personal budget, and blocking the keys of whoever leaves |

## AI services

The ones of *Web admin*, and:

| Service | What it is | What it is used for |
|---|---|---|
| `chat` | [LibreChat](https://www.librechat.ai) | The web chat |
| `ferretdb` | [FerretDB](https://github.com/FerretDB/FerretDB) | LibreChat only knows how to talk to MongoDB, which is not open source. FerretDB understands the same language, and stores in PostgreSQL |
| `documentdb` | PostgreSQL with the [DocumentDB](https://github.com/documentdb/documentdb) extension | Where FerretDB stores: the conversations. It is another PostgreSQL because it needs that extension |

## Others

If you have chosen an [engine](engines.md) on this machine, `vllm`, `sglang` or `llama-cpp` loads the model in the GPU, or in the
memory, and generates the answers.

`certificate`, `identity`, `chat-key`, `chat-address` and the ones that end in `-database` prepare something at each
start, and end. It is normal that they are not running.

## If one of them stops

| It stops | What people notice |
|---|---|
| `caddy` or `litellm` | Nothing works |
| `postgres` | What was already in use goes on for some time: the chat, and the keys that have just been used. Nobody can sign in, nor see their projects |
| `keycloak` | Nobody can sign in. The keys still work |
| `chat`, `ferretdb` or `documentdb` | There is no chat. The API works |
| `web` | There is no page of projects. Whoever leaves keeps their keys, and whoever arrives has no personal project |
| `batches` | There are no new batches, and the ones in progress wait |
| `nodes` | Nobody notices that a node leaves or comes back |
| `redis` | The API answers, but the limits are less exact |
| `tunnel` | The models of the nodes do not answer |
| `prometheus`, `komodo` | Nothing. You lose the metrics, or cannot change the engines of the nodes |

Docker starts again whatever fails. If it goes on, see [Troubleshooting](troubleshooting.md). Why each piece was chosen, and what it would cost not to have the
own code, is in [Own code, and why](../../development/own-code.md).
