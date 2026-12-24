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
> [without warranty](LICENSE).

## Features

<!-- x-release-please-start-version -->

This describes the latest release, [0.1.0][release].

[release]: https://github.com/queve-ai/queve-nano/releases/tag/v0.1.0

<!-- x-release-please-end -->

- **Web chat** ([LibreChat](https://www.librechat.ai)): people sign in with the account
  of their organization, choose a model and keep their conversations.
- **API compatible with OpenAI's** ([LiteLLM](https://docs.litellm.ai)), with a key for
  each project or application.
- **Budgets and rate limits.** Everyone has a personal budget for the chat, renewed
  every week, and each key and team can have its own.
- **Your own models or a provider's.** The administrator adds them in the gateway. The
  trial brings a small one that runs without a GPU.
- **Sign-in with an external provider** ([Keycloak](https://www.keycloak.org)), through
  OpenID Connect. The platform keeps no passwords of its users.
- **Privacy.** Prompts and answers are not in the usage records or the logs. Only the
  conversations of the chat are stored, until their owner deletes them.
- **Deployment from Docker Hub**, for amd64 and arm64: two commands install it and
  upgrade it, and its configuration stays on your machine.

Not tested yet: signing in with a real external provider, certificates from Let's
Encrypt, and running on arm64.

## Installation

You need [Docker](https://docs.docker.com/engine/install/) with Compose 2.34 or newer,
about 4 GB of free memory and 15 GB of disk. In an empty directory:

```bash
docker run --rm --pull always --user "$(id -u):$(id -g)" \
  --volume "$PWD:/config" --workdir /config queveai/queve-nano:latest init
docker compose up --detach --wait
```

This installs a **trial** that only listens on your machine, with two test people. The
first start takes several minutes, to download the images. The generated secrets are in
`.env`: keep a copy in a safe place.

The [deployment guide](docs/guides/deployment.md) explains how to install it for an
organization, with its own address and identity provider, and how to change the
configuration, upgrade and remove it.

## First steps

1. **Chat.** Open <https://127.0.0.1:8443> and accept the warning about the certificate.
   Sign in as `alice` or `bob`, with the `DEV_USER_PASSWORD` that is in `.env`. The
   answers of the test model are poor: it is only there to try the platform.
2. **Administration.** Open <http://127.0.0.1:4000/ui> and sign in as `admin`, with the
   `LITELLM_MASTER_KEY` that is in `.env`. Add your models in *Models* and create keys,
   with their budgets, in *Virtual Keys*.
3. **API.** Use one of those keys:

   ```bash
   curl http://127.0.0.1:8080/v1/chat/completions \
     -H "Authorization: Bearer sk-..." -H "Content-Type: application/json" \
     -d '{"model": "smollm2-135m-instruct", "messages": [{"role": "user", "content": "Hello"}]}'
   ```

## Documentation

| To | In queve-nano | Documentation of the service |
|---|---|---|
| Chat | [The web chat](docs/guides/chat.md) | [LibreChat](https://www.librechat.ai/docs) |
| Use the API | [Using the API](docs/guides/api.md) | [OpenAI API](https://platform.openai.com/docs/api-reference/chat) |
| Manage models, keys, budgets and spend | [Administration](docs/guides/deployment.md#administration) | [LiteLLM](https://docs.litellm.ai/docs/proxy/ui) |
| Manage people and roles | [Administration](docs/guides/deployment.md#administration) | [Keycloak](https://www.keycloak.org/docs/latest/server_admin/) |

## How it is developed

A coding agent ([Claude Code](https://claude.com/claude-code)) works on its own
virtual machine and uses GitHub through a bot account. Every change leaves a public
trail:

1. **Requirements.** The [product requirements](docs/requirements.md) say what to
   build, with an ID for each one and the milestones.
2. **Issue.** Every task starts with a GitHub issue.
3. **Specification.** A change in behaviour is first described with
   [OpenSpec](https://github.com/Fission-AI/OpenSpec): why, what and with which
   tasks. The current behaviour is in [`openspec/specs`](openspec/specs) and the
   history of changes in [`openspec/changes/archive`](openspec/changes/archive).
4. **Test, then code.** The test that fails is written before the implementation.
5. **Pull request.** It closes the issue and brings the code, the tests, the
   documentation and the archived specification.
6. **Automated checks.** If they pass, the pull request is merged without waiting
   for a person, and a development image is published.
7. **Release.** The developer decides when to publish a version.

[CONTRIBUTING.md](CONTRIBUTING.md) has the details, also for people or agents who
want to replicate the process.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) and, for vulnerabilities, the
[security policy](SECURITY.md).

## License

[Apache License 2.0](LICENSE)
