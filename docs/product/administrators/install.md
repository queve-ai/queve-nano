# Install

## Before installing

**It only works on Linux.** You need Docker with Compose 2.24 or newer, and 20 GB of disk. Docker without root (*rootless*) does not work yet. Nothing else is installed on the machine.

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
| Certificate | Its own, which browsers do not know | Yours, or one from [Let's Encrypt](https://letsencrypt.org) |
| Listens | Only on this machine | Where you choose |
| Users, from *Web admin* | `alice` and `bob`, and `admin` for the dashboards | From your organization, or created by you |
| Projects | Examples, one of them with a key to try the API | None |

## How it is installed

One command downloads this version in the directory `queve-nano`, inside the one where you are, and installs it. It asks what it needs:

<!-- x-release-please-start-version -->

```bash
curl -fsSL https://raw.githubusercontent.com/queve-ai/queve-nano/main/install.sh | QUEVE_NANO_VERSION=0.11.0 sh
```

<!-- x-release-please-end -->

The commands of the next sections are the same one, with the answers already written. The first start takes several minutes, to
download the images.

Afterwards, everything is done with the script `queve-nano` of that directory, next to the configuration: see
[Operate](operate.md).

## Install a trial

<!-- x-release-please-start-version -->

```bash
curl -fsSL https://raw.githubusercontent.com/queve-ai/queve-nano/main/install.sh \
  | QUEVE_NANO_VERSION=0.11.0 sh -s -- --deployment trial
```

<!-- x-release-please-end -->

It is the edition *AI services*, and needs about 5 GB of memory. For a smaller one, add `--edition models-api` or
`--edition web-admin`. Then follow the [first steps](first-steps.md), that have a part for each edition. The model is small, so its answers are simple. If Docker can
use an NVIDIA GPU, the trial takes a better one, of about 2 GB.

> [!WARNING]
> Not tested yet: the trial on a GPU.

A trial cannot become a production deployment. Install another one, in another directory.

## Install for production

Read the part of your edition **and the ones before it**: each one only says what it adds.

> [!WARNING]
> Not tested yet, in a deployment with a public name: the certificates of the real Let's Encrypt, and the provider of an organization. Each version is tested
> with Pebble, the server that Let's Encrypt publishes for it, and with a provider that is not Keycloak.

### Models API Edition

Change the address and the email for yours:

<!-- x-release-please-start-version -->

```bash
curl -fsSL https://raw.githubusercontent.com/queve-ai/queve-nano/main/install.sh \
  | QUEVE_NANO_VERSION=0.11.0 sh -s -- --deployment production --edition models-api \
  --base-url https://ai.example.org --certificate-email admin@example.org
```

<!-- x-release-please-end -->

The platform listens on port 443 of all the addresses of the machine, or only on the one of `--bind-address`. Docker publishes it
even if the firewall of the machine closes it: to let only some networks in, see [Who can reach it](#who-can-reach-it).

#### Certificate

- **`--certificate letsencrypt`**, or only `--certificate-email`: the name must point to the machine, and port 443 must be
  reachable from the Internet.
- **`--certificate files`**: put `tls.crt`, with its intermediate certificates, and `tls.key` in
  the directory `queve-nano/certificates`, that you create before installing. To renew it, replace them and run `./queve-nano start`.
- **`--certificate internal`**: its own, which browsers do not know.

#### Engine

With a GPU on this machine, add `--engine vllm --model Qwen/Qwen3-8B --model-name qwen3-8b` to the command, and the engine
starts together with the platform: see [the options of each engine](engines.md#the-options-of-each-engine), which go in `ENGINE_ARGS`, in `.env`.
Without `--engine`, add the models of other machines or of a provider in the
[administration](models.md#add-a-model).

#### Alerts

`--alerts-to` is who receives a message if something fails: see [Alerts](alerts.md#choose-who-receives-them) for the rest of its
options. Without it, nobody does.

#### Projects and keys

In the Models API Edition, administrators manage the projects, their budgets and the keys in the web page of [LiteLLM](https://www.litellm.ai). There is no page of
queve-nano for the projects, and users have neither accounts nor pages: they only receive a key.

[Projects and keys in LiteLLM](projects-in-litellm.md) explains how to do it.

### Web Admin Edition

It adds the sign-in and the page of the projects, so it needs to know who the users are:

<!-- x-release-please-start-version -->

```bash
curl -fsSL https://raw.githubusercontent.com/queve-ai/queve-nano/main/install.sh \
  | QUEVE_NANO_VERSION=0.11.0 sh -s -- --deployment production --edition web-admin \
  --base-url https://ai.example.org --certificate-email admin@example.org \
  --idp-issuer https://login.example.org/realms/people --idp-client-id queve-nano
```

<!-- x-release-please-end -->

#### Users

- **From your organization**, as in the command. Register a client in its identity provider (OpenID Connect), with
  this redirect address:
  `https://ai.example.org/auth/realms/nano/broker/organization/endpoint`. The secret of the
  client is asked for, or read from the variable `IDP_CLIENT_SECRET`.
- **Created by you**, with `--sign-in keycloak` in place of the two options of the provider. In the
  [administration](operate.md#administration) of [Keycloak](https://www.keycloak.org), choose the realm *queve-nano*, and in *Users* create each one, with their
  email and a password. In its API, and in the addresses, this realm is called `nano`. Nobody can register by themselves.

Each user has a personal budget of 5 credits a week. To change it, add `--personal-budget`.

#### Projects

Users see their projects and create their own keys in a page of queve-nano, `/portal`. Administrators create the projects, and
the owners of each one manage its members.

[Users, projects and spend](projects.md) explains how to do it.

### AI Services Edition

It adds the web chat, and is what is installed if you do not choose an edition. It does not need any other option:

<!-- x-release-please-start-version -->

```bash
curl -fsSL https://raw.githubusercontent.com/queve-ai/queve-nano/main/install.sh \
  | QUEVE_NANO_VERSION=0.11.0 sh -s -- --deployment production --edition ai-services \
  --base-url https://ai.example.org --certificate-email admin@example.org \
  --idp-issuer https://login.example.org/realms/people --idp-client-id queve-nano
```

<!-- x-release-please-end -->

The address of the platform opens the chat, and the page of the projects is in `/portal`. Users sign in in both with the
same account.

## Who can reach it

Docker publishes its ports apart from the firewall of the machine: closing port 443 in `ufw`, or in the `INPUT` chain of `iptables`, **does not close it**. If only some networks have to reach
the platform, their list goes in the chain `DOCKER-USER`, that Docker respects. Do it **before** installing.

1. Write this in `/usr/local/sbin/queve-nano-firewall`, with your network interface and your networks. `ip route get 192.0.2.1` says the interface, after `dev`:

    ```sh
    #!/bin/sh
    # Who reaches what Docker publishes on this machine.
    set -eu
    INTERFACE=eth0
    NETWORKS="192.0.2.0/24 198.51.100.7"

    iptables -N DOCKER-USER 2>/dev/null || true
    {
      echo "*filter"
      echo ":QUEVE-NANO - [0:0]"
      echo "-A QUEVE-NANO -m conntrack --ctstate RELATED,ESTABLISHED -j RETURN"
      for network in $NETWORKS; do echo "-A QUEVE-NANO -s $network -j RETURN"; done
      echo "-A QUEVE-NANO -j DROP"
      echo "COMMIT"
    } | iptables-restore --noflush
    iptables -C DOCKER-USER -i "$INTERFACE" -j QUEVE-NANO 2>/dev/null ||
      iptables -I DOCKER-USER -i "$INTERFACE" -j QUEVE-NANO
    ```

2. Write this in `/etc/systemd/system/queve-nano-firewall.service`. It runs before Docker, so nobody enters while the machine starts:

    ```ini
    [Unit]
    Description=Who reaches what Docker publishes
    Before=docker.service
    PartOf=docker.service

    [Service]
    Type=oneshot
    RemainAfterExit=yes
    ExecStart=/usr/local/sbin/queve-nano-firewall

    [Install]
    WantedBy=docker.service
    ```

3. Start it:

    ```bash
    sudo chmod 755 /usr/local/sbin/queve-nano-firewall
    sudo systemctl enable --now queve-nano-firewall
    ```

4. Check it from a machine of a network that is **not** in the list: `curl https://ai.example.org/healthz` must not answer. From the machine of the platform it always does.

- **Put also the machines that lend their GPU** in the list: they connect to port 443.
- **It is for everything that Docker publishes** on that interface, also other programs.
- **With `--certificate letsencrypt`**, the machines of Let's Encrypt have to reach port 443, and they do not say from where. Use [your own certificate](#certificate).
- **To change the list**, edit it and run `sudo systemctl restart queve-nano-firewall`.
- **If something loads the firewall of the machine again**, such as `netfilter-persistent`, all these rules are lost, and the ones of Docker too. Run `sudo systemctl restart docker` after it: this script runs again before Docker.
- **It is only for IPv4.** If the machine also has a public IPv6 address, install with `--bind-address` and its IPv4 address.

## After it

With any edition, ask for `https://ai.example.org/healthz` to check that the platform answers, and keep [a copy of `.env`](configuration.md) in a safe place: it has the passwords, and
without it the data cannot be read.

## Install again with the same options

The answers of an installation are in its file `.env`. If there is one in the directory `queve-nano` before installing, the
script uses it and does not ask anything:

<!-- x-release-please-start-version -->

```bash
mkdir -p queve-nano && cp my-options.env queve-nano/.env
curl -fsSL https://raw.githubusercontent.com/queve-ai/queve-nano/main/install.sh | QUEVE_NANO_VERSION=0.11.0 sh
```

<!-- x-release-please-end -->

What to put in it depends on what you want:

- **To install several platforms that are alike**, only the options, without the passwords. The script generates different ones for each
  platform, and completes the file. For example:

    ```bash
    DEPLOYMENT=production
    EDITION=models-api
    BASE_URL=https://ai.example.org
    CERTIFICATE=letsencrypt
    CERTIFICATE_EMAIL=admin@example.org
    ```

- **To install the same platform again**, for example after deleting its data, the whole file, with its passwords. Do not use it for another
  platform: both would have the same ones.

[Configuration](configuration.md) says what the options are.

## Other ways to install it

**To read the script before running it**, download it and run it by yourself:

<!-- x-release-please-start-version -->

```bash
mkdir queve-nano && cd queve-nano
curl -fLO https://github.com/queve-ai/queve-nano/releases/download/v0.11.0/queve-nano
chmod +x queve-nano
./queve-nano install
```

<!-- x-release-please-end -->

**From a program**, write all the answers as parameters, and it does not ask anything. If one is missing, it fails and
names it. `./queve-nano install --help` lists them.

**To try what is in development**, run `QUEVE_NANO_VERSION=edge ./queve-nano install` with the script that you have downloaded.
