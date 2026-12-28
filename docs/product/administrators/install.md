# Install

> [!NOTE]
> In the `main` branch, this page may describe changes that are not released yet. The
> [README](../../../README.md) links to the documentation of the latest release.

There are two deployments:

| | [Trial](#install-a-trial) | [Production](#install-for-production) |
|---|---|---|
| For | Seeing how it works | Real use |
| People | `alice` and `bob` | From your organization, or created by you in Keycloak |
| Projects | Two examples | None |
| Certificate | Its own, which browsers do not know | Yours, or one from Let's Encrypt |
| Models | A small one, on this machine | The ones that you add, on this machine or on others |
| Listens | Only on this machine | Where you choose |

## Choose the layers

The platform has three layers, and each one needs the one below. Install only what you are going to use:

| Layer | What people have | What you do | Memory, about, without models |
|---|---|---|---|
| **Models** | The API, with a key that you give them | You create the projects and the keys, in LiteLLM | 1 GB |
| **Web** | Also a page, where they create their keys and manage their projects, with the account of the organization | You only create the projects | 2 GB |
| **Chat** | Also the web chat | | 2.5 GB |

And the models have three optional modules:

| Module | What it adds | By default, in production |
|---|---|---|
| `BATCHES` | The API of the [batches](batches.md), also of images, audio and video | Yes |
| `NODES` | The engines of [other machines](nodes.md), through a tunnel | No |
| `MONITORING` | Metrics, [dashboards](dashboards.md), [alerts](alerts.md) and, if you want, [logs](logs.md) | No |

A trial has everything. They are options of `.env`: `WEB`, `CHAT`, `BATCHES`, `NODES` and `MONITORING`. To add or remove one
later, change it to `yes` or `no` and run `./queve-nano start`. **Removing a layer does not delete its data**: if you choose
it again, everything comes back.

You need Linux, Docker with Compose 2.24 or newer, the memory of the table and, for a whole trial, about 4 GB in total and
15 GB of disk. Nothing else is installed on the machine.

## The script

Everything is done with one script. Download it in an empty directory, which will have the
configuration:

<!-- x-release-please-start-version -->

```bash
mkdir queve-nano && cd queve-nano
curl -fLO https://github.com/queve-ai/queve-nano/releases/download/v0.7.0/queve-nano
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
[first steps](first-steps.md). The model is small, so its answers are simple. If Docker can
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
- **Created by you**, with `--sign-in keycloak`. In the [administration](operate.md#administration) of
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

### Only the models

```bash
./queve-nano install --deployment production --base-url https://ai.example.org \
  --certificate-email admin@example.org --web no
```

There are neither accounts nor pages, and the address of the platform only answers the API. In the
[administration](operate.md#administration) of LiteLLM, which only listens on the machine itself:

1. [Add a model](models.md#add-a-model).
2. In *Teams*, create a team for each project, with its budget.
3. In *Virtual Keys*, create a key for each person or program, in its team, and send it to them.

With it, they use [the API](../users/api.md) and see [what is left](../users/api.md#what-is-left). If you are several
administrators, create in *Internal Users* one for each, with the role *Proxy Admin* and a password.

### Without the web chat

With `--chat no`, the address of the platform opens the page of the projects, and neither the
chat nor its databases run.

## After it

1. Sign in with your own account in the address of the platform, to check it. Without the web, ask for
   `https://ai.example.org/healthz`.
2. Keep [a copy of `.env`](operate.md#change-the-configuration) in a safe place.
3. [Add a model](models.md#add-a-model), if you have not chosen an engine.
4. [Create the first project](projects.md#create-a-project), or its [team](#only-the-models) without the web.
