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

## Features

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

## Try it

You need [Docker](https://docs.docker.com/engine/install/) with Compose 2.34 or newer,
about 4 GB of free memory and 15 GB of disk. In an empty directory:

```bash
docker run --rm --pull always --user "$(id -u):$(id -g)" \
  --volume "$PWD:/config" --workdir /config queveai/queve-nano:latest init
docker compose up --detach --wait
```

This installs the latest release as a trial that only listens on your machine. The first
start takes several minutes. Then open <https://127.0.0.1:8443>, accept the warning about
the certificate and sign in as `alice`, with the `DEV_USER_PASSWORD` that is in `.env`.

## Documentation

<!-- x-release-please-start-version -->

**[Documentation of the latest release, 0.2.0][docs]**: first steps, installation for an
organization, administration, the chat, the API and links to the documentation of each
service.

[docs]: https://github.com/queve-ai/queve-nano/tree/v0.2.0/docs/product

<!-- x-release-please-end -->

What changes in each version is in the
[releases](https://github.com/queve-ai/queve-nano/releases).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) and, for vulnerabilities, the
[security policy](SECURITY.md).

## License

[Apache License 2.0](LICENSE)
