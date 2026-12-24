# Design

## One set of services

The two deployments use the same Compose file. They only differ in the values of `.env`, so
that what people try is what they install later. Each optional service is a profile of Compose,
and `nano init` calculates the profiles from the options. Nobody has to know their names.

## The configuration

`.env` has two parts. The first one is for people:

| Option | Values |
|---|---|
| `DEPLOYMENT` | `trial` or `production`. It does not change after the installation |
| `BASE_URL`, `BIND_ADDRESS` | The address of the platform, and where it listens |
| `CERTIFICATE` | `internal`, `letsencrypt` or `files` |
| `SIGN_IN` | `keycloak` or `organization`, with the `IDP_` options |
| `CHAT` | `yes` or `no` |
| `ENGINE` | `none`, `llama-cpp`, `vllm` or `sglang`, with the `ENGINE_` options |

The second part has the secrets and the values that are calculated. `start` calculates them
again, so a change in the first part is always applied. The secrets are never changed.

- One file, and not another one for the secrets: `docker compose` only reads `.env` by itself,
  and it has to keep working without the script.
- Values that Keycloak keeps in its database, such as the address or the identity provider,
  are applied in each start by the service `identity`. It only writes what these options
  decide, and nothing that an administrator has added.

## People managed in Keycloak

It is the normal sign-in of Keycloak, instead of the redirection to the provider. The trial
uses it, so its simulated provider is no longer needed: it stays only in the tests. The
administrator creates the people in the console of Keycloak. There is no registration, and no
email until a mail server is configured.

## Certificates

`files` reads `certificates/tls.crt` and `certificates/tls.key`, next to `.env`. Replacing them
and running `start` renews them.

## Engines

The engine of the same machine is optional. It is the same recipe that is published for other
machines: `nano init` copies it as `engine.yaml`, and Compose joins both files (`COMPOSE_FILE`).
Its model is in the configuration of LiteLLM. The remote ones are added in LiteLLM, as now. With
`ENGINE=none` neither LiteLLM nor Prometheus know any engine.

In the trial, the script looks for an NVIDIA GPU that Docker can use. With one, it takes the
image of llama.cpp for CUDA and a better model; otherwise, a smaller model on CPU.

## Upgrades

- `upgrade` copies the databases to `backups/` before changing anything, and stops if it fails.
- Each release only upgrades from the previous one, and its migrations are removed in the next
  one. An installation from scratch does not run them.
- Continuous integration installs the last release with data, upgrades it and looks for the data.
- The copies are physical (`pg_basebackup`): a dump of DocumentDB restores without errors that
  matter, but without the conversations. `restore` goes back to one of them.
- A trial of 0.2.0 is not upgraded: its people are in a simulated provider that no longer exists.
- A new major version of PostgreSQL needs its own change: its files are not compatible.
