# Instructions for coding agents

queve-nano is a local AI platform, that shares the compute of the GPUs of an organization among many
people, built from open-source components with the minimum amount of own code. Read
[docs/development/requirements.md](docs/development/requirements.md) before proposing a change: it is the
only source of the requirements. The process is in
[CONTRIBUTING.md](CONTRIBUTING.md) and applies to agents too.

## Rules that are never broken

- **English only**, except the translations of the user interface: code, documentation
  requests.
- **No reference to a specific organization or deployment**: no names of
  institutions, people, hosts, domains or addresses. Use `example.org` and the
  documentation ranges (`192.0.2.0/24`). The content check enforces part of this;
  if it fails, remove the text and do not try to print or guess the term.
- **No secrets** in the repository, not even for development: they are generated
  or read from an ignored `.env`.
- **No prompt or response content** in logs, metrics or usage records.
- **Open source only**: nothing may depend on a component's commercial licence.

## How to work

- Configure before coding. Look for the feature in a component's configuration;
  own code only glues components together, in small modules. Write in
  `docs/development/code-overview.md` why a component is not used directly.
- Write the failing test first, and see it fail for the right reason.
- Write for who has not read your conversation with the maintainer. The reasons, the measures and what was
  discarded go in the OpenSpec change, and the issue links to it.
- Every task has an issue and a branch `N-<change-id>`. A change in behaviour has
  an OpenSpec change, archived in the same pull request.
- Keep pull requests small. Do not mix unrelated clean-ups.
- Pin versions: images by digest, GitHub Actions by commit.
- Publish ports on `127.0.0.1` in development. Docker bypasses host firewalls.
- Do not assume a GPU: everything must run on CPU for development and tests.
- Use the public documentation of each component for the pinned version, not
  memory: their options change often.

## Layout

The code has the same words as the documentation: an **edition** is what is installed, *Models API*, *Web admin* or *AI services*, and has
everything of the previous one; a **module** is a part of an edition, such as the batches or the chat.

| Path | Content |
|---|---|
| `editions/models-api/` | The smallest edition: the gateway, its databases and the entry; and `batches/`, `nodes/`, `monitoring/` and `engines/` |
| `editions/web-admin/` | What Web admin adds: single sign-on, pages and personal quota |
| `editions/ai-services/` | What AI services adds: the chat |
| `ai-services/` | The AI services, that can also be used without the rest. They have their own rules: [docs/development/ai-services/](docs/development/ai-services/README.md) |
| `install/` | The installer, for all of them |
| `python/`, in each one | The own code of each part, in its package. None imports another, except the base, `nano` |
| `tests/unit/`, `tests/integration/` | Tests; the integration ones need Docker |
| `scripts/` | Checks used by continuous integration and pre-commit |
| `openspec/` | Specifications (`specs/`) and changes (`changes/`) |
| `docs/product/` | Documentation of the product, in one part for each reader: `users/`, also those who lend their GPU, `developers/`, who write programs that use it, and `administrators/` |
| `docs/development/` | Requirements, development environment and releases |
