# Deployment

> [!NOTE]
> In the `main` branch, this page may describe changes that are not released yet. The
> [README](../../README.md) links to the documentation of the latest release.

You need Docker with Compose 2.34 or newer, about 4 GB of free memory and 15 GB of
disk. Nothing else is installed on the machine.

## Install

Choose a directory for the configuration. In these commands, `latest` can also be a
version, such as `0.2.0`, or `edge` for what is in development.

```bash
mkdir queve-nano && cd queve-nano
docker run --rm --pull always --user "$(id -u):$(id -g)" \
  --volume "$PWD:/config" --workdir /config queveai/queve-nano:latest init
docker compose up --detach --wait
```

The first start takes several minutes, to download the images. Without options it is a
**trial**: it only listens on this machine, at <https://127.0.0.1:8443>, with two test
people, `alice` and `bob`, and a small model whose answers are poor. The browser warns
about the certificate. [First steps](getting-started.md) explains how to use it.

`init` creates two files. `.env` has the options and the generated secrets: **keep a
copy in a safe place**, because without it the data cannot be read. `compose.yaml`
only points to the release on Docker Hub. Run every `docker compose` command in this
directory.

## Install for an organization

> [!WARNING]
> Not tested yet: signing in with a real external provider, certificates from Let's
> Encrypt, and running on arm64.

First, register a client in the identity provider of the organization (OpenID
Connect), with this redirect address:
`https://ai.example.org/auth/realms/nano/broker/organization/endpoint`. Then add these
options to `init`, and `--interactive --tty` to `docker run`, because it asks for the
secret of the client:

```bash
init --base-url https://ai.example.org --bind 0.0.0.0 --tls-email admin@example.org \
  --idp-issuer https://login.example.org/realms/people --idp-client-id queve-nano
```

- The name must point to the machine, and port 443 must be reachable from the
  Internet, to get the certificate from Let's Encrypt. Without `--tls-email`, Caddy
  creates one that browsers do not know.
- Docker publishes port 443 even if the firewall of the machine closes it.
- There are no test people and no model. Add the models in the administration of the
  gateway: see [Models](models.md).

## Administration

It only listens on the machine itself. From another one, open a tunnel with `ssh -L`.

| Service | Address | User and password | Documentation |
|---|---|---|---|
| LiteLLM: models, keys, budgets and spend | <http://127.0.0.1:4000/ui> | `admin`, `LITELLM_MASTER_KEY` | [Admin UI](https://docs.litellm.ai/docs/proxy/ui) |
| Keycloak: people and roles | <http://127.0.0.1:8081/auth/admin> | `admin`, `KEYCLOAK_ADMIN_PASSWORD` | [Administration guide](https://www.keycloak.org/docs/latest/server_admin/) |
| Prometheus: metrics of the gateway and the engines | <http://127.0.0.1:9090> | None | [Querying](https://prometheus.io/docs/prometheus/latest/querying/basics/) |

The metrics are kept for 30 days: change it with `METRICS_RETENTION`. They have neither
content nor people, keys or projects. In a deployment for an organization, Prometheus does not
collect the metrics of your engines yet, only those of the gateway.

## Change the configuration

`init` never changes a value that exists. Edit `.env` and run
`docker compose up --detach --wait` again. These values only have effect on the first
start, because they are stored in the databases: the base URL, the identity provider,
the passwords of the databases and of Keycloak, and the personal budget.

## Projects

A project has a weekly budget that its members share. Whoever creates a key in it spends from
that budget. To create one, its owners must have signed in at least once:

```bash
docker compose exec nano nano projects create physics-lab --name "Physics lab" \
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
  checked every 5 minutes, and `docker compose exec nano nano people check` does it now.

These options go in `.env`:

| Option | Default | What it is |
|---|---|---|
| `ALLOWED_EMAIL_DOMAINS` | All of them | Email domains that can use projects and keys, separated by commas |
| `PEOPLE_CHECK_SECONDS` | 300 | Seconds between two checks of the people |

## Batches

People can send [batches](api.md#batches) through the API. These options go in `.env`:

| Option | Default | What it is |
|---|---|---|
| `BATCH_PARALLEL` | 4 | Requests of batches running at the same time, for each model |
| `BATCH_PRICE` | 0.25 | Part of the normal price that they cost |
| `BATCH_MAX_REQUESTS` | 50000 | Requests in a file |
| `BATCH_MAX_MEGABYTES` | 100 | Size of a file |
| `BATCH_RETENTION_DAYS` | 7 | Days until the files and the results are deleted |

The files and the results are in PostgreSQL, and **their content is not encrypted**. Only the
keys of the batches that are running are encrypted. Leave free disk for them: several times
the size of the files that people send in a week.

## Upgrade

Read the [release notes](../../CHANGELOG.md) first. Then run the two commands of the
installation again, in the same directory: `init` adds what is missing and points to
the new release, and keeps everything else.

In Keycloak, a release only changes its own client, `nano`. It does it as `admin`, with
`KEYCLOAK_ADMIN_PASSWORD` of `.env`: if you change that password in Keycloak, change it there
too, or the platform does not start.

The first time that a release with personal projects starts, it creates one for each person,
about three per second. Until then, their chat does not answer. Opening `/portal` creates
your own at once.

## Remove

`docker compose down` stops the platform and keeps the data. With `--volumes` it also
deletes the data.
