# Contributing

Thank you for your interest in queve-nano. By taking part you accept the
[code of conduct](CODE_OF_CONDUCT.md). To report a vulnerability, follow the
[security policy](SECURITY.md) instead of opening an issue.

## Set up

You need Git, Docker with Compose, [uv](https://docs.astral.sh/uv/) and Node.js 22
or newer (for OpenSpec).

```bash
npm install -g @fission-ai/openspec
uv sync
uv tool install pre-commit
pre-commit install
```

Generate the secrets, only the first time, and start the development environment:

```bash
uv run nano init --secrets-only
docker compose up --build --wait
```

It has the gateway (LiteLLM, with PostgreSQL and Redis), a small model on CPU
(llama.cpp), which is downloaded on the first start, the single sign-on (Keycloak)
and the web chat (LibreChat, with FerretDB). Create a key with the
administration API and use the model:

```bash
. ./.env
key=$(curl -s http://127.0.0.1:4000/key/generate -d '{"user_id": "me"}' \
  -H "Authorization: Bearer $LITELLM_MASTER_KEY" -H "Content-Type: application/json" | jq -r .key)
curl http://127.0.0.1:8080/v1/chat/completions \
  -H "Authorization: Bearer $key" -H "Content-Type: application/json" \
  -d '{"model": "smollm2-135m-instruct", "messages": [{"role": "user", "content": "Hello"}]}'
```

| Address | What it is | Variable to change the port |
|---|---|---|
| <https://127.0.0.1:8443> | The platform, as people see it: the chat and the API | `HTTPS_PORT` |
| <http://127.0.0.1:8080/v1> | Only the API, without TLS | `HTTP_PORT` |
| <http://127.0.0.1:4000/ui> | Administration of LiteLLM (user `admin`, password `LITELLM_MASTER_KEY`) | `LITELLM_PORT` |
| <http://127.0.0.1:8081/auth/admin> | Administration of Keycloak (user `admin`, password `KEYCLOAK_ADMIN_PASSWORD`) | `KEYCLOAK_PORT` |

The realm `organization` of Keycloak plays the part of the external identity
provider. It has two people, `alice` and `bob`, with the password
`DEV_USER_PASSWORD`. The realms and the databases are only created on the first
start: after changing their files, start again with `docker compose down --volumes`.

The browser warns about the certificate of the first address, because Caddy issues it
itself. The addresses only listen on `127.0.0.1`. On a remote machine, use an SSH tunnel.

## The process

1. **Issue.** Every task starts with an issue in English, with the label of its
   type and the IDs of the [requirements](docs/requirements.md) it covers.
2. **Branch.** `main` is always releasable. Work in a short-lived branch named
   `N-<change-id>`, where `N` is the issue number.
3. **OpenSpec change.** Describe the change in `openspec/changes/<change-id>/`
   (proposal, tasks and specification deltas) and check it with
   `openspec validate --all`.
4. **Test first.** Write the test that fails, then the implementation. A bug fix
   always starts with a failing test.
5. **Archive.** Run `openspec archive <change-id>` in the same pull request, so
   that `openspec/specs/` is up to date when it is merged.
6. **Pull request.** Its title follows [Conventional Commits][cc]
   (`feat(keys): add the keys page`) and its description includes `Closes #N`.
   It is squash-merged once continuous integration passes, and the title becomes
   the commit subject. If people have to do something to upgrade, the description
   ends with a paragraph `BREAKING CHANGE: what changes and what to do`, which
   reaches the release notes.

Changes of type `chore`, `ci`, `docs` and `test` do not need steps 3 and 5.

| Type | Use it for | Label |
|---|---|---|
| `feat` | New behaviour | `feat` |
| `fix` | Correcting behaviour | `fix` |
| `perf`, `refactor` | Same behaviour, better code | `refactor` |
| `docs` | Documentation only | `docs` |
| `test` | Tests only | `test` |
| `ci` | Continuous integration and delivery | `ci` |
| `build`, `chore`, `revert` | Everything else | `chore` |

### An example

```bash
gh issue create --label feat --title "feat: keys page" --body "Covers PRJ-08."  # issue 42
git switch -c 42-add-keys-page
openspec new change add-keys-page        # then write the proposal, specs and tasks
openspec validate --all --strict
uv run pytest                            # the new test fails; implement until it passes
openspec archive add-keys-page --yes     # then write the Purpose of any new specification
git add --all && git commit -m "feat(keys): add the keys page"
git push --set-upstream origin HEAD
gh pr create --title "feat(keys): add the keys page" --body "Closes #42"
gh pr merge --auto --squash              # maintainers only
```

## Development by an agent

Most changes are made by a coding agent that follows this same process, without a
detailed human review of each pull request. To replicate it in another project:

- **Isolation.** The agent works on a virtual machine used only for development,
  without production data or credentials.
- **Its own identity.** It uses a GitHub bot account with write access to this
  repository only, without administration rights. The bot's profile says who is
  responsible for it.
- **Written rules.** [AGENTS.md](AGENTS.md) has the rules, and the context in
  `openspec/config.yaml` reaches every specification. The OpenSpec skills are in
  `.agents/skills`.
- **Rules the agent cannot skip.** `main` only accepts squash-merged pull requests
  that pass `ci-ok`, and only an administrator can change that. This replaces the
  mandatory approval, so the checks and the tests matter more than usual.
- **A person decides.** The developer owns the requirements, the main decisions,
  the credentials and the releases, and tests the result from time to time.

Pull requests from other people and agents are welcome under the same rules. Say in
the description if an agent wrote the change.

## Checks

`uv run pytest tests/unit` runs the unit tests, and `uv run pytest
tests/integration` the integration tests, which start the Compose file on a random
port and need Docker. With `KEEP_STACK=1` they keep the environment for the next run,
which then takes less than a minute; `docker compose --project-name nano-test down
--volumes` removes it, together with the directory `.test-stack`.
`tests/integration/test_release.py` publishes `compose.release.yaml` in a local registry
and deploys it: a change in `compose.yaml` usually needs another one there. Continuous integration also runs
`ruff`, `mypy`, `gitleaks`, `openspec validate`, the Markdown style, the links and
the content checks on every pull request. The tests and the image build are skipped
when only documentation changes. `ci-ok` sums up all of them.

## Delivery

Merging to `main` publishes the `queveai/queve-nano:edge` image on Docker Hub,
unless only documentation changed. release-please keeps a pull request open with
the next version and its changelog; merging it creates the tag, the GitHub release
and the `:X.Y.Z` and `:latest` images.

Before merging a release pull request:

1. Update the README in its own pull request, just before the release: the features,
   the installation, the first steps and the documentation of each service. Try the
   instructions as they are written. release-please changes the version number.
   The README only describes the latest release: what is in `main` or planned does
   not go there. The installation comes from `docs/guides/deployment.md`.
2. Read the generated notes. A change that needs an action to upgrade must be under
   *BREAKING CHANGES*. If it is missing, edit the description of its merged pull
   request with a [`BEGIN_COMMIT_OVERRIDE`][override] block.
3. After publishing, start the summary of the GitHub release with one or two
   sentences on what people can do now that they could not do before.

The release pull request is opened by GitHub Actions, so its CI run waits until a
maintainer approves it ("Approve workflows to run"). Approve it only when you are
about to release, because every merge updates the pull request.

## Principles

- **Configure before coding.** A change that adds significant own code explains
  why the configuration of a component was not enough.
- **Open source only**, on any infrastructure and any hardware.
- **English only**, with no reference to a specific organization or deployment.

## The content check

Continuous integration and pre-commit look for terms of a private list, to keep
details of real deployments out of the repository. The failure shows only the file
and the line. You do not need the list: without it, the hook is skipped. If you
operate a deployment, you can keep your own terms, one per line, in
`~/.config/queve-nano/blocklist`.

[cc]: https://www.conventionalcommits.org/
[override]: https://github.com/googleapis/release-please#how-can-i-fix-release-notes
