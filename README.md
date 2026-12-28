# queve-nano

A local AI platform, that shares the compute of your GPUs among many people: those of a university, a research centre or a
company. The models run on your machines, and each person and each project has a budget to use them. It is built from
open-source components, with the minimum amount of own code.

## Three editions

Each one offers more services than the previous one, and includes it. In return, it has more own code, and needs more to
run. Install the one that you need, and change it later with one option:

| Edition | What people have | Own code, in lines | Services that run | Memory, without models |
|---|---|---|---|---|
| **[Models API](#models-api)** | The API of the models, with keys that you give them | 1,300 | 4 | 0.9 GB |
| **[Web admin](#web-admin)** | Also a page where they enter with the account of the organization, and create their keys | 3,500 | 6 | 1.7 GB |
| **[AI services](#ai-services)** | Also services for people who do not program. For now, a web chat | 3,600 | 9 | 2.4 GB |

The figures are approximate. Each edition also has **optional modules**, that you turn on and off, and only the chat is counted above:
*Batches* has 1,050 lines more, *Nodes* 1,400, and *Monitoring* none. [The editions][editions] compares them in detail.

## Install it

You need Linux, [Docker](https://docs.docker.com/engine/install/) with Compose 2.24 or newer, and 15 GB of disk. A trial with
everything needs about 4 GB of free memory.

```bash
curl -fsSL https://raw.githubusercontent.com/queve-ai/queve-nano/main/install.sh | sh
```

It asks what it needs, and leaves everything in the directory `queve-nano`. A trial has example people and projects, and only
listens on your machine. The first start takes several minutes. The [first steps][first-steps]
say what to do then, and [Install][install], how to do it for production or step by step.

## Features

### Models API

The base, that all the editions have:

- **API compatible with OpenAI's** ([LiteLLM](https://docs.litellm.ai)). What can wait costs less, with flexible requests.
- **Your own models**, with recipes for [vLLM](https://docs.vllm.ai), [SGLang](https://docs.sglang.io) and
  [llama.cpp](https://github.com/ggml-org/llama.cpp), and also those of a provider if you want. The trial brings a small
  model that runs without a GPU.
- **Projects and keys with a budget**, that you manage in LiteLLM. With its key, a program knows how much is left.
- **Privacy.** Prompts and answers are not in the usage records, the logs or the metrics.
- **One script** installs, operates and upgrades it, for a trial or for production, with questions or without them. Each
  upgrade copies the databases first, so you can go back, and people can go on using the platform meanwhile.

With its optional modules:

- ***Nodes*: the GPUs of other machines**, without opening any port on them, with their own engine or with one that you choose from the
  platform. You choose their hours and which projects use them, and their owner can go first or take the machine back at
  any time. On those machines, their owner could read the requests that arrive.
- ***Batches*: many requests that can wait**, for even less, and also **images, speech, music, transcription and video**, with
  their own prices. The files are deleted after 7 days, or 14 those that people upload.
- ***Monitoring*: dashboards** ([Grafana](https://grafana.com/oss/grafana/)) with the use of the models and the state of the
  engines, without names of people, and **alerts** by email, or in Slack, Teams and others. The logs of every service can be
  kept in one place, to search in them ([VictoriaLogs](https://docs.victoriametrics.com/victorialogs/)).

### Web admin

All the above, and:

- **Sign-in** with the provider of your organization, through OpenID Connect, or with accounts that you create in
  [Keycloak](https://www.keycloak.org). Whoever leaves the organization cannot go on using their keys.
- **A page of projects**, in English and Spanish, where the members create their own keys, and the owners invite people and
  limit what each one spends.
- **Personal budget.** Everyone has one for their own keys, renewed every week.

### AI services

All the above, and:

- **Web chat** (module *Chat*; [LibreChat](https://www.librechat.ai)). People enter with the same account, choose a model, and
  spend from their personal budget. Their conversations are stored until they delete them.

## Documentation

<!-- x-release-please-start-version -->

**[Documentation of the latest release, 0.8.0][docs]**, with a guide for whoever uses
it, for whoever administers it, and for whoever lends a machine to it.

[docs]: https://github.com/queve-ai/queve-nano/tree/v0.8.0/docs/product
[editions]: https://github.com/queve-ai/queve-nano/tree/v0.8.0/docs/product/administrators/editions.md
[first-steps]: https://github.com/queve-ai/queve-nano/tree/v0.8.0/docs/product/administrators/first-steps.md
[install]: https://github.com/queve-ai/queve-nano/tree/v0.8.0/docs/product/administrators/install.md

<!-- x-release-please-end -->

[What each feature costs in own code, and why](docs/development/own-code.md) says what you would
lose without it. What changes in each version is in the
[releases](https://github.com/queve-ai/queve-nano/releases).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) and, for vulnerabilities, the
[security policy](SECURITY.md).

## License

[Apache License 2.0](LICENSE)

## How it is developed

> [!WARNING]
> **An AI agent develops this project, and no person reviews every change in
> detail.** The agent writes the code, the tests and the documentation, and merges
> its own pull requests when the automated checks pass. The developer sets the
> requirements, takes the main decisions and tests the result from time to time.
> Take this into account before you use it: review the code and the configuration
> yourself, above all if you are going to expose it or give it real data. It comes
> [without warranty](LICENSE). [How it is developed](docs/development/process.md).
