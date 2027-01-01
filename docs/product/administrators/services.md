# The services

queve-nano is a set of open-source services that [Docker Compose](https://docs.docker.com/compose/) starts together. This is what each one is
for, with its name in `./queve-nano status` and in `./queve-nano logs <name>`.

This is the way of a request, from the top to the bottom:

```mermaid
%%{init: {"flowchart": {"rankSpacing": 40, "nodeSpacing": 12, "padding": 6}}}%%
flowchart TB
    people(["Users and programs"]) --> caddy["<b>caddy</b><br>the entry"]
    caddy --> keycloak["<b>keycloak</b><br>sign-in"]
    caddy --> web["<b>web</b><br>projects"]
    caddy --> litellm["<b>litellm</b><br>keys and budgets"]
    caddy --> chat["<b>chat</b><br>LibreChat"]
    caddy --> batches["<b>batches</b><br>can wait"]
    web --> litellm
    chat --> litellm
    batches --> litellm
    litellm --> engine["An engine on<br>this machine"]
    litellm --> provider["Another machine,<br>or a provider"]
    litellm --> tunnel["<b>tunnel</b><br>Chisel"]
    tunnel --> node(["Nodes"])
```

The nodes do not open any port: they connect to `tunnel`, through `caddy`, and the requests go by that connection.

Each [edition](editions.md) has the ones of the previous one, and some more. All of them run, except the ones that you have
[turned off](configuration.md#turn-off-what-you-do-not-use).

## Models API

The gateway, which is in every edition:

| Service | What it is | What it is used for |
|---|---|---|
| `caddy` | [Caddy](https://caddyserver.com), a web server | The only entry: HTTPS, its certificate, and which paths are public |
| `litellm` | [LiteLLM](https://www.litellm.ai), a gateway of models | The API. It checks the keys, applies budgets and limits, sends each request to an engine, and records the spend |
| `postgres` | [PostgreSQL](https://www.postgresql.org), a database | The data of LiteLLM, and of the rest except the chat: projects, keys, spend, users and batches |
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
| `komodo-ferretdb`, `komodo-database` | [FerretDB](https://github.com/FerretDB/FerretDB) and its PostgreSQL | The data of Komodo, which also needs MongoDB. They are not those of the chat, that is only in *AI services* |

On the machine of each node that is managed from the platform there are also the agent of Komodo, [Sockguard](https://getsockguard.com), which
filters what the agent asks Docker for, and Chisel, next to the engine.

The monitoring:

| Service | What it is | What it is used for |
|---|---|---|
| `prometheus` | [Prometheus](https://prometheus.io), a store of metrics | How loaded the gateway and the engines are, for 30 days |
| `grafana` | [Grafana](https://grafana.com/oss/grafana/), which draws metrics | The [dashboards](dashboards.md), and the [alerts](alerts.md), with what `prometheus` has. It keeps nothing |
| `probes` | [blackbox_exporter](https://github.com/prometheus/blackbox_exporter), which asks for pages | If the services answer, and when the certificate expires |
| `machine` | [node_exporter](https://github.com/prometheus/node_exporter), which measures a machine | How much disk is free. It does not see the files of the machine |
| `logs` | [VictoriaLogs](https://victoriametrics.com/products/victorialogs/), a store of logs | To [search in the logs](logs.md) of every service |

## Web admin

The ones of *Models API*, and:

| Service | What it is | What it is used for |
|---|---|---|
| `keycloak` | [Keycloak](https://www.keycloak.org), a sign-in server | It signs users in, with the provider of your organization or with accounts of its own |
| `web` | Own code of queve-nano | The page of projects and keys, the personal budget, and blocking the keys of whoever leaves |

## AI services

The ones of *Web admin*, and:

| Service | What it is | What it is used for |
|---|---|---|
| `chat` | [LibreChat](https://www.librechat.ai) | The web chat |
| `ferretdb` | [FerretDB](https://github.com/FerretDB/FerretDB) | LibreChat only knows how to talk to MongoDB, which is not open source. FerretDB understands the same language, and stores in PostgreSQL |
| `documentdb` | PostgreSQL with the [DocumentDB](https://documentdb.io) extension | Where FerretDB stores: the conversations. It is another PostgreSQL because it needs that extension |

The optional [AI services](ai-services.md#install-them) have some more, and that page says which ones.

## Others

If you have chosen an [engine](engines.md) on this machine, `vllm`, `sglang` or `llama-cpp` loads the model in the GPU, or in the
memory, and generates the answers.

`certificate`, `identity`, `console`, `chat-key`, `chat-address` and the ones that end in `-database` prepare something at each
start, and end. It is normal that they are not running.

## If one of them stops

| It stops | What users notice |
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
own code, is in the [code overview](../../development/code-overview.md).
