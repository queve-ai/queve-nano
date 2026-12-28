# queve-nano

A local AI platform, that shares the compute of your GPUs among many users: those of a university, a research centre or
a company. The models run on your machines, and each user and each project has a budget to use them. It is built from
open-source components, with the minimum amount of own code.

## Three editions

Each one offers more services than the previous one, and includes it. In return, it has more own code, and needs more to
run. Install the one that you need, and change it later with one option. **Administrators** install and operate the
platform, and **users** use its models:

| Edition | What it offers | Own code, in lines | Services that run | Memory, without models |
|---|---|---|---|---|
| **[Models API](#models-api)** | The API of the models. Administrators create the projects and the keys, and give them to the users | 1,300 | 4 | 0.9 GB |
| **[Web admin](#web-admin)** | Also a web page. Users sign in with the account of their organization, and create their own keys | 3,500 | 6 | 1.7 GB |
| **[AI services](#ai-services)** | Also services based on AI with an interactive interface, that users can use without technical knowledge. For now, a web chat | 3,600 | 9 | 2.4 GB |

The figures are approximate. Each edition also has **optional modules**, that administrators turn on and off, and only
the chat is counted above: *Batches* has 1,050 lines more, *Nodes* 1,400, and *Monitoring* none. [The
editions][editions] compares them in detail.

## Install it

**It only works on Linux.** You need [Docker](https://docs.docker.com/engine/install/) with Compose 2.24 or newer, and 15 GB
of disk.

```bash
curl -fsSL https://raw.githubusercontent.com/queve-ai/queve-nano/main/install.sh | sh
```

It leaves everything in the directory `queve-nano`, and the first thing that it asks is which of these two you want:

| | Trial | Production |
|---|---|---|
| **For** | Seeing how it works, on your own computer | Real use, by the users of your organization |
| **Models** | A small one, included. **It does not need a GPU** | The ones that you choose, on your GPUs or from a provider |
| **Users and projects** | Examples, already created | Yours |
| **Who can enter** | Only you, from the same machine | Whoever reaches the address that you give it, such as `https://ai.example.org` |
| **Memory** | About 4 GB, with everything | The one of the edition, and the one of your models |

A trial cannot become a production deployment later: install that one apart. The [first steps][first-steps] show what to do
with a trial, and [Install][install] explains the options of production.

## Features

### Models API

The base, that all the editions have:

- **API compatible with OpenAI's** ([LiteLLM](https://docs.litellm.ai)). What can wait costs less, with flexible
  requests.
- **Models on your own machines**, with recipes for [vLLM](https://docs.vllm.ai), [SGLang](https://docs.sglang.io) and
  [llama.cpp](https://github.com/ggml-org/llama.cpp), and also those of an external provider. Administrators choose
  which ones there are. The trial brings a small model that runs without a GPU.
- **Projects and keys with a budget**, that administrators manage in LiteLLM. With their key, users can ask how much is
  left.
- **Privacy.** Prompts and answers are not in the usage records, the logs or the metrics.
- **One script** installs, operates and upgrades it. Each upgrade copies the databases first, so administrators can go back,
  and users can go on using the platform meanwhile.

With its optional modules:

- ***Nodes*: the GPUs of other machines**, without opening any port on them, with their own engine or with one that
  administrators choose from the platform. Administrators choose their hours and which projects use them, and the owner
  of each machine can go first or take the machine back at any time. The owner could read the requests that reach it.
- ***Batches*: many requests that can wait**, at a lower price than the interactive use. Besides text and images, they accept
  requests that the batches of OpenAI do not support: **speech, music, transcription and video**. The files are deleted
  after 7 days, or 14 those that users upload.
- ***Monitoring*: dashboards** ([Grafana](https://grafana.com/oss/grafana/)) with the use of the models and the state of
  the engines, without names of users, and **alerts** for administrators by email, or in Slack, Teams and others. The
  logs of every service can be kept in one place, to search in them
  ([VictoriaLogs](https://docs.victoriametrics.com/victorialogs/)).

### Web admin

All the above, and:

- **Sign-in** of the users with the provider of their organization, through OpenID Connect, or with accounts that
  administrators create in [Keycloak](https://www.keycloak.org). Users who leave the organization cannot go on using
  their keys.
- **A page of projects**, in English and Spanish, where users create their own keys. Administrators create the projects,
  and choose the users who own them. The owners invite other users, and limit what each one spends.
- **Personal budget.** Each user has one for their own keys, renewed every week.

### AI services

All the above, and services based on AI that have an interactive interface, so that users can use them in the browser without
technical knowledge: neither keys, nor programs. For now there is one:

- **Web chat** (module *Chat*; [LibreChat](https://www.librechat.ai)). Users sign in with the same account, choose a
  model, and spend from their personal budget. Their conversations are stored until they delete them.

## Documentation

<!-- x-release-please-start-version -->

**[Documentation of the latest release, 0.8.0][docs]**. Go directly to what you need:

| For | Pages |
|---|---|
| **Administrators: start** | [The editions][editions] · [Install][install] · [First steps][first-steps] |
| **Administrators: models and GPUs** | [Models][models] · [Engines][engines] · [Tested models][tested-models] · [Nodes][nodes] · [Batches][batches] |
| **Administrators: users and projects** | [Projects, users and budgets][projects] |
| **Administrators: operation** | [Copies and upgrades][operate] · [Dashboards][dashboards] · [Alerts][alerts] · [Logs][logs] · [The services][services] · [Troubleshooting][troubleshooting] |
| **Users** | [What you can do][users] · [The API][api] · [Projects and keys][keys] · [Manage a project][manage-a-project] · [The web chat][chat] |
| **Owners of a node** | [Lend a machine][node-owners] |

[docs]: https://github.com/queve-ai/queve-nano/tree/v0.8.0/docs/product
[editions]: https://github.com/queve-ai/queve-nano/tree/v0.8.0/docs/product/administrators/editions.md
[install]: https://github.com/queve-ai/queve-nano/tree/v0.8.0/docs/product/administrators/install.md
[first-steps]: https://github.com/queve-ai/queve-nano/tree/v0.8.0/docs/product/administrators/first-steps.md
[models]: https://github.com/queve-ai/queve-nano/tree/v0.8.0/docs/product/administrators/models.md
[engines]: https://github.com/queve-ai/queve-nano/tree/v0.8.0/docs/product/administrators/engines.md
[tested-models]: https://github.com/queve-ai/queve-nano/tree/v0.8.0/docs/product/administrators/tested-models.md
[nodes]: https://github.com/queve-ai/queve-nano/tree/v0.8.0/docs/product/administrators/nodes.md
[batches]: https://github.com/queve-ai/queve-nano/tree/v0.8.0/docs/product/administrators/batches.md
[projects]: https://github.com/queve-ai/queve-nano/tree/v0.8.0/docs/product/administrators/projects.md
[operate]: https://github.com/queve-ai/queve-nano/tree/v0.8.0/docs/product/administrators/operate.md
[dashboards]: https://github.com/queve-ai/queve-nano/tree/v0.8.0/docs/product/administrators/dashboards.md
[alerts]: https://github.com/queve-ai/queve-nano/tree/v0.8.0/docs/product/administrators/alerts.md
[logs]: https://github.com/queve-ai/queve-nano/tree/v0.8.0/docs/product/administrators/logs.md
[services]: https://github.com/queve-ai/queve-nano/tree/v0.8.0/docs/product/administrators/services.md
[troubleshooting]: https://github.com/queve-ai/queve-nano/tree/v0.8.0/docs/product/administrators/troubleshooting.md
[users]: https://github.com/queve-ai/queve-nano/tree/v0.8.0/docs/product/users/README.md
[api]: https://github.com/queve-ai/queve-nano/tree/v0.8.0/docs/product/users/api.md
[keys]: https://github.com/queve-ai/queve-nano/tree/v0.8.0/docs/product/users/projects.md
[manage-a-project]: https://github.com/queve-ai/queve-nano/tree/v0.8.0/docs/product/users/manage-a-project.md
[chat]: https://github.com/queve-ai/queve-nano/tree/v0.8.0/docs/product/users/chat.md
[node-owners]: https://github.com/queve-ai/queve-nano/tree/v0.8.0/docs/product/node-owners/README.md

<!-- x-release-please-end -->

About the project:

- [What each feature costs in own code, and why](docs/development/own-code.md), and what you would lose without it.
- [The releases](https://github.com/queve-ai/queve-nano/releases), with what changes in each version.
- [Documentation for developers](docs/development/README.md).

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
