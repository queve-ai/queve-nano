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
| `./queve-nano project create` | [Creates a project](projects.md#create-a-project) |
| `./queve-nano node add` | [Adds another machine](nodes.md), and the other commands of the nodes |
| `./queve-nano people check` | Blocks now the keys of whoever is disabled in Keycloak |
| `./queve-nano uninstall` | [Removes it](#remove) |

The script only calls Docker Compose, so `docker compose` also works in that directory. If something
fails, see [Troubleshooting](troubleshooting.md).

## Administration

It only listens on the machine itself. From another one, open a tunnel with `ssh -L`.

| Service | Address | User and password | Documentation |
|---|---|---|---|
| LiteLLM: models, keys, budgets and spend | <http://127.0.0.1:4000/ui> | `admin`, `LITELLM_MASTER_KEY` | [Admin UI](https://docs.litellm.ai/docs/proxy/ui) |
| Keycloak: people and roles | <http://127.0.0.1:8081/auth/admin> | `admin`, `KEYCLOAK_ADMIN_PASSWORD` | [Administration guide](https://www.keycloak.org/docs/latest/server_admin/) |
| Komodo: engines of the [managed nodes](nodes.md#managed-from-the-platform), if there are | <http://127.0.0.1:9120> | `admin`, `KOMODO_ADMIN_PASSWORD` | [Komodo](https://komo.do/docs/intro) |
| Prometheus: metrics of the gateway and the engines | <http://127.0.0.1:9090> | None | [Querying](https://prometheus.io/docs/prometheus/latest/querying/basics/) |

The metrics are kept for 30 days: change it with `METRICS_RETENTION`. They have neither
content nor people, keys or projects. The ones of
engines on other machines, that are not [nodes](nodes.md#their-state-and-their-metrics), have to be
[added](engines.md#its-metrics).

## Change the configuration

The options are at the beginning of `.env`, each one explained. Change what you need and run
`./queve-nano start`: it checks them, and does not change anything if one is wrong. For example,
`BASE_URL` changes the address, and `CHAT=no` removes the chat.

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

## Upgrade

Read the [release notes](../../../CHANGELOG.md) first, and run `./queve-nano upgrade`. It copies
the databases to the directory `backups`, and goes to the latest version, or to the one that
you write after it. It adds to `.env` what is missing, and keeps everything else. To return to
the previous version, [restore the copy](#go-back).

**From 0.2.0**, which did not have the script, download it in the directory of the
configuration, as in the [installation](install.md#the-script), and run `./queve-nano upgrade`.
A trial of 0.2.0 cannot be upgraded: install another one. The volume `queve-nano_models` of
0.2.0 is no longer used: `docker volume rm queve-nano_models` frees its space.

In Keycloak, a release only changes its own client, `nano`. It does it as `admin`, with
`KEYCLOAK_ADMIN_PASSWORD` of `.env`: if you change that password in Keycloak, change it there
too, or the platform does not start.

The first time that a release with personal projects starts, it creates one for each person,
about three per second. Until then, their chat does not answer. Opening `/portal` creates
your own at once.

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
