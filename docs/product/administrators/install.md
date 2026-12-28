# Install

> [!NOTE]
> In the `main` branch, this page may describe changes that are not released yet. The
> [README](../../../README.md) links to the documentation of the latest release.

## Before installing

**It only works on Linux.** You need Docker with Compose 2.24 or newer, and 20 GB of disk. Nothing else is installed on the machine.

**Choose the edition.** Each one includes the previous one, and in production asks you for something more:

| Edition | What you prepare for production | Memory, without models |
|---|---|---|
| **[Models API](#models-api-edition)** | The address of the platform, its certificate and the models | 1.5 GB |
| **[Web admin](#web-admin-edition)** | Also how users sign in | 2.3 GB |
| **[AI services](#ai-services-edition)** | Nothing more | 3.0 GB |

[The editions](editions.md) compares them, and says which one is for you. You can [change it later](configuration.md#change-the-edition).

**Choose the deployment:**

| | [Trial](#install-a-trial) | [Production](#install-for-production) |
|---|---|---|
| For | Seeing how it works | Real use |
| Models | A small one, on this machine. It does not need a GPU | The ones that you add, on this machine or on others |
| Certificate | Its own, which browsers do not know | Yours, or one from Let's Encrypt |
| Listens | Only on this machine | Where you choose |
| Users, from *Web admin* | `alice` and `bob` | From your organization, or created by you |
| Projects, from *Web admin* | Two examples | None |

## The script

One command downloads this version in the directory `queve-nano`, and installs it:

<!-- x-release-please-start-version -->

```bash
curl -fsSL https://raw.githubusercontent.com/queve-ai/queve-nano/main/install.sh | QUEVE_NANO_VERSION=0.8.0 sh
```

<!-- x-release-please-end -->

It asks what it needs. The first start takes several minutes, to download the images.

Everything is done afterwards with the script `queve-nano` of that directory, next to the configuration. The rest of this guide
runs it there.

### Step by step

To read the script before running it:

<!-- x-release-please-start-version -->

```bash
mkdir queve-nano && cd queve-nano
curl -fLO https://github.com/queve-ai/queve-nano/releases/download/v0.8.0/queve-nano
chmod +x queve-nano
./queve-nano install
```

<!-- x-release-please-end -->

To try what is in development, run `QUEVE_NANO_VERSION=edge ./queve-nano install`.

### Without questions

Each question is also a parameter, for scripts: `./queve-nano install --help` lists them. If
one is missing, the installation fails and names it. The command of one line also takes them:

<!-- x-release-please-start-version -->

```bash
curl -fsSL https://raw.githubusercontent.com/queve-ai/queve-nano/main/install.sh | QUEVE_NANO_VERSION=0.8.0 sh -s -- --deployment trial
```

<!-- x-release-please-end -->

## Install a trial

```bash
./queve-nano install --deployment trial
```

It is the edition *AI services*, and needs about 5 GB of memory. For a smaller one, add `--edition models-api` or
`--edition web-admin`. Then follow the [first steps](first-steps.md), that have a part for each edition. The model is small, so its answers are simple. If Docker can
use an NVIDIA GPU, the trial takes a better one, of about 2 GB.

> [!WARNING]
> Not tested yet: the trial on a GPU.

A trial cannot become a production deployment. Install another one, in another directory.

## Install for production

Read the part of your edition **and the ones before it**: each one only says what it adds.

> [!WARNING]
> Not tested yet: signing in with a real external provider, certificates from Let's
> Encrypt, and running on arm64.

### Models API Edition

```bash
./queve-nano install --deployment production --edition models-api \
  --base-url https://ai.example.org --certificate-email admin@example.org
```

The platform listens on port 443 of all the addresses of the machine, or only on the one of `--bind-address`. Docker publishes it
even if the firewall of the machine closes it.

#### Certificate

- **`--certificate letsencrypt`**, or only `--certificate-email`: the name must point to the machine, and port 443 must be
  reachable from the Internet.
- **`--certificate files`**: put `tls.crt`, with its intermediate certificates, and `tls.key` in
  the directory `certificates`. To renew it, replace them and run `./queve-nano start`.
- **`--certificate internal`**: its own, which browsers do not know.

#### Engine

With a GPU on this machine, `--engine vllm --model Qwen/Qwen3-8B --model-name qwen3-8b` starts it
together with the platform: see [Engines](engines.md) for its options, which go in `.env`.
Without `--engine`, add the models of other machines or of a provider in the
[administration](models.md#add-a-model).

#### Alerts

`--alerts-to` is who receives a message if something fails: see [Alerts](alerts.md#choose-who-receives-them) for the rest of its
options. Without it, nobody does.

#### Projects and keys

In the Models API Edition, **administrators manage the projects and the keys in the web page of LiteLLM**. There is no page of
queve-nano for the projects, and users have neither accounts nor pages: they only receive a key.

That page is <http://127.0.0.1:4000/ui>. It only listens on the machine itself: [Administration](operate.md#administration)
says how to open it from another one, and its password. There:

1. [Add a model](models.md#add-a-model), if you have not chosen an engine.
2. In *Teams*, create a team for each project, with its budget.
3. In *Virtual Keys*, create a key for each user or program, in the team of its project, and send it to them.

With the key, users have [the API](../users/api.md), and can ask [what is left](../users/api.md#what-is-left).

If you are several administrators, create in *Internal Users* one for each, with the role *Proxy Admin* and a password.

To check that the platform answers, ask for `https://ai.example.org/healthz`.

### Web Admin Edition

It adds the sign-in and the page of the projects, so it needs to know who the users are:

```bash
./queve-nano install --deployment production --edition web-admin \
  --base-url https://ai.example.org --certificate-email admin@example.org \
  --idp-issuer https://login.example.org/realms/people --idp-client-id queve-nano
```

#### Users

- **From your organization**, as in the command. Register a client in its identity provider (OpenID Connect), with
  this redirect address:
  `https://ai.example.org/auth/realms/nano/broker/organization/endpoint`. The secret of the
  client is asked for, or read from the variable `IDP_CLIENT_SECRET`.
- **Created by you**, with `--sign-in keycloak` in place of the two options of the provider. In the
  [administration](operate.md#administration) of Keycloak, choose the realm `nano`, and in *Users* create each one, with their
  email and a password. Nobody can register by themselves.

Each user has a personal budget of 5 credits a week. To change it, add `--personal-budget`.

#### Projects

This edition has a page for the projects, `/portal`, where users create their own keys: you do not have to do it in LiteLLM. Sign in with your own account in the address of the platform, to
check it, and [create the first project](projects.md#create-a-project).

### AI Services Edition

It adds the web chat, and is what is installed if you do not choose an edition. It does not need any other option:

```bash
./queve-nano install --deployment production --edition ai-services \
  --base-url https://ai.example.org --certificate-email admin@example.org \
  --idp-issuer https://login.example.org/realms/people --idp-client-id queve-nano
```

The address of the platform opens the chat, and the page of the projects is in `/portal`. Users sign in in both with the
same account.

## After it

With any edition, keep [a copy of `.env`](configuration.md) in a safe place: it has the passwords, and
without it the data cannot be read.
