# queve-nano

An AI gateway with budgets for a whole community, such as a university, a
research centre or a company, built from open-source components with the minimum
amount of own code.

> [!WARNING]
> **An AI agent develops this project, and no person reviews every change in
> detail.** The agent writes the code, the tests and the documentation, and merges
> its own pull requests when the automated checks pass. The developer sets the
> requirements, takes the main decisions and tests the result from time to time.
> Take this into account before you use it: review the code and the configuration
> yourself, above all if you are going to expose it or give it real data. It comes
> [without warranty](LICENSE). [How it is developed](docs/development/process.md).

## Choose your edition

There are three editions, and each one has everything that the previous one has. Install the one that you need, and change it later
with one option:

| Edition | What people have | Services | Memory, about, without models |
|---|---|---|---|
| **Models API** | The API, with projects, budgets and keys that you manage in [LiteLLM](https://docs.litellm.ai) | 4 | 0.9 GB |
| **Web admin** | Also a page where they see their projects and create their keys, with the single sign-on of the organization | 6 | 1.7 GB |
| **AI services** | Also services for people who do not program. For now, a web chat | 9 | 2.4 GB |

Each one has **optional modules**, that you turn on and off: batches, nodes and monitoring from the first one, and the chat in the
last one. The code of each edition is a [directory](layers) that does not know the larger ones, so you can also make a fork with
only what you need.

## Features

Each one says its module, or from which edition it is, if it is not in all of them.

- **Web chat** (*AI services*, module *Chat*; [LibreChat](https://www.librechat.ai)): people sign in with the account
  of their organization, choose a model and keep their conversations.
- **API compatible with OpenAI's** ([LiteLLM](https://docs.litellm.ai)), also for
  flexible requests, which cost less because they can wait. With its key, a program knows how much is left.
- **Batches** (module *Batches*), which cost even less.
- **Images, speech, music, transcription and video** (module *Batches*), with their own prices. What takes long goes in a batch.
- **Personal budget** (from *Web admin*). Everyone has one for their own keys and the chat, renewed every
  week.
- **Projects** with a shared budget. From *Web admin*, their owners invite people and can limit what
  each member spends, and the members create their own keys. It is done in a web page, in
  English and Spanish.
- **Your own models or a provider's**, with recipes for
  [vLLM](https://docs.vllm.ai), [SGLang](https://docs.sglang.io) and
  [llama.cpp](https://github.com/ggml-org/llama.cpp). The trial brings a small model that
  runs without a GPU.
- **Machines of other people** (module *Nodes*) can lend their GPU, without opening any port: with their own
  engine, or with one that you choose from the platform. You choose their hours and which
  projects use them, and their owner can go first or take the machine back at any time. On
  those machines, their owner could read the requests that arrive.
- **Sign-in** (from *Web admin*) with the provider of your organization, through OpenID Connect, or with
  accounts that you create in [Keycloak](https://www.keycloak.org).
- **Privacy.** Prompts and answers are not in the usage records, the logs or the metrics.
  Only two things are stored: the conversations of the chat, until their owner deletes them,
  and the files of the batches, for 7 days, or 14 those that people upload.
- **Dashboards** (module *Monitoring*; [Grafana](https://grafana.com/oss/grafana/)) with the use of the models and the state of the
  engines, without names of people.
- **Alerts** (module *Monitoring*) by email, or in Slack, Teams and others, if something fails. The logs of every service can be kept
  in one place, to search in them ([VictoriaLogs](https://docs.victoriametrics.com/victorialogs/)).
- **One script** installs, operates and upgrades it, for a trial or for production, with
  questions or without them. Each upgrade copies the databases first, so you can go back, and people can go on using
  the platform meanwhile.

## Try it

You need Linux, [Docker](https://docs.docker.com/engine/install/) with Compose 2.24 or newer,
about 4 GB of free memory and 15 GB of disk. In an empty directory:

```bash
curl -fLO https://github.com/queve-ai/queve-nano/releases/latest/download/queve-nano
chmod +x queve-nano
./queve-nano install
```

It asks what it needs. A trial has example people and projects, and only listens on your
machine. The first start takes several minutes. Then open <https://127.0.0.1:8443>, accept the
warning about the certificate and sign in as `alice`, with the `DEV_USER_PASSWORD` that is in
`.env`.

## Documentation

<!-- x-release-please-start-version -->

**[Documentation of the latest release, 0.8.0][docs]**, with a guide for whoever uses
it, for whoever administers it, and for whoever lends a machine to it.

[docs]: https://github.com/queve-ai/queve-nano/tree/v0.8.0/docs/product

<!-- x-release-please-end -->

[What each feature costs in own code, and why](docs/development/own-code.md) says what you would
lose without it. What changes in each version is in the
[releases](https://github.com/queve-ai/queve-nano/releases).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) and, for vulnerabilities, the
[security policy](SECURITY.md).

## License

[Apache License 2.0](LICENSE)
