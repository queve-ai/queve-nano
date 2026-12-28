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
| **[Models API](#models-api)** | The API of the models. Administrators create the projects and the keys, and give them to the users | 4,000 | 15 | 1.5 GB |
| **[Web admin](#web-admin)** | Also a web page. Users sign in with the account of their organization, and create their own keys | 6,750 | 17 | 2.3 GB |
| **[AI services](#ai-services)** | Also services based on AI with an interactive interface, that users can use without technical knowledge. For now, a web chat | 6,800 | 20 | 3.0 GB |

The figures are approximate, with everything that each edition has. Administrators can turn off what they do not use.
[The editions][editions] compares them in detail.

## Install it

**It only works on Linux.** You need [Docker](https://docs.docker.com/engine/install/) with Compose 2.24 or newer, and 20 GB
of disk.

```bash
curl -fsSL https://raw.githubusercontent.com/queve-ai/queve-nano/main/install.sh | sh
```

It leaves everything in the directory `queve-nano`, and the first thing that it asks is which of these two you want:

| | Trial | Production |
|---|---|---|
| **For** | Seeing how it works, on your own computer | Real use, by the users of your organization |
| **Models** | A small one, included. **It does not need a GPU** | The ones that you choose, on your GPUs or from a provider |
| **Users, projects and keys** | Examples, already created | Yours |
| **Who can enter** | Only you, from the same machine | Whoever reaches the address that you give it, such as `https://ai.example.org` |
| **Memory** | About 5 GB, with everything | The one of the edition, and the one of your models |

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
- **The GPUs of other machines**, or nodes, without opening any port on them, with their own engine or with one that
  administrators choose from the platform. Administrators choose their hours and which projects use them, and the owner
  of each machine can go first or take the machine back at any time. The owner could read the requests that reach it.
- **Batches: many requests that can wait**, at a lower price than the interactive use. Besides text and images, they accept
  requests that the batches of OpenAI do not support: **speech, music, transcription and video**. The files are deleted
  after 7 days, or 14 those that users upload.
- **Dashboards** ([Grafana](https://grafana.com/oss/grafana/)) with the use of the models and the state of
  the engines, without names of users, and **alerts** for administrators by email, or in Slack, Teams and others. The
  logs of every service are in one place, to search in them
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

- **Web chat** ([LibreChat](https://www.librechat.ai)). Users sign in with the same account, choose a
  model, and spend from their personal budget. Their conversations are stored until they delete them.

## Documentation

**[The documentation][docs]** explains the last release. Go directly to what you need:

| For | Pages |
|---|---|
| **Administrators: start** | [The editions][editions] · [Install][install] · [Configuration][configuration] · [First steps][first-steps] |
| **Administrators: models and GPUs** | [How it works][how-models-work] · [Nodes][nodes] · [Look after the nodes][look-after-nodes] · [Language models][language-models] · [Images, audio and video][images-and-audio] · [Manage the models][models] · [Batches][batches] · [Engines][engines] |
| **Administrators: users and projects** | [In LiteLLM][projects-in-litellm] · [In queve-nano][projects] · [Applications][applications] |
| **Administrators: operation** | [Copies and upgrades][operate] · [The services][services] · [Dashboards][dashboards] · [Alerts][alerts] · [Logs][logs] · [Troubleshooting][troubleshooting] |
| **Users** | [What you can do][users] · [The API][api] · [Projects and keys][keys] · [Manage a project][manage-a-project] · [The web chat][chat] · [Lend your GPU][lend-your-gpu] |

[docs]: https://queve-ai.github.io/queve-nano/
[editions]: https://queve-ai.github.io/queve-nano/product/administrators/editions/
[install]: https://queve-ai.github.io/queve-nano/product/administrators/install/
[configuration]: https://queve-ai.github.io/queve-nano/product/administrators/configuration/
[first-steps]: https://queve-ai.github.io/queve-nano/product/administrators/first-steps/
[how-models-work]: https://queve-ai.github.io/queve-nano/product/administrators/how-models-work/
[look-after-nodes]: https://queve-ai.github.io/queve-nano/product/administrators/look-after-nodes/
[images-and-audio]: https://queve-ai.github.io/queve-nano/product/administrators/images-and-audio/
[models]: https://queve-ai.github.io/queve-nano/product/administrators/models/
[engines]: https://queve-ai.github.io/queve-nano/product/administrators/engines/
[language-models]: https://queve-ai.github.io/queve-nano/product/administrators/language-models/
[nodes]: https://queve-ai.github.io/queve-nano/product/administrators/nodes/
[batches]: https://queve-ai.github.io/queve-nano/product/administrators/batches/
[projects-in-litellm]: https://queve-ai.github.io/queve-nano/product/administrators/projects-in-litellm/
[applications]: https://queve-ai.github.io/queve-nano/product/administrators/applications/
[projects]: https://queve-ai.github.io/queve-nano/product/administrators/projects/
[operate]: https://queve-ai.github.io/queve-nano/product/administrators/operate/
[dashboards]: https://queve-ai.github.io/queve-nano/product/administrators/dashboards/
[alerts]: https://queve-ai.github.io/queve-nano/product/administrators/alerts/
[logs]: https://queve-ai.github.io/queve-nano/product/administrators/logs/
[services]: https://queve-ai.github.io/queve-nano/product/administrators/services/
[troubleshooting]: https://queve-ai.github.io/queve-nano/product/administrators/troubleshooting/
[users]: https://queve-ai.github.io/queve-nano/product/users/
[api]: https://queve-ai.github.io/queve-nano/product/users/api/
[keys]: https://queve-ai.github.io/queve-nano/product/users/projects/
[manage-a-project]: https://queve-ai.github.io/queve-nano/product/users/manage-a-project/
[chat]: https://queve-ai.github.io/queve-nano/product/users/chat/
[lend-your-gpu]: https://queve-ai.github.io/queve-nano/product/users/lend-your-gpu/

About the project:

- [What each feature costs in own code, and why](docs/development/code-overview.md), and what you would lose without it.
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
