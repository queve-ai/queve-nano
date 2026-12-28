# Operate

> [!NOTE]
> In the `main` branch, this page may describe changes that are not released yet. The
> [README](../../../README.md) links to the documentation of the latest release.

Every command is written in the directory of the installation.

## The commands

| Command | What it does |
|---|---|
| `./queve-nano start` | Starts it, or [applies the changes](#change-the-configuration) of `.env` |
| `./queve-nano stop` | Stops it, and keeps the data |
| `./queve-nano status` | Shows what is running |
| `./queve-nano logs [service]` | Follows the logs |
| `./queve-nano backup` | Copies the databases to the directory `backups` |
| `./queve-nano restore <copy>` | [Goes back](#go-back) to one of those copies |
| `./queve-nano upgrade [version]` | [Upgrades it](#upgrade) |
| `./queve-nano project create` | [Creates a project](projects.md#create-a-project), from *Web admin* |
| `./queve-nano node add` | [Adds another machine](nodes.md), and the other commands of the nodes, with `NODES=yes` |
| `./queve-nano people check` | Blocks now the keys of whoever is disabled in Keycloak, from *Web admin* |
| `./queve-nano uninstall` | [Removes it](#remove) |

The script only calls Docker Compose, so `docker compose` also works in that directory. If something
fails, see [Troubleshooting](troubleshooting.md).

Docker keeps the last 100 MB of the logs of each service, and they are lost when an upgrade creates it again. To
keep them and search in them, see [Logs](logs.md).

## Administration

It only listens on the machine itself. From another one, open a tunnel with `ssh -L`. LiteLLM is always there, and the others,
if your [edition](editions.md) has them: Keycloak, from *Web admin*; Komodo, with the managed nodes; and
Prometheus, with the monitoring.

| Service | Address | User and password | Documentation |
|---|---|---|---|
| LiteLLM: models, keys, budgets and spend | <http://127.0.0.1:4000/ui> | `admin`, `LITELLM_MASTER_KEY` | [Admin UI](https://docs.litellm.ai/docs/proxy/ui) |
| Keycloak: people and roles | <http://127.0.0.1:8081/auth/admin> | `admin`, `KEYCLOAK_ADMIN_PASSWORD` | [Administration guide](https://www.keycloak.org/docs/latest/server_admin/) |
| Komodo: engines of the [managed nodes](nodes.md#managed-from-the-platform), if there are | <http://127.0.0.1:9120> | `admin`, `KOMODO_ADMIN_PASSWORD` | [Komodo](https://komo.do/docs/intro) |
| Prometheus: metrics of the gateway and the engines | <http://127.0.0.1:9090> | None | [Querying](https://prometheus.io/docs/prometheus/latest/querying/basics/) |

The [dashboards](dashboards.md) draw the metrics, for whoever has the role, and the [alerts](alerts.md) say when
something fails.

The metrics are kept for 30 days: change it with `METRICS_RETENTION`. They have neither
content nor people, keys or projects. The ones of
engines on other machines, that are not [nodes](nodes.md#their-state-and-their-metrics), have to be
[added](engines.md#its-metrics).

## Change the configuration

The options are at the beginning of `.env`, each one explained. Change what you need and run
`./queve-nano start`: it checks them, and does not change anything if one is wrong. For example,
`BASE_URL` changes the address, and `CHAT=no` removes the chat. In the same way you
change the [edition or the modules](editions.md#change-the-edition-or-the-modules).

- After the options are the generated secrets. **Keep a copy of `.env` in a safe place**:
  without them the data cannot be read. Do not change them.
- `compose.yaml` is the platform, and each upgrade writes it again. Your own changes go in a
  `compose.override.yaml`.
- `DEPLOYMENT` cannot change.
- `PERSONAL_BUDGET` only changes the budget of whoever has the previous default.

> [!IMPORTANT]
> Removing the chat **does not delete the conversations**: they come back if you choose it
> again. To delete them for good, run `docker volume rm queve-nano_documentdb` after
> `./queve-nano start`.

## Many people at the same time

The gateway takes some 45 milliseconds of a processor for each request, whatever the engine. If many arrive at the same
instant, they wait for each other. With more processes they wait less: write `GATEWAY_WORKERS=4` in `.env`, and run
`./queve-nano start`.

| | 1 process | 4 processes |
|---|---|---|
| Added wait with 1 request | 0.05 s | 0.05 s |
| Added wait with 32 at the same instant | 1 s | 0.3 s |
| Requests in a second | 21 | 85 |
| Memory | 0.9 GB | 4.4 GB |

- **One is enough for a few dozen people.** Long answers do not need more: the wait is only before the first word.
- Do not write more than half of the processors of the machine.
- A blocked key stops at once in all of them. A change in the models takes up to 5 seconds, so pausing a node takes 10
  seconds more.

## Upgrade

Read the [release notes](../../../CHANGELOG.md) first, and run `./queve-nano upgrade`. It copies
the databases to the directory `backups`, and goes to the latest version, or to the one that
you write after it. It adds to `.env` what is missing, and keeps everything else. To return to
the previous version, [restore the copy](#go-back).

People can go on using the platform meanwhile. The gateway, the sign-in, the pages and the chat are replaced one by
one: the new container starts next to the old one, which finishes its answers and leaves. If the new one does not
work, the upgrade stops, shows its last messages, and the old one goes on. The files are already of the new version, so do
not stop the platform: repair what fails and run `./queve-nano start`, or [go back](#go-back).

- **It needs 1 GB of memory more** while it lasts.
- **It waits for the answers in progress**, 10 minutes at most. In the chat, it waits for a moment without any, 5
  minutes at most: then it cuts them, and what was already written stays.
- **What there is only one of stops for some seconds, if it changes**: the entry, the databases and the tunnel of the
  nodes. An engine on this machine loads its model again. The release notes say it.

The same happens with `./queve-nano start`, after a change in `.env`.

A release can be upgraded from any one with the same second number, or the previous one: to 0.9.2, from any 0.8 or 0.9.
From an older one, go through each second number: `./queve-nano upgrade 0.9.0`, and then the next one.

> [!IMPORTANT]
> **0.7 and the ones before cannot be upgraded to 0.8**, which has another structure: `upgrade` says so, and changes
> nothing. Install 0.8 in another directory, and create the projects and the keys again.

In Keycloak, a release only changes its own client, `nano`. It does it as `admin`, with
`KEYCLOAK_ADMIN_PASSWORD` of `.env`: if you change that password in Keycloak, change it there
too, or the platform does not start.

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
