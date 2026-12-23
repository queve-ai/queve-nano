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

**Latest release: [0.1.0](https://github.com/queve-ai/queve-nano/releases/tag/v0.1.0)** <!-- x-release-please-version -->

It only has the skeleton of the service and its container image. There is nothing to
use in it yet.

**In `main`, for the next release:**

- An API compatible with OpenAI's, with keys, for every model (LiteLLM).
- Budgets and limits of requests and tokens per minute, per key and per team.
- Single sign-on with the identity provider of the organization (Keycloak).
- A small test model that runs on CPU (llama.cpp).
- No prompt or response is stored in the databases or the logs.

**Planned:** a web chat, stable aliases for models, projects with their own members and
weekly budget, and GPU nodes that join and leave the platform. See the
[product requirements](docs/requirements.md).

## Installation

For now it can only be installed to try it, on one machine and without TLS. You need
Linux, Git, Python 3, [Docker with Compose](https://docs.docker.com/engine/install/),
about 4 GB of free memory and 10 GB of disk. No GPU is needed.

```bash
git clone https://github.com/queve-ai/queve-nano.git
cd queve-nano
scripts/init_env.py                  # generates the passwords and keys in .env
docker compose up --build --wait     # a few minutes the first time
```

Everything listens on `127.0.0.1` only. If it runs on another machine, open a tunnel:
`ssh -L 8080:127.0.0.1:8080 -L 8081:127.0.0.1:8081 -L 4000:127.0.0.1:4000 user@machine`.

To upgrade, read the [release notes](CHANGELOG.md) first: they say whether the data has
to be created again. To remove it with all its data, run
`docker compose down --volumes`.

## First steps

1. Open the administration of the gateway, <http://127.0.0.1:4000/ui>, with the user
   `admin` and the password `LITELLM_MASTER_KEY` of `.env`.
2. In *Virtual Keys*, create a key with a budget.
3. Use the key:

   ```bash
   curl http://127.0.0.1:8080/v1/chat/completions \
     -H "Authorization: Bearer <your key>" -H "Content-Type: application/json" \
     -d '{"model": "smollm2-135m-instruct", "messages": [{"role": "user", "content": "Hello"}]}'
   ```

   Any program that lets you change the address of the OpenAI API also works, with
   `http://127.0.0.1:8080/v1`.

## Documentation

| Service | Who uses it | Where | Its documentation |
|---|---|---|---|
| API | Everyone | `http://127.0.0.1:8080/v1` | [Our guide](docs/guides/api.md) and the [OpenAI API reference](https://platform.openai.com/docs/api-reference/chat) |
| LiteLLM: keys, budgets and spend | Administrators | <http://127.0.0.1:4000/ui> | [Admin UI](https://docs.litellm.ai/docs/proxy/ui) and [virtual keys](https://docs.litellm.ai/docs/proxy/virtual_keys) |
| Keycloak: people and roles | Administrators | <http://127.0.0.1:8081/auth/admin> | [Server administration guide](https://www.keycloak.org/docs/latest/server_admin/) |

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
