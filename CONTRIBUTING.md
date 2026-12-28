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

The [development environment](docs/development/environment.md) explains how to start it.

## The process

1. **Issue.** Every task starts with an issue in English, with the label of its
   type and the IDs of the [requirements](docs/development/requirements.md) it covers. It is
   understood without any previous conversation. If the task has an OpenSpec change, the issue
   only has the reason, in two sentences, and a link to it: the details are in the repository,
   and the discussion in the issue.
2. **Branch.** `main` is always releasable. Work in a short-lived branch named
   `N-<change-id>`, where `N` is the issue number.
3. **OpenSpec change.** Describe the change in `openspec/changes/<change-id>/`
   (proposal, tasks and specification deltas) and check it with
   `openspec validate --all`. A change that needs several pull requests has its own, with a
   `design.md`: a first pull request of type `docs` adds it, and the last one archives it.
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

Most changes are made by a coding agent: see
[how queve-nano is developed](docs/development/process.md). Pull requests from other people
and agents are welcome under the same rules. Say in the description if an agent wrote
the change.

## Checks

`uv run pytest tests/unit layers` runs the unit tests, and `uv run pytest
tests/integration` the integration tests, which start the Compose file on a random
port and need Docker. With `KEEP_STACK=1` they keep the environment for the next run,
which then takes less than a minute; `docker compose --project-name nano-test down
--volumes` removes it, together with the directory `.test-stack`.
Three files of that directory install the platform with the script `queve-nano`, as people do:
`test_release.py` (a trial), `test_production.py` (only the models, and then the other layers) and
`test_upgrade.py` (from the latest release, with data, while people use it). Continuous
integration also runs `ruff`, `mypy`, `gitleaks`, `openspec validate`, the Markdown style, the links and
the content checks on every pull request. The tests and the image build are skipped
when only documentation changes. `ci-ok` sums up all of them.

## Documentation

It is a site made with [Zensical](https://zensical.org), from the Markdown of `docs`. To see it while you write, run
`scripts/docs.sh` and open <http://127.0.0.1:8000>: each change that you save appears at once. The menu and the order of the
pages are in `zensical.toml`, where a new page has to be added. From a page, link to what is outside `docs` with its address in GitHub.

- `docs/product` is for the people who use or deploy queve-nano, in one part for each reader:
  `users`, `administrators` and `node-owners`. In `main` it describes
  what is in `main`, so a change updates it in the same pull request. A page that has changed
  after the latest release starts with a notice: `python3 scripts/check_docs.py --fix` writes it. The pull request of
  a release removes them all, so the tag of each version has its documentation without notices.
- `docs/development` is for the people who develop it.
- The README is stable: the main features and a link to the documentation of the latest
  release, which release-please updates. `scripts/check_docs.py` checks it.

## Delivery

See [Releases](docs/development/releases.md).

## Principles

- **Configure before coding.** A change that adds own code explains in
  [Own code, and why](docs/development/own-code.md) why an existing component is not
  used directly. Continuous integration checks that no file is missing.
- **Open source only**, on any infrastructure and any hardware.
- **English only**, except the translations of the user interface, with no reference to a specific organization or deployment.

## The content check

Continuous integration and pre-commit look for terms of a private list, to keep
details of real deployments out of the repository. The failure shows only the file
and the line. You do not need the list: without it, the hook is skipped. If you
operate a deployment, you can keep your own terms, one per line, in
`~/.config/queve-nano/blocklist`.

[cc]: https://www.conventionalcommits.org/
