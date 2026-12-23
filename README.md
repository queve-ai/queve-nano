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

- A container image for amd64 and arm64, with a service that only answers a health
  check. It is the skeleton for the next releases: there is nothing to use in it yet.

## Installation

You need [Docker](https://docs.docker.com/engine/install/).

<!-- x-release-please-start-version -->

```bash
docker run --detach --name queve-nano --publish 127.0.0.1:8000:8000 queveai/queve-nano:0.1.0
```

<!-- x-release-please-end -->

To remove it, run `docker rm --force queve-nano`.

## First steps

Check that the service answers with `"status":"ok"` and its version:

```bash
curl http://127.0.0.1:8000/healthz
```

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
