# Deployment

> [!NOTE]
> In the `main` branch, this page may describe changes that are not released yet. The
> [README](../../README.md) links to the documentation of the latest release.

There are two deployments:

| | [Trial](#install-a-trial) | [Production](#install-for-production) |
|---|---|---|
| For | Seeing how it works | Real use |
| People | `alice` and `bob` | From your organization, or created by you in Keycloak |
| Projects | Two examples | None |
| Certificate | Its own, which browsers do not know | Yours, or one from Let's Encrypt |
| Models | A small one, on this machine | The ones that you add, on this machine or on others |
| Listens | Only on this machine | Where you choose |

You need Linux, Docker with Compose 2.24 or newer, about 4 GB of free memory and 15 GB of
disk (8 GB without the chat). Nothing else is installed on the machine.

## Install

Everything is done with one script. Download it in an empty directory, which will have the
configuration:

<!-- x-release-please-start-version -->

```bash
mkdir queve-nano && cd queve-nano
curl -fLO https://github.com/queve-ai/queve-nano/releases/download/v0.2.0/queve-nano
chmod +x queve-nano
./queve-nano install
```

<!-- x-release-please-end -->

It asks what it needs. The first start takes several minutes, to download the images. To try
what is in development, run `QUEVE_NANO_VERSION=edge ./queve-nano install`.

### Without questions

Each question is also a parameter, for scripts: `./queve-nano install --help` lists them. If
one is missing, the installation fails and names it.

## Install a trial

```bash
./queve-nano install --deployment trial
```

Open <https://127.0.0.1:8443>, accept the warning about the certificate, and follow the
[first steps](getting-started.md). The model is small, so its answers are simple. If Docker can
use an NVIDIA GPU, the trial takes a better one, of about 2 GB.

> [!WARNING]
> Not tested yet: the trial on a GPU.

A trial cannot become a production deployment. Install another one, in another directory.

## Install for production

```bash
./queve-nano install --deployment production --base-url https://ai.example.org \
  --certificate-email admin@example.org \
  --idp-issuer https://login.example.org/realms/people --idp-client-id queve-nano
```

> [!WARNING]
> Not tested yet: signing in with a real external provider, certificates from Let's
> Encrypt, and running on arm64.

Docker publishes port 443 even if the firewall of the machine closes it.

### People

- **From your organization.** Register a client in its identity provider (OpenID Connect), with
  this redirect address:
  `https://ai.example.org/auth/realms/nano/broker/organization/endpoint`. The secret of the
  client is asked for, or read from the variable `IDP_CLIENT_SECRET`.
- **Created by you**, with `--sign-in keycloak`. In the [administration](#administration) of
  Keycloak, choose the realm `nano`, and in *Users* create each person, with their email and a
  password. Nobody can register by themselves.

### Certificate

- **`--certificate letsencrypt`**: the name must point to the machine, and port 443 must be
  reachable from the Internet.
- **`--certificate files`**: put `tls.crt`, with its intermediate certificates, and `tls.key` in
  the directory `certificates`. To renew it, replace them and run `./queve-nano start`.
- **`--certificate internal`**: its own, which browsers do not know.

### Engine

With a GPU on this machine, `--engine vllm --model Qwen/Qwen3-8B --model-name qwen3-8b` starts it
together with the platform: see [Engines](engines.md) for its options, which go in `.env`.
Without `--engine`, add the models of other machines or of a provider in the
[administration](models.md#add-a-model).

### Without the web chat

With `--chat no`, the address of the platform opens the page of the projects, and neither the
chat nor its databases run.

## Operate

| Command | What it does |
|---|---|
| `./queve-nano start` | Starts it, or [applies the changes](#change-the-configuration) of `.env` |
| `./queve-nano stop` | Stops it, and keeps the data |
| `./queve-nano status` | Shows what is running |
| `./queve-nano logs [service]` | Follows the logs |
| `./queve-nano backup` | Copies the databases to the directory `backups` |
| `./queve-nano restore <copy>` | [Goes back](#go-back) to one of those copies |
| `./queve-nano upgrade [version]` | [Upgrades it](#upgrade) |
| `./queve-nano project create` | [Creates a project](#projects) |
| `./queve-nano node add` | [Uses the engine](nodes.md) of another machine |
| `./queve-nano people check` | Blocks now the keys of whoever is disabled in Keycloak |
| `./queve-nano uninstall` | [Removes it](#remove) |

The script only calls Docker Compose, so `docker compose` also works in that directory.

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
engines on other machines have to be [added](engines.md#its-metrics).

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

## Projects

A project has a weekly budget that its members share. Whoever creates a key in it spends from
that budget. To create one, its owners must have signed in at least once:

```bash
./queve-nano project create physics-lab --name "Physics lab" \
  --budget 100 --model llm-chat --owner alice@example.org
```

`--owner`, `--model` and `--label` can be repeated. Without `--model`, the project can use all
the models. The budget is in credits, and is renewed on Mondays.

A project is a team of LiteLLM. Change its budget, its models or its members in its
[administration](#administration): the changes are immediate. The owners are the identifiers
in `owners`, in the metadata of the team.

In `/portal`, people see their projects and create their keys, and the owners manage the
members: see the [guide for owners](projects.md). The page is in English and Spanish.

- Removing a member deletes their keys of that project.
- Disabling a person in Keycloak blocks all their keys, and enabling them unblocks them. It is
  checked every 5 minutes, and `./queve-nano people check` does it now.

These options go in `.env`:

| Option | Default | What it is |
|---|---|---|
| `ALLOWED_EMAIL_DOMAINS` | All of them | Email domains that can use projects and keys, separated by commas |
| `PEOPLE_CHECK_SECONDS` | 300 | Seconds between two checks of the people |

## Batches

People can send [batches](api.md#batches) through the API. These options go in `.env`:

| Option | Default | What it is |
|---|---|---|
| `BATCH_PARALLEL` | 4 | Requests of batches running at the same time, for each model. **With a GPU, raise it**: see below |
| `BATCH_PRICE` | 0.25 | Part of the normal price that they cost |
| `BATCH_MAX_REQUESTS` | 50000 | Requests in a file |
| `BATCH_MAX_MEGABYTES` | 100 | Size of a file |
| `BATCH_RETENTION_DAYS` | 7 | Days until the files and the results are deleted |

The default is for the trial. A GPU attends many requests at a time, and with only 4 a batch leaves it
almost idle: with one of 24 GB and vLLM, a batch did 3 requests per second with 4, and 13 with 32. vLLM
and SGLang give way to the chat also with a large number.

The files and the results are in PostgreSQL, and **their content is not encrypted**. Only the
keys of the batches that are running are encrypted. Leave free disk for them: several times
the size of the files that people send in a week.

## Upgrade

Read the [release notes](../../CHANGELOG.md) first, and run `./queve-nano upgrade`. It copies
the databases to the directory `backups`, and goes to the latest version, or to the one that
you write after it. It adds to `.env` what is missing, and keeps everything else. To return to
the previous version, [restore the copy](#go-back).

**From 0.2.0**, which did not have the script, download it in the directory of the
configuration, as in the [installation](#install), and run `./queve-nano upgrade`.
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
