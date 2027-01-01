# Operate

Every command is written in the directory of the installation.

## The commands

| Command | What it does |
|---|---|
| `./queve-nano start` | Starts it, or [applies the changes](configuration.md) of `.env` |
| `./queve-nano stop` | Stops it, and keeps the data |
| `./queve-nano status` | Shows what is running |
| `./queve-nano logs [service]` | Follows the logs |
| `./queve-nano backup` | Copies the databases to the directory `backups` |
| `./queve-nano restore <copy>` | [Goes back](#go-back) to one of those copies |
| `./queve-nano upgrade [version]` | [Upgrades it](#upgrade) |
| `./queve-nano project create` | [Creates a project](projects.md#create-a-project), from *Web admin* |
| `./queve-nano node add` | [Adds another machine](nodes.md), and the other commands of the nodes |
| `./queve-nano people check` | Blocks now the keys of whoever is disabled in [Keycloak](https://www.keycloak.org), from *Web admin* |
| `./queve-nano uninstall` | [Removes it](#remove) |

The script only calls [Docker Compose](https://docs.docker.com/compose/), so `docker compose` also works in that directory. If something
fails, see [Troubleshooting](troubleshooting.md).

To search in the logs of every service, see [Logs](logs.md).

## Administration

Most of the work is done with the commands of above, and in the web pages of some services. All of them come already configured.

**All these pages, except Grafana, only listen on the machine of the platform.** To open them from your computer, make a tunnel first, and then use the same addresses:

```bash
ssh -L 4000:127.0.0.1:4000 -L 8081:127.0.0.1:8081 you@ai.example.org
```

### The ones that you will use

| Page | For | Address | User and password, in `.env` |
|---|---|---|---|
| [LiteLLM](https://www.litellm.ai) | Models, projects, keys, budgets and spend | <http://127.0.0.1:4000/ui> | `admin`, `LITELLM_MASTER_KEY` |
| [Keycloak](https://www.keycloak.org), from *Web admin* | Users, and who is an administrator | <http://127.0.0.1:8081/auth/admin> | `admin`, `KEYCLOAK_ADMIN_PASSWORD` |
| [Grafana](https://grafana.com/oss/grafana/) | How the platform is, and how it has been | `/grafana`, in the address of the platform | [Your account](dashboards.md) |
| [VictoriaLogs](https://victoriametrics.com/products/victorialogs/) | [Searching in the logs](logs.md) of every service | <http://127.0.0.1:9428/select/vmui> | None |

**LiteLLM** has the models and what is spent. What you do there is explained in [Manage the models](models.md), and in the projects [in LiteLLM](projects-in-litellm.md)
or [in queve-nano](projects.md):

![The models of LiteLLM, with the name and the price of each one](../images/litellm-models.png)

**Keycloak** has the users, in the realm *queve-nano*. You only need it to [create or disable one](projects.md#users), or to [let them see the
dashboards](dashboards.md#who-sees-them):

![A user in Keycloak, with the switch to disable them](../images/keycloak-user.png)

**Grafana** is where to look if something is slow. [Dashboards](dashboards.md) explains it, and the [alerts](alerts.md) say when something fails, without
looking:

![The dashboard of the platform, with the requests, the tokens and the time of each answer](../images/dashboards.png)

### The ones that you do not need

They work for the others. You would only open them to investigate a problem:

| Page | What it does for the platform | Use instead | Address | User and password, in `.env` |
|---|---|---|---|---|
| [Komodo](https://komo.do) | Starts the engines of the [managed nodes](nodes.md#managed-from-the-platform) | `./queve-nano node` | <http://127.0.0.1:9120> | `admin`, `KOMODO_ADMIN_PASSWORD` |
| [Prometheus](https://prometheus.io) | Stores the metrics | Grafana | <http://127.0.0.1:9090> | None |

**Do not change anything in Komodo**: the platform does not know what is done there, and the next `node engine` writes over it.

Prometheus keeps the metrics for 30 days: change it with `METRICS_RETENTION`. They have neither
content nor users, keys or projects. The ones of
engines on other machines, that are not [nodes](look-after-nodes.md#their-state-and-their-metrics), have to be
[added](engines.md#its-metrics).

## Many users at the same time

The gateway takes some 45 milliseconds of a processor for each request, whatever the engine. If many arrive at the same
instant, they wait for each other. With more processes they wait less: write `GATEWAY_WORKERS=4` in `.env`, and run
`./queve-nano start`.

| | 1 process | 4 processes |
|---|---|---|
| Added wait with 1 request | 0.05 s | 0.05 s |
| Added wait with 32 at the same instant | 1 s | 0.3 s |
| Requests in a second | 21 | 85 |
| Memory | 0.9 GB | 4.4 GB |

- **One is enough for a few dozen users who chat.** Long answers do not need more: the wait is only before the first word.
- **Applications need more before.** Searching in documents, for example, makes many small requests for each question. With 20 users at once in several applications, 4 processes answered twice as many requests, and the usual wait went from 4 seconds to 2.
- **Look first at the free memory**, with `free -h`: each process needs some 1.2 GB more.
- Do not write more than half of the processors of the machine.
- A blocked key stops at once in all of them. A change in the models takes up to 5 seconds, so pausing a node takes 10
  seconds more.

## Upgrade

Read the [release notes](https://github.com/queve-ai/queve-nano/blob/main/CHANGELOG.md) first, and run `./queve-nano upgrade`. It copies
the databases to the directory `backups`, and goes to the latest version, or to the one that
you write after it. It adds to `.env` what is missing, and keeps everything else. To return to
the previous version, [restore the copy](#go-back).

Users can go on using the platform meanwhile. The gateway, the sign-in, the pages and the chat are replaced one by
one: the new container starts next to the old one, which finishes its answers and leaves. If the new one does not
work, the upgrade stops, shows its last messages, and the old one goes on. The files are already of the new version, so do
not stop the platform: repair what fails and run `./queve-nano start`, or [go back](#go-back).

- **It needs 1 GB of memory more** while it lasts.
- **It waits for the answers in progress**, 10 minutes at most. In the chat, it waits for a moment without any, 5
  minutes at most: then it cuts them, and what was already written stays.
- **What there is only one of stops for some seconds, if it changes**: the entry, the databases and the tunnel of the
  nodes. An engine on this machine loads its model again. The release notes say it.
- **If the tunnel stops, the nodes connect again by themselves.** Until then nobody can use their models: from some seconds to a minute.

The same happens with `./queve-nano start`, after a change in `.env`.

A release can be upgraded from any one with the same second number, or the previous one: to 0.10.2, from any 0.9 or 0.10.
From an older one, go through each second number: `./queve-nano upgrade 0.10.0`, and then the next one.

> [!IMPORTANT]
> **0.7 and the ones before cannot be upgraded to 0.8**, which has another structure: `upgrade` says so, and changes
> nothing. Install 0.8 in another directory, and create the projects and the keys again.

In Keycloak, a release only changes its own client, `nano`. It does it as `admin`, with
`KEYCLOAK_ADMIN_PASSWORD` of `.env`: if you change that password in Keycloak, change it there
too, or the platform does not start.

> [!CAUTION]
> With the optional [AI services](ai-services.md#where-the-data-are), this copy does not have the files of the users, nor the keys that open
> part of their data. Copy them apart.

### Go back

If an upgrade fails, go back to the copy that it made, with its version and its configuration.
**What has been written since then is lost**, so it asks you first:

```bash
./queve-nano restore backups/20270101-100000
```

The copies stay on this machine, and nothing deletes the old ones. They have the secrets of `.env`
and the conversations: protect them.

## Remove

`./queve-nano uninstall` removes the platform and keeps the data, that `./queve-nano start` uses
again. With `--delete-data` it also deletes the data, after asking you.
