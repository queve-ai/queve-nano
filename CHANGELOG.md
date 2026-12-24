# Changelog

## [0.2.0](https://github.com/queve-ai/queve-nano/compare/v0.1.0...v0.2.0) (2026-12-24)


### ⚠ BREAKING CHANGES

* **deploy:** the installation is new and there is no data to migrate from 0.1.0. Remove its container with `docker rm --force queve-nano` and follow the installation in the README. A development environment created before this release has to be created again: run `docker compose down --volumes`, which deletes its data, and then `uv run nano init --secrets-only`.

### Features

* **chat:** add the web chat with a personal budget ([247130b](https://github.com/queve-ai/queve-nano/commit/247130bb43e7636f592916a854c39f560ab4be5e))
* **deploy:** deploy from the Compose file on Docker Hub ([9106a06](https://github.com/queve-ai/queve-nano/commit/9106a06f3fb57f74eeeeb609fbd59a8cb71aff32))
* **gateway:** serve a CPU model through LiteLLM ([#31](https://github.com/queve-ai/queve-nano/issues/31)) ([32ba044](https://github.com/queve-ai/queve-nano/commit/32ba044ed9b6cb58e866608638268e1e1d2ceea1))
* **identity:** sign in with an external provider through Keycloak ([399dae2](https://github.com/queve-ai/queve-nano/commit/399dae2b023bbc3366543c9c418114d9cb6ac427))

## 0.1.0 (2026-12-23)


### Features

* add the service skeleton and the development Compose ([#14](https://github.com/queve-ai/queve-nano/issues/14)) ([dfa2c36](https://github.com/queve-ai/queve-nano/commit/dfa2c36f59a755177d0c63cc576d807d78b31716))
